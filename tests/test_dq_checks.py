"""Tests for src/dq_checks.py against CONTRACTS.md section 5 and the planted problems."""
import json
from pathlib import Path

import pandas as pd
import pytest

from src.dq_checks import dq_caveat_districts, dq_checks
from src.schemas import check_thresholds
from src.validate import validate_tables

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def inputs():
    org = pd.read_csv(DATA / "org_units.csv")
    counts, status, _ = validate_tables(pd.read_csv(DATA / "weekly_counts.csv"),
                                        pd.read_csv(DATA / "reporting_status.csv"), org)
    thresholds = json.loads((ROOT / "config" / "thresholds.json").read_text())
    return counts, status, org, thresholds


def test_thresholds_file_valid(inputs):
    check_thresholds(inputs[3])


def test_week40_matches_contract(inputs):  # section 5 example
    report, _ = dq_checks(*inputs, 2026, 40)
    d = {r["district"]: r for r in report.by_district}
    assert (d["Kasese"]["on_time"], d["Kasese"]["late"], d["Kasese"]["not_received"]) == (2, 0, 1)
    assert (d["Kasese"]["completeness_pct"], d["Kasese"]["timeliness_pct"]) == (67, 67)
    assert (d["Koboko"]["on_time"], d["Koboko"]["late"], d["Koboko"]["not_received"]) == (2, 1, 0)
    assert (d["Koboko"]["completeness_pct"], d["Koboko"]["timeliness_pct"]) == (100, 67)
    assert (report.overall["completeness_pct"], report.overall["timeliness_pct"]) == (83, 67)
    assert d["Kasese"]["below_target"] == ["completeness", "timeliness"]
    assert d["Koboko"]["below_target"] == ["timeliness"]
    assert report.flags == []
    assert dq_caveat_districts(report) == ["Kasese"]


def test_week35_flags_planted_problems(inputs):  # P4, P5, P6 fall in weeks 31-35
    report, _ = dq_checks(*inputs, 2026, 35)
    found = {(f["type"], f["org_unit_id"], f["epi_week"]) for f in report.flags}
    assert found == {("duplicate", "gSxv8y8vQ4H", 32),
                     ("deaths_gt_cases", "URmGWanfgpn", 34),
                     ("outlier", "gSxv8y8vQ4H", 35)}
    assert all(d["completeness_pct"] == 100 for d in report.by_district)


def test_deduplicated_counts_returned(inputs):
    counts = inputs[0]
    _, deduped = dq_checks(*inputs, 2026, 40)
    assert len(deduped) == len(counts) - 1
    assert not deduped.duplicated().any()


def test_blank_received_date_counts_as_not_received(inputs):
    counts, status, org, thresholds = inputs
    status = status.copy()
    mask = (status.org_unit_id == "NIY73zF93pM") & (status.epi_week == 40)
    status.loc[mask, "received_date"] = pd.NaT
    report, _ = dq_checks(counts, status, org, thresholds, 2026, 40)
    kasese = next(r for r in report.by_district if r["district"] == "Kasese")
    assert kasese["not_received"] == 2 and kasese["completeness_pct"] == 33
