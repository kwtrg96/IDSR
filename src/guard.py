"""guard(): check a draft narrative against the facts and signals (CONTRACTS.md section 10).

Rules:
1. Exactly the four NARRATIVE_KEYS.
2. Every number in the text appears in the facts or the signals.
3. A disease with no epidemic-level signal is never called an outbreak, an
   epidemic or confirmed ("suspected outbreak" is allowed for the measles note).
4. Every district in dq_caveats is named in "data_quality".
5. No other IDSR disease, and no "<Name> District" outside the facts.

draft_checked() runs the drafter and the guard together: an LLM draft that fails
gets one retry with the problems as feedback, then falls back to the stub.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import re
from typing import Callable

from src.drafter import DISEASE_NAMES, draft
from src.schemas import NARRATIVE_KEYS, GuardResult

NUMBER = re.compile(r"\d+(?:\.\d+)?")
STRONG_WORDS = re.compile(r"\b(outbreaks?|epidemics?|confirmed)\b", re.IGNORECASE)
DISTRICT_NAME = re.compile(r"\b([A-Z][a-z]+) [Dd]istrict\b")

# Words that identify each disease in text
DISEASE_TERMS = {
    "cholera": ["cholera"],
    "ebola_marburg": ["ebola", "marburg"],
    "measles": ["measles"],
    "trypanosomiasis": ["trypanosomiasis", "sleeping sickness"],
}
# Other IDSR priority diseases that must not appear in this bulletin
OTHER_DISEASES = ["malaria", "polio", "acute flaccid paralysis", "meningitis", "yellow fever",
                  "anthrax", "plague", "typhoid", "dysentery", "rabies", "mpox", "monkeypox",
                  "covid", "influenza", "dengue", "rift valley", "crimean-congo", "tuberculosis",
                  "hepatitis", "diphtheria", "pertussis", "tetanus", "leprosy", "guinea worm"]


def _numbers_in(obj) -> set[float]:
    """Every number inside a nested dict/list of facts or signals (including dates and IDs)."""
    found: set[float] = set()
    if isinstance(obj, bool) or obj is None:
        return found
    if isinstance(obj, (int, float)):
        found.add(float(obj))
    elif isinstance(obj, str):
        found.update(float(n) for n in NUMBER.findall(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            found |= _numbers_in(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            found |= _numbers_in(v)
    return found


def _clauses(text: str) -> list[str]:
    return [c for c in re.split(r"[.;:!?]\s*", text) if c.strip()]


def guard(narrative: dict, facts: dict, signals: list[dict]) -> GuardResult:
    problems: list[str] = []

    # Rule 1: keys
    if not isinstance(narrative, dict) or sorted(narrative) != sorted(NARRATIVE_KEYS):
        keys = sorted(narrative) if isinstance(narrative, dict) else type(narrative).__name__
        return GuardResult(False, [f"rule 1: keys must be {NARRATIVE_KEYS}, got {keys}"])
    text = " ".join(str(v) for v in narrative.values())

    # Rule 2: numbers
    allowed = _numbers_in(facts) | _numbers_in(signals)
    for n in sorted({float(x) for x in NUMBER.findall(text)}):
        if not any(abs(n - a) < 1e-9 for a in allowed):
            problems.append(f"rule 2: the number {n:g} is not in the facts or signals")

    # Rule 3: no strong words for diseases without an epidemic-level signal.
    # Each strong word is attributed to the nearest disease name in its clause.
    epidemic_diseases = {s["disease"] for s in signals if s["level"] == "epidemic"}
    for clause in _clauses(text):
        lower = clause.lower().replace("suspected outbreak", "")
        mentions = [(m.start(), disease) for disease, terms in DISEASE_TERMS.items()
                    for t in terms for m in re.finditer(re.escape(t), lower)]
        if not mentions:
            continue
        for word in STRONG_WORDS.finditer(lower):
            nearest = min(mentions, key=lambda m: abs(m[0] - word.start()))[1]
            if nearest not in epidemic_diseases:
                problems.append(f"rule 3: '{word.group(0)}' used for {DISEASE_NAMES[nearest]}, "
                                "which has no epidemic-level signal")

    # Rule 4: every DQ-caveat district named in data_quality
    for district in facts.get("dq_caveats", []):
        if district not in narrative["data_quality"]:
            problems.append(f"rule 4: data_quality must name {district} (completeness below target)")

    # Rule 5: no other diseases or districts
    lower_text = text.lower()
    for name in OTHER_DISEASES:
        if re.search(r"\b" + re.escape(name) + r"\b", lower_text):
            problems.append(f"rule 5: '{name}' is not a disease in this bulletin")
    known = {d for d in facts.get("reporting", {}) if d != "all"}
    for name in set(DISTRICT_NAME.findall(text)):
        if name not in known:
            problems.append(f"rule 5: '{name} District' is not a district in this bulletin")

    return GuardResult(passed=not problems, problems=problems)


def draft_checked(facts: dict, signals: list[dict], mode: str = "stub",
                  call: Callable[[list[dict]], str] | None = None,
                  reviewer_comment: str | None = None) -> dict:
    """Draft, guard, retry once with feedback, then fall back to the stub.

    Returns {"narrative", "guard", "mode_used", "attempts", "llm_problems"}.
    """
    if mode == "stub":
        narrative = draft(facts, signals, mode="stub")
        return {"narrative": narrative, "guard": guard(narrative, facts, signals),
                "mode_used": "stub", "attempts": 1, "llm_problems": []}

    feedback = reviewer_comment
    llm_problems: list[str] = []
    for attempt in (1, 2):
        try:
            narrative = draft(facts, signals, mode="llm", call=call, feedback=feedback)
            result = guard(narrative, facts, signals)
            if result.passed:
                return {"narrative": narrative, "guard": result, "mode_used": "llm",
                        "attempts": attempt, "llm_problems": llm_problems}
            problems = result.problems
        except (ValueError, RuntimeError) as err:
            problems = [f"drafter error: {err}"]
        llm_problems += [f"attempt {attempt}: {p}" for p in problems]
        feedback = "\n".join(([reviewer_comment] if reviewer_comment else []) + problems)

    narrative = draft(facts, signals, mode="stub")
    return {"narrative": narrative, "guard": guard(narrative, facts, signals),
            "mode_used": "stub (LLM draft unavailable or failed twice)", "attempts": 2,
            "llm_problems": llm_problems}
