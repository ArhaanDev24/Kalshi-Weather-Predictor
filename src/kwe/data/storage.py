"""Validated Parquet storage for clean tables, queried with DuckDB."""

from __future__ import annotations

from pathlib import Path

import duckdb
import polars as pl

from kwe.config import Config
from kwe.data.schemas import PRIMARY_KEYS, SCHEMAS

VALIDATION_SAMPLE = 5000


class SchemaError(ValueError):
    pass


def validate(table: str, df: pl.DataFrame, *, seed: int = 0) -> pl.DataFrame:
    """Cast to the table schema, check keys are unique, and validate rows with pydantic.

    All rows are validated for tables up to ``VALIDATION_SAMPLE`` rows; larger tables are
    validated on a deterministic random sample of that size.
    """
    row_model, schema = SCHEMAS[table]
    missing = set(schema) - set(df.columns)
    extra = set(df.columns) - set(schema)
    if missing or extra:
        raise SchemaError(f"{table}: missing columns {sorted(missing)}, extra {sorted(extra)}")
    try:
        out = df.select([pl.col(c).cast(t, strict=True) for c, t in schema.items()])
    except Exception as exc:
        raise SchemaError(f"{table}: cast failed: {exc}") from exc
    keys = PRIMARY_KEYS[table]
    if keys and out.select(keys).is_duplicated().any():
        dup = out.filter(out.select(keys).is_duplicated()).head(3)
        raise SchemaError(f"{table}: duplicate primary keys, e.g. {dup.to_dicts()}")
    sample = out if out.height <= VALIDATION_SAMPLE else out.sample(VALIDATION_SAMPLE, seed=seed)
    for row in sample.iter_rows(named=True):
        try:
            row_model.model_validate(row)
        except Exception as exc:
            raise SchemaError(f"{table}: invalid row {row}: {exc}") from exc
    return out


def table_path(cfg: Config, table: str) -> Path:
    return cfg.path("clean") / f"{table}.parquet"


def write_table(cfg: Config, table: str, df: pl.DataFrame) -> Path:
    out = validate(table, df, seed=cfg.seed)
    keys = PRIMARY_KEYS[table]
    if keys:
        out = out.sort(keys)
    path = table_path(cfg, table)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.write_parquet(path)
    return path


def read_table(cfg: Config, table: str) -> pl.DataFrame:
    return pl.read_parquet(table_path(cfg, table))


def has_table(cfg: Config, table: str) -> bool:
    return table_path(cfg, table).exists()


def connect(cfg: Config) -> duckdb.DuckDBPyConnection:
    """DuckDB connection with one view per clean table."""
    con = duckdb.connect()
    for table in SCHEMAS:
        path = table_path(cfg, table)
        if path.exists():
            con.execute(f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{path}')")
    return con
