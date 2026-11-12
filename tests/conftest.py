from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from kwe.config import Config, load_config

FIX = Path(__file__).parent / "fixtures"


def load_fixture(rel: str) -> Any:
    return json.loads((FIX / rel).read_text())


@pytest.fixture(scope="session")
def cfg() -> Config:
    return load_config()


@pytest.fixture(scope="session")
def fixture_markets() -> list[dict[str, Any]]:
    """Every market object in the recorded Kalshi fixtures (all eras and bucket shapes)."""
    out: list[dict[str, Any]] = []
    for p in sorted((FIX / "kalshi").glob("historical_markets*.json")):
        out.extend(json.loads(p.read_text()).get("markets", []))
    for name in ("events_settled.json", "events_open.json"):
        for ev in load_fixture(f"kalshi/{name}")["events"]:
            out.extend(ev["markets"])
    return out
