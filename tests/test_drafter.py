"""Tests for src/drafter.py (CONTRACTS.md section 10). No real LLM is used."""
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import pytest

from src.drafter import build_messages, draft
from src.dq_checks import dq_checks
from src.facts import build_facts, facts_to_dict
from src.schemas import NARRATIVE_KEYS
from src.signals import signals as find_signals
from src.validate import validate_tables

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def facts_and_signals(week):
    raw_counts = pd.read_csv(DATA / "weekly_counts.csv")
    raw_status = pd.read_csv(DATA / "reporting_status.csv")
    org = pd.read_csv(DATA / "org_units.csv")
    population = pd.read_csv(DATA / "district_population.csv")
    thresholds = json.loads((ROOT / "config" / "thresholds.json").read_text())
    counts, status, rejected = validate_tables(raw_counts, raw_status, org)
    report, deduped = dq_checks(counts, status, org, thresholds, 2026, week)
    sigs = find_signals(deduped, report, thresholds, sorted(org.district.unique()), 2026, week)
    facts = build_facts(deduped, report, sigs, rejected,
                        {"weekly_counts": raw_counts, "reporting_status": raw_status},
                        population, 2026, week)
    return facts_to_dict(facts), [asdict(s) for s in sigs]


def test_stub_has_exactly_the_four_keys():
    narrative = draft(*facts_and_signals(40))
    assert sorted(narrative) == sorted(NARRATIVE_KEYS)
    assert all(isinstance(v, str) and v for v in narrative.values())


def test_stub_week40_content():
    n = draft(*facts_and_signals(40))
    assert "week 40 of 2026 (28 September to 4 October)" in n["overview"]
    assert "Kasese reported 3 suspected cholera cases, an alert, " \
           "pending laboratory confirmation." in n["signals"]
    assert "Kasese and Koboko reported" in n["overview"]
    assert "two times the usual number (baseline 4 cases per week)" in n["signals"]
    assert "Kasese: completeness 67%, timeliness 67%." in n["data_quality"]
    assert "Kasese is below the completeness target" in n["data_quality"]
    assert "stool specimens" in n["actions"]


def test_stub_never_calls_an_alert_an_outbreak():
    text = " ".join(draft(*facts_and_signals(40)).values()).lower()
    assert "outbreak" not in text and "confirmed" not in text.replace("confirmed cases", "")


def test_stub_quiet_week():
    n = draft(*facts_and_signals(38))
    assert "no disease crossed an alert or epidemic threshold" in n["overview"]


def test_llm_mode_with_fake_model():
    facts, sigs = facts_and_signals(40)
    fake_reply = json.dumps({k: f"{k} text" for k in NARRATIVE_KEYS})
    seen = {}

    def fake_call(messages):
        seen["messages"] = messages
        return fake_reply

    n = draft(facts, sigs, mode="llm", call=fake_call)
    assert n["overview"] == "overview text"
    assert seen["messages"][0]["role"] == "system"
    assert '"epi_week": 40' in seen["messages"][1]["content"]


def test_llm_bad_json_raises():
    facts, sigs = facts_and_signals(40)
    with pytest.raises(ValueError, match="valid JSON"):
        draft(facts, sigs, mode="llm", call=lambda m: "not json")


def test_llm_wrong_keys_raises():
    facts, sigs = facts_and_signals(40)
    with pytest.raises(ValueError, match="expected"):
        draft(facts, sigs, mode="llm", call=lambda m: json.dumps({"summary": "x"}))


def test_feedback_is_sent_to_model():
    facts, sigs = facts_and_signals(40)
    messages = build_messages(facts, sigs, feedback="5 is not in the facts")
    assert "5 is not in the facts" in messages[1]["content"]
