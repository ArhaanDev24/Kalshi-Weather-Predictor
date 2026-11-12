from __future__ import annotations

import datetime as dt

import pytest

from kwe.ingest.asos import parse_asos_csv, parse_metar
from kwe.ingest.mos import parse_mos_csv
from kwe.ingest.nws_cli import classify_report, parse_cli_json, product_issued_at
from kwe.ingest.openmeteo import parse_previous_runs
from tests.conftest import FIX, load_fixture

UTC = dt.UTC


def test_metar_precise_temperature_group():
    metar = ("KNYC 010051Z AUTO 26008G29KT 10SM CLR 12/M01 A2957 RMK AO2 PK WND 27029/0043 "
             "SLP006 T01221011")
    temp, max6 = parse_metar(metar)
    assert temp == pytest.approx(12.2 * 9 / 5 + 32)
    assert round(temp) == 54            # back-conversion recovers the whole-degree-F ASOS value
    assert max6 is None


def test_metar_six_hour_max_and_negative_values():
    temp, max6 = parse_metar("KNYC 010551Z AUTO 27013KT 10SM CLR 11/M03 A2972 RMK AO2 SLP056 "
                             "T01111028 10128 20111 53034")
    assert temp == pytest.approx(11.1 * 9 / 5 + 32)
    assert max6 == pytest.approx(12.8 * 9 / 5 + 32)
    cold, cmax = parse_metar("KNYC 150551Z AUTO 00000KT 10SM CLR M05/M12 A3010 RMK AO2 "
                             "T10501122 11033 21056")
    assert cold == pytest.approx(-5.0 * 9 / 5 + 32)
    assert cmax == pytest.approx(-3.3 * 9 / 5 + 32)


def test_metar_body_fallback_without_t_group():
    temp, _ = parse_metar("KNYC 010051Z AUTO 26008KT 10SM CLR M02/M09 A2957 RMK AO2")
    assert temp == pytest.approx(28.4)


def test_asos_csv_fixture_rows_are_point_in_time(cfg):
    text = (FIX / "iem" / "asos_NYC_dst.csv").read_text()
    rows = parse_asos_csv(text, "nyc", cfg.cities["nyc"], cfg.latency_hours.obs_minutes)
    assert len(rows) > 40
    assert all(r["available_at"] - r["ts"] == dt.timedelta(minutes=cfg.latency_hours.obs_minutes)
               for r in rows)
    six = [r for r in rows if r["kind"] == "max6h"]
    assert six and all((r["ts"] + dt.timedelta(minutes=15)).hour in (0, 6, 12, 18) for r in six)


def test_cli_fixture_and_report_classification(cfg):
    rows = parse_cli_json(load_fixture("iem/cli_json_KNYC_2025.json"), cfg.cities["nyc"])
    by_date = {r["date"]: r for r in rows}
    r = by_date[dt.date(2025, 11, 12)]
    assert r["tmax_f_cli"] == 50 and r["cli_report_type"] == "final"
    assert r["cli_issued_at"] == dt.datetime(2025, 11, 13, 6, 22, tzinfo=UTC)
    assert product_issued_at("202511112156-KOKX-CDUS41-CLINYC").hour == 21
    d = dt.date(2025, 11, 11)
    assert classify_report(d, dt.datetime(2025, 11, 11, 21, 56, tzinfo=UTC), -5) == "preliminary"
    assert classify_report(d, dt.datetime(2025, 11, 12, 6, 22, tzinfo=UTC), -5) == "final"


@pytest.mark.parametrize(("model", "csv_model"), [("GFS", "mos_gfs"), ("NBS", "mos_nbs")])
def test_mos_daily_max_is_read_from_00z_row(cfg, model, csv_model):
    import csv
    import io

    data = load_fixture(f"iem/mos_KNYC_{model}.json")["data"]
    cols = list(data[0])
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for rec in data:
        w.writerow({k: ("" if v is None else v) for k, v in rec.items()})
    now = dt.datetime(2026, 1, 1, tzinfo=UTC)
    rows = parse_mos_csv(buf.getvalue(), model, "nyc", 5.0, now)
    by_date = {r["valid_date"]: r for r in rows}
    r = by_date[dt.date(2025, 11, 10)]
    assert r["tmax_f"] == 54.0                     # value on the 2025-11-11 00Z row
    assert r["model"] == csv_model
    assert r["available_at"] - r["cycle_time"] == dt.timedelta(hours=5)
    assert r["lead_hours"] > 0
    if model == "NBS":
        assert r["spread_f"] is not None and r["spread_f"] > 0


def test_previous_runs_parser_drops_offset_zero():
    raw = load_fixture("openmeteo/prevruns_2024.json")
    df = parse_previous_runs(raw, "nyc", ["gfs_seamless", "ecmwf_ifs025"])
    assert set(df["offset_days"].unique()) == {1, 2}
    assert set(df["model"].unique()) == {"gfs_seamless", "ecmwf_ifs025"}
    assert df.height == 48 * 2 * 2
    assert df["valid_ts"].dtype.time_zone == "UTC"


def test_ensemble_api_has_no_deep_archive():
    """Recorded on 2026-11-11: a request for mid-2025 is rejected (see DECISIONS D-006)."""
    err = load_fixture("openmeteo/ens_hist.json")
    assert err["error"] is True and "out of allowed range" in err["reason"]
