"""Tests for src/facts.py against the CONTRACTS.md section 9 example."""
import json
from pathlib import Path

import pandas as pd
import pytest

from src.dq_checks import dq_checks
from src.facts import build_facts, facts_to_dict
from src.signals import signals
from src.validate import validate_tables

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def make_facts(week):
    raw_counts = pd.read_csv(DATA / "weekly_counts.csv")
    raw_status = pd.read_csv(DATA / "reporting_status.csv")
    org = pd.read_csv(DATA / "org_units.csv")
    population = pd.read_csv(DATA / "district_population.csv")
    thresholds = json.loads((ROOT / "config" / "thresholds.json").read_text())
    counts, status, rejected = validate_tables(raw_counts, raw_status, org)
    report, deduped = dq_checks(counts, status, org, thresholds, 2026, week)
    sigs = signals(deduped, report, thresholds, sorted(org.district.unique()), 2026, week)
    raw = {"weekly_counts": raw_counts, "reporting_status": raw_status}
    return build_facts(deduped, report, sigs, rejected, raw, population, 2026, week)


def test_week40_matches_contract_example():
    assert facts_to_dict(make_facts(40)) == {
        "epi_year": 2026, "epi_week": 40, "week_start": "2026-09-28", "week_end": "2026-10-04",
        "disease_table": [
            {"disease": "cholera", "cases": 3, "deaths": 0, "cfr_pct": 0.0,
             "districts_in_alert": ["Kasese"], "districts_in_epidemic": []},
            {"disease": "ebola_marburg", "cases": 0, "deaths": 0, "cfr_pct": None,
             "districts_in_alert": [], "districts_in_epidemic": []},
            {"disease": "measles", "cases": 0, "deaths": 0, "cfr_pct": None,
             "districts_in_alert": [], "districts_in_epidemic": []},
            {"disease": "trypanosomiasis", "cases": 8, "deaths": 0, "cfr_pct": 0.0,
             "districts_in_alert": [], "districts_in_epidemic": ["Koboko"]},
        ],
        "reporting": {"Kasese": {"timeliness_pct": 67, "completeness_pct": 67},
                      "Koboko": {"timeliness_pct": 67, "completeness_pct": 100},
                      "all": {"timeliness_pct": 67, "completeness_pct": 83}},
        "targets": {"completeness_pct": 80, "timeliness_pct": 80},
        "dq_caveats": ["Kasese"],
        "rejected_row_count": 0,
        "rates_per_100k": [
            {"district": "Kasese", "disease": "cholera", "per_100k": 0.35},
            {"district": "Koboko", "disease": "trypanosomiasis", "per_100k": 2.94}],
        "signals": ["cholera-Kasese-2026W40", "trypanosomiasis-Koboko-2026W40"],
    }


def test_rejected_row_counted_when_in_window():  # P3 is week 33: inside the week-35 window
    assert make_facts(35).rejected_row_count == 1
    assert make_facts(38).rejected_row_count == 0  # window 34-38 excludes week 33


def test_week35_cfr_and_epidemic():
    f = make_facts(35)
    tryp = f.disease_table[3]
    assert (tryp["cases"], tryp["deaths"], tryp["districts_in_epidemic"]) == (22, 0, ["Koboko"])


def test_facts_are_json_serialisable():
    json.dumps(facts_to_dict(make_facts(40)))


def test_missing_population_gives_null_rate():
    raw_counts = pd.read_csv(DATA / "weekly_counts.csv")
    raw_status = pd.read_csv(DATA / "reporting_status.csv")
    org = pd.read_csv(DATA / "org_units.csv")
    thresholds = json.loads((ROOT / "config" / "thresholds.json").read_text())
    counts, status, rejected = validate_tables(raw_counts, raw_status, org)
    report, deduped = dq_checks(counts, status, org, thresholds, 2026, 40)
    sigs = signals(deduped, report, thresholds, ["Kasese", "Koboko"], 2026, 40)
    only_koboko = pd.read_csv(DATA / "district_population.csv").query("district == 'Koboko'")
    f = build_facts(deduped, report, sigs, rejected,
                    {"weekly_counts": raw_counts, "reporting_status": raw_status},
                    only_koboko, 2026, 40)
    kasese = next(r for r in f.rates_per_100k if r["district"] == "Kasese")
    assert kasese["per_100k"] is None
