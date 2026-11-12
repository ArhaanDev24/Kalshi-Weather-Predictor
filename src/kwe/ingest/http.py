"""Cached, rate-limited, retrying HTTP GET used by every ingestion module.

Raw responses are written once to ``data/raw/<source>/<partition>/<name>.gz`` and never
modified. A cached response is re-used on later runs, which makes ingestion idempotent and
resumable. Callers pass ``refresh=True`` only for objects that can still change (open markets).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

from kwe.config import Config

RETRY_STATUS = {429, 500, 502, 503, 504}


class CacheMiss(LookupError):
    """Raised in offline mode when a response is not in the raw cache."""


class RateLimiter:
    """Global minimum-interval limiter (thread-safe)."""

    def __init__(self, requests_per_second: float) -> None:
        self._interval = 1.0 / requests_per_second
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self._interval
        if delay > 0:
            time.sleep(delay)


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRY_STATUS
    return isinstance(exc, httpx.TransportError)


class CachedClient:
    def __init__(
        self, cfg: Config, source: str, requests_per_second: float, *, offline: bool = False
    ) -> None:
        self._cfg = cfg
        self.offline = offline
        self._root = cfg.path("raw") / source
        self._limiter = RateLimiter(requests_per_second)
        self._client = httpx.Client(
            timeout=cfg.http.timeout_seconds,
            headers={"User-Agent": cfg.http.user_agent},
            follow_redirects=True,
        )
        self.network_calls = 0
        self.cache_hits = 0

    def cache_path(self, partition: str, url: str, params: dict[str, Any] | None) -> Path:
        key = url + "?" + json.dumps(params or {}, sort_keys=True, default=str)
        digest = hashlib.sha256(key.encode()).hexdigest()[:20]
        return self._root / partition / f"{digest}.gz"

    def _fetch(self, url: str, params: dict[str, Any] | None) -> bytes:
        http = self._cfg.http

        @retry(
            retry=retry_if_exception(_retryable),
            stop=stop_after_attempt(http.max_attempts),
            wait=wait_exponential_jitter(
                initial=http.backoff_initial_seconds, max=http.backoff_max_seconds
            ),
            reraise=True,
        )
        def go() -> bytes:
            self._limiter.wait()
            r = self._client.get(url, params=params)
            r.raise_for_status()
            return r.content

        self.network_calls += 1
        return go()

    def get_bytes(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        partition: str,
        refresh: bool = False,
        cache: bool = True,
        key_url: str | None = None,
    ) -> bytes:
        # ``key_url`` lets a mirror host share the cache entry of the canonical URL.
        path = self.cache_path(partition, key_url or url, params)
        if self.offline:
            # Rebuild from the immutable raw cache only: never touch the network.
            if not path.exists():
                raise CacheMiss(f"{url} {params}")
            refresh, cache = False, True
        if cache and not refresh and path.exists():
            self.cache_hits += 1
            with gzip.open(path, "rb") as f:
                return f.read()
        body = self._fetch(url, params)
        if cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            with gzip.open(tmp, "wb") as f:
                f.write(body)
            tmp.replace(path)
        return body

    def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        partition: str,
        refresh: bool = False,
        cache: bool = True,
        key_url: str | None = None,
    ) -> Any:
        body = self.get_bytes(
            url, params, partition=partition, refresh=refresh, cache=cache, key_url=key_url
        )
        return json.loads(body)

    def get_text(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        partition: str,
        refresh: bool = False,
        cache: bool = True,
    ) -> str:
        return self.get_bytes(
            url, params, partition=partition, refresh=refresh, cache=cache
        ).decode("utf-8", errors="replace")

    def close(self) -> None:
        self._client.close()
