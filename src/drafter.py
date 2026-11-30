"""draft(): turn BulletinFacts and Signals into the four narrative paragraphs (CONTRACTS.md section 10).

Two modes:
- "stub": a fixed template filled from the facts. No LLM. Used by tests, CI and
  whenever the model is unavailable.
- "llm": sends facts and signals to a language model (Gemma 3 via Ollama, in
  src/llm.py) and reads back a JSON object. The model only writes words; every
  number comes from the facts, and the guard checks this afterwards.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import json
from datetime import date
from pathlib import Path
from typing import Callable

from src.schemas import NARRATIVE_KEYS

PROMPT_FILE = Path(__file__).resolve().parent.parent / "prompts" / "drafter_system.md"

DISEASE_NAMES = {
    "cholera": "cholera",
    "ebola_marburg": "Ebola or Marburg virus disease",
    "measles": "measles",
    "trypanosomiasis": "trypanosomiasis (sleeping sickness)",
}

# Next steps in words only (no numbers), summarised from Uganda IDSR 2021, Section 11.
ACTIONS = {
    ("cholera", "alert"): "report case-based information immediately, collect stool specimens "
                          "for laboratory confirmation and search for further cases",
    ("ebola_marburg", "alert"): "isolate the patient, notify the district immediately and collect "
                                "specimens for laboratory confirmation under strict infection "
                                "prevention and control",
    ("measles", "alert"): "report case-based information, collect blood specimens for laboratory "
                          "confirmation and check the vaccination status of contacts",
    ("trypanosomiasis", "alert"): "review recent cases and strengthen active case finding",
    ("trypanosomiasis", "epidemic"): "conduct active case finding and screening, make sure confirmed "
                                     "cases are treated and strengthen vector control",
}


def _day_month(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B')}"


def _join(names: list[str]) -> str:
    """'A', 'A and B', 'A, B and C'."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _signal_sentence(s: dict) -> str:
    name = DISEASE_NAMES[s["disease"]]
    # Signals carry cases, not deaths; deaths are reported in the disease table.
    text = f"{s['district']} reported {_plural(s['cases'], 'suspected ' + name + ' case')}"
    if s["rule"] == "baseline_ratio" and s["level"] == "epidemic":
        text += (", reaching the epidemic (action) threshold of two times the usual number "
                 f"(baseline {s['baseline']:g} cases per week)")
    elif s["rule"] == "baseline_ratio":
        text += f", an alert: above the usual number (baseline {s['baseline']:g} cases per week)"
    else:
        text += ", an alert"
    if s.get("status_note"):
        text += f", {s['status_note']}"
    text += "."
    if s.get("dq_caveat"):
        text += (f" Completeness in {s['district']} was below target, "
                 "so this count may be an undercount.")
    return text


def draft_stub(facts: dict, signals: list[dict]) -> dict:
    """Template narrative built only from the facts and signals."""
    week, year = facts["epi_week"], facts["epi_year"]
    span = f"{_day_month(facts['week_start'])} to {_day_month(facts['week_end'])}"
    districts = [d for d in facts["reporting"] if d != "all"]

    if signals:
        found = "; ".join(f"{DISEASE_NAMES[s['disease']]} {s['level']} in {s['district']}"
                          for s in signals)
        overview = (f"In epidemiological week {week} of {year} ({span}), "
                    f"{_join(districts)} reported the following signals: {found}.")
        signal_text = " ".join(_signal_sentence(s) for s in signals)
    else:
        overview = (f"In epidemiological week {week} of {year} ({span}), no disease crossed an "
                    f"alert or epidemic threshold in {_join(districts)}.")
        signal_text = "No alert or epidemic thresholds were crossed this week."

    target_c, target_t = facts["targets"]["completeness_pct"], facts["targets"]["timeliness_pct"]
    parts = [f"{d}: completeness {facts['reporting'][d]['completeness_pct']}%, "
             f"timeliness {facts['reporting'][d]['timeliness_pct']}%." for d in districts]
    dq = (" ".join(parts) + f" The target is {target_c}% for completeness and "
          f"{target_t}% for timeliness.")
    for d in facts["dq_caveats"]:
        dq += f" {d} is below the completeness target, so its counts may be incomplete."
    if facts["rejected_row_count"]:
        dq += (f" {_plural(facts['rejected_row_count'], 'input row')} failed validation "
               "and were not included.")

    steps = []
    for s in signals:
        action = ACTIONS.get((s["disease"], s["level"]))
        if action:
            steps.append(f"For the {DISEASE_NAMES[s['disease']]} {s['level']} in "
                         f"{s['district']}, {action}.")
    if facts["dq_caveats"]:
        steps.append(f"Follow up missing reports in {_join(facts['dq_caveats'])}.")
    actions = " ".join(steps) or "Continue routine surveillance and weekly reporting."

    return {"overview": overview, "signals": signal_text, "data_quality": dq, "actions": actions}


def build_messages(facts: dict, signals: list[dict], feedback: str | None = None) -> list[dict]:
    """System + user messages for the LLM. feedback = guard problems or reviewer comment."""
    user = {"facts": facts, "signals": signals}
    content = "Write the bulletin narrative for this week.\n\n" + json.dumps(user, indent=2)
    if feedback:
        content += ("\n\nYour previous draft was rejected. Fix these problems:\n" + feedback)
    return [{"role": "system", "content": PROMPT_FILE.read_text()},
            {"role": "user", "content": content}]


def draft_llm(facts: dict, signals: list[dict], call: Callable[[list[dict]], str],
              feedback: str | None = None) -> dict:
    """Ask the model for the narrative. call(messages) -> JSON text (src.llm.call_llm)."""
    text = call(build_messages(facts, signals, feedback))
    try:
        narrative = json.loads(text)
    except json.JSONDecodeError as err:
        raise ValueError(f"model did not return valid JSON: {err}") from err
    if not isinstance(narrative, dict) or sorted(narrative) != sorted(NARRATIVE_KEYS):
        raise ValueError(f"model returned keys {sorted(narrative) if isinstance(narrative, dict) else type(narrative)}; "
                         f"expected {NARRATIVE_KEYS}")
    if not all(isinstance(v, str) for v in narrative.values()):
        raise ValueError("every narrative value must be text")
    return narrative


def draft(facts: dict, signals: list[dict], mode: str = "stub",
          call: Callable[[list[dict]], str] | None = None, feedback: str | None = None) -> dict:
    """Return {overview, signals, data_quality, actions}."""
    if mode == "stub":
        return draft_stub(facts, signals)
    if mode == "llm":
        if call is None:
            from src.llm import call_llm  # imported only when the LLM is used
            call = call_llm
        return draft_llm(facts, signals, call, feedback)
    raise ValueError(f"mode must be 'stub' or 'llm', not {mode!r}")
