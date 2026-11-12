"""``data_manifest.json``: row counts, date ranges and content hashes of every clean table."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

import polars as pl

from kwe.config import ROOT, Config

DATE_COLUMNS = ("date", "valid_date", "ts", "valid_ts", "decision_ts")


def content_hash(df: pl.DataFrame) -> str:
    """Order-independent hash of a frame's contents."""
    if df.is_empty():
        return hashlib.sha256(b"").hexdigest()[:16]
    row_hashes = df.select(pl.all().cast(pl.String, strict=False)).hash_rows(seed=0).sort()
    return hashlib.sha256(row_hashes.to_numpy().tobytes()).hexdigest()[:16]


def table_entry(df: pl.DataFrame) -> dict[str, Any]:
    entry: dict[str, Any] = {"rows": df.height, "columns": df.columns, "hash": content_hash(df)}
    for c in DATE_COLUMNS:
        if c in df.columns and df.height:
            entry["range"] = {"column": c, "min": str(df[c].min()), "max": str(df[c].max())}
            break
    return entry


def write_manifest(cfg: Config) -> dict[str, Any]:
    clean = cfg.path("clean")
    tables = {p.stem: table_entry(pl.read_parquet(p)) for p in sorted(clean.glob("*.parquet"))}
    manifest = {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "tables": tables,
    }
    # The main run writes data_manifest.json; alternative configs (e.g. data/cities/clean)
    # write data_manifest.<name>.json so they never overwrite it.
    parent = clean.parent.name
    name = "data_manifest.json" if parent == "data" else f"data_manifest.{parent}.json"
    (ROOT / name).write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
