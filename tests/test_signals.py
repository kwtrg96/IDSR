"""Tests for src/signals.py against CONTRACTS.md sections 7 and 8 and the planted problems."""
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import pytest

from src.dq_checks import dq_checks
from src.signals import signals
from src.validate import validate_tables

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DISTRICTS = ["Kasese", "Koboko"]


@pytest.fixture(scope="module")
def inputs():
    org = pd.read_csv(DATA / "org_units.csv")
    counts, status, _ = validate_tables(pd.read_csv(DATA / "weekly_counts.csv"),
                                        pd.read_csv(DATA / "reporting_status.csv"), org)
    thresholds = json.loads((ROOT / "config" / "thresholds.json").read_text())
    return counts, status, org, thresholds


def run(inputs, week, counts=None):
    c, status, org, thresholds = inputs
    report, deduped = dq_checks(counts if counts is not None else c, status, org, thresholds, 2026, week)
    return signals(deduped, report, thresholds, DISTRICTS, 2026, week)


def test_week40_matches_contract_example(inputs):  # section 8 example, P7 and P8
    got = [asdict(s) for s in run(inputs, 40)]
    assert got == [
        {"signal_id": "cholera-Kasese-2026W40", "disease": "cholera", "district": "Kasese",
         "epi_year": 2026, "epi_week": 40, "rule": "absolute", "cases": 3, "observed": 3,
         "baseline": None, "threshold": 1, "level": "alert",
         "status_note": "pending laboratory confirmation",
         "rule_source": "Uganda IDSR 3rd ed. (2021), S11, pp. 411-412", "dq_caveat": True},
        {"signal_id": "trypanosomiasis-Koboko-2026W40", "disease": "trypanosomiasis",
         "district": "Koboko", "epi_year": 2026, "epi_week": 40, "rule": "baseline_ratio",
         "cases": 8, "observed": 8, "baseline": 4.0, "threshold": 8.0, "level": "epidemic",
         "status_note": "", "rule_source": "Uganda IDSR 3rd ed. (2021), S11, pp. 538-539",
         "dq_caveat": False},
    ]


def test_matches_ground_truth(inputs):
    gt = json.loads((DATA / "ground_truth.json").read_text())["expected_signals"]
    for key, expected in gt.items():
        week = int(key.split("W")[1])
        assert [s.signal_id for s in run(inputs, week)] == expected


def test_week35_outlier_week(inputs):  # P6: baseline weeks 31-34 = 4, 4, 3, 4
    (s,) = run(inputs, 35)
    assert (s.cases, s.baseline, s.threshold, s.level) == (22, 3.75, 7.5, "epidemic")


def test_one_below_threshold_is_alert(inputs):  # boundary: 7 < 8.0 but 7 > 4.0
    counts = inputs[0].copy()
    m = (counts.org_unit_id == "CyZwgWizfmy") & (counts.epi_week == 40) & (counts.disease == "trypanosomiasis")
    counts.loc[m, "cases"] = 1  # Koboko total 7
    tryp = [s for s in run(inputs, 40, counts) if s.disease == "trypanosomiasis"]
    assert tryp[0].level == "alert" and tryp[0].cases == 7


def test_quiet_weeks_have_no_signals(inputs):  # weeks 36-39 sit below their baselines
    for week in (36, 37, 38, 39):
        assert run(inputs, week) == []


def test_missing_baseline_week_gives_no_signal(inputs):  # week 34 needs week 30, absent
    assert run(inputs, 34) == []


def test_measles_outbreak_note(inputs):
    counts = inputs[0].copy()
    m = (counts.org_unit_id == "NIY73zF93pM") & (counts.disease == "measles")
    counts.loc[m & counts.epi_week.isin([38, 39, 40]), "cases"] = 2  # 6 in 3 weeks
    measles = [s for s in run(inputs, 40, counts) if s.disease == "measles"]
    assert measles[0].level == "alert"
    assert measles[0].status_note.startswith("suspected outbreak")


def test_cholera_never_epidemic(inputs):
    counts = inputs[0].copy()
    m = (counts.org_unit_id == "NIY73zF93pM") & (counts.epi_week == 40) & (counts.disease == "cholera")
    counts.loc[m, "cases"] = 50
    cholera = [s for s in run(inputs, 40, counts) if s.disease == "cholera"]
    assert cholera[0].level == "alert"
