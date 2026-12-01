"""Tests for src/guard.py (CONTRACTS.md section 10). No real LLM is used."""
import json

import pytest

from src.drafter import draft
from src.guard import draft_checked, guard
from src.schemas import NARRATIVE_KEYS
from tests.test_drafter import facts_and_signals


@pytest.fixture(scope="module")
def week40():
    return facts_and_signals(40)


def good_narrative(facts, sigs):
    return draft(facts, sigs, mode="stub")


@pytest.mark.parametrize("week", [35, 38, 40])
def test_stub_always_passes(week):
    facts, sigs = facts_and_signals(week)
    result = guard(draft(facts, sigs), facts, sigs)
    assert result.passed, result.problems


def test_contract_failing_example(week40):  # section 10: two problems
    facts, sigs = week40
    n = good_narrative(facts, sigs)
    n["signals"] = "Kasese is experiencing a cholera outbreak with 5 cases."
    result = guard(n, facts, sigs)
    assert not result.passed
    assert any("rule 2" in p and "5" in p for p in result.problems)
    assert any("rule 3" in p and "outbreak" in p for p in result.problems)


def test_contract_passing_example(week40):  # section 10 passing example
    facts, sigs = week40
    n = {
        "overview": "In epidemiological week 40 of 2026 (28 September to 4 October), Kasese and "
                    "Koboko districts reported a cholera alert and a trypanosomiasis epidemic signal.",
        "signals": "Kasese reported 3 suspected cholera cases with no deaths, an alert pending "
                   "laboratory confirmation. Koboko reported 8 trypanosomiasis cases with no deaths, "
                   "reaching the epidemic (action) threshold of two times the usual number.",
        "data_quality": "Kasese completeness was 67%, below the 80% target, because one facility did "
                        "not report, so the cholera count may be an undercount. Koboko completeness "
                        "was 100%, but timeliness was 67% in both districts.",
        "actions": "For the cholera alert, report case-based information immediately, collect stool "
                   "specimens for laboratory confirmation and search for further cases. For "
                   "trypanosomiasis, conduct active case finding and strengthen vector control.",
    }
    result = guard(n, facts, sigs)
    assert result.passed, result.problems


def test_missing_key_fails(week40):
    facts, sigs = week40
    n = good_narrative(facts, sigs)
    del n["actions"]
    assert "rule 1" in guard(n, facts, sigs).problems[0]


def test_dq_caveat_district_must_be_named(week40):
    facts, sigs = week40
    n = good_narrative(facts, sigs)
    n["data_quality"] = "Reporting was mostly complete."
    assert any("rule 4" in p and "Kasese" in p for p in guard(n, facts, sigs).problems)


def test_other_disease_and_district_fail(week40):
    facts, sigs = week40
    n = good_narrative(facts, sigs)
    n["actions"] += " Watch for malaria in Gulu District."
    problems = guard(n, facts, sigs).problems
    assert any("malaria" in p for p in problems)
    assert any("Gulu District" in p for p in problems)


def test_epidemic_word_allowed_for_epidemic_signal(week40):
    facts, sigs = week40
    n = good_narrative(facts, sigs)
    n["signals"] += " The trypanosomiasis epidemic in Koboko needs a response."
    assert guard(n, facts, sigs).passed


def test_llm_good_first_time(week40):
    facts, sigs = week40
    reply = json.dumps(good_narrative(facts, sigs))
    out = draft_checked(facts, sigs, mode="llm", call=lambda m: reply)
    assert (out["mode_used"], out["attempts"], out["guard"].passed) == ("llm", 1, True)


def test_llm_fixed_on_retry(week40):
    facts, sigs = week40
    bad = dict(good_narrative(facts, sigs), signals="A cholera outbreak with 5 cases.")
    replies = iter([json.dumps(bad), json.dumps(good_narrative(facts, sigs))])
    seen = []

    def fake(messages):
        seen.append(messages[1]["content"])
        return next(replies)

    out = draft_checked(facts, sigs, mode="llm", call=fake)
    assert (out["mode_used"], out["attempts"]) == ("llm", 2)
    assert "rule 2" in seen[1]  # the guard problems were sent back to the model


def test_llm_fails_twice_falls_back_to_stub(week40):
    facts, sigs = week40
    out = draft_checked(facts, sigs, mode="llm", call=lambda m: "not json")
    assert out["mode_used"].startswith("stub")
    assert out["guard"].passed
    assert len(out["llm_problems"]) == 2


def test_stub_mode(week40):
    out = draft_checked(*week40)
    assert out["mode_used"] == "stub" and out["guard"].passed
    assert sorted(out["narrative"]) == sorted(NARRATIVE_KEYS)
