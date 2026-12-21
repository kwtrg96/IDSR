"""Tests for src/render.py (layout of the bulletin, Uganda IDSR 2021 Annex 8J).

Uses the synthetic week-40 and week-38 facts built in tests/test_drafter.py and the
stub narrative, so no LLM is needed.
"""
import copy

import pytest

from src.drafter import draft
from src.render import render_bulletin
from src.signoff import DRAFT_STATUS
from tests.test_drafter import facts_and_signals


@pytest.fixture(scope="module")
def week40():
    facts, sigs = facts_and_signals(40)
    return facts, sigs, draft(facts, sigs, mode="stub")


def test_typical_week_has_all_sections(week40):
    facts, sigs, narrative = week40
    text = render_bulletin(facts, sigs, narrative, DRAFT_STATUS)
    assert text.startswith("# Weekly IDSR Epidemiological Bulletin: Epi Week 40, 2026")
    assert f"**Status:** {DRAFT_STATUS}" in text
    assert "SYNTHETIC DATA" in text
    for heading in ["## Table 1. Priority diseases", "## Table 2. Reporting",
                    "## Overview", "## Signals this week", "## Data quality",
                    "## Recommended actions", "## Signal details"]:
        assert heading in text
    assert "| Cholera | 3 | 0 | 0.0 | Kasese | – |" in text
    assert "| Kasese | 67 | 67 |" in text
    for paragraph in narrative.values():  # every narrative paragraph is printed as given
        assert paragraph in text


def test_quiet_week_has_no_signal_table():  # edge case: no thresholds crossed
    facts, sigs = facts_and_signals(38)
    assert sigs == []
    text = render_bulletin(facts, sigs, draft(facts, sigs, mode="stub"), DRAFT_STATUS)
    assert "## Signal details" not in text
    assert "## Table 1. Priority diseases" in text


def test_missing_cfr_and_population_are_shown_as_text(week40):  # edge case: None values
    facts, sigs, narrative = week40
    facts = copy.deepcopy(facts)
    facts["disease_table"][0]["cfr_pct"] = None
    if facts["rates_per_100k"]:
        facts["rates_per_100k"][0]["per_100k"] = None
    text = render_bulletin(facts, sigs, narrative, DRAFT_STATUS)
    assert "| – |" in text
    if facts["rates_per_100k"]:
        assert "population not available" in text


def test_missing_narrative_key_raises(week40):  # invalid input
    facts, sigs, narrative = week40
    broken = {k: v for k, v in narrative.items() if k != "actions"}
    with pytest.raises(KeyError):
        render_bulletin(facts, sigs, broken, DRAFT_STATUS)
