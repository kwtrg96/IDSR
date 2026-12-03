"""Generated from INSTRUCTIONS.md.

Runs the weekly bulletin pipeline: read, validate, data-quality checks, signals,
facts, guarded narrative, rendered DRAFT bulletin, output files.

Usage:
    python run_pipeline.py --year 2026 --week 40          # stub drafter
    python run_pipeline.py --year 2026 --week 40 --llm    # Gemma 3 via Ollama
"""

import argparse
import dataclasses
import json
from pathlib import Path

import pandas as pd

from src.validate import validate_tables
from src.dq_checks import dq_checks
from src.signals import signals as find_signals
from src.facts import build_facts, facts_to_dict
from src.guard import draft_checked
from src.render import render_bulletin

PROJECT_DIR = Path(__file__).resolve().parent


def _write_json(path: Path, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def run(
    epi_year: int,
    epi_week: int,
    mode: str = "stub",
    data_dir: Path = PROJECT_DIR / "data",
    config_file: Path = PROJECT_DIR / "config" / "thresholds.json",
    out_root: Path = PROJECT_DIR / "outputs",
    call=None,
    reviewer_comment=None,
) -> dict:
    """Run steps 1 to 10 of INSTRUCTIONS.md and return the results."""
    data_dir = Path(data_dir)
    config_file = Path(config_file)
    out_root = Path(out_root)

    # Step 1: read the five input files; keep the weekly CSVs as raw tables.
    raw_counts = pd.read_csv(data_dir / "weekly_counts.csv")
    raw_status = pd.read_csv(data_dir / "reporting_status.csv")
    org_units = pd.read_csv(data_dir / "org_units.csv")
    population = pd.read_csv(data_dir / "district_population.csv")
    with open(config_file, encoding="utf-8") as f:
        thresholds = json.load(f)

    # Step 2: validate (a ValueError stops the run).
    clean_counts, clean_status, rejected_rows = validate_tables(
        raw_counts.copy(), raw_status.copy(), org_units
    )

    # Step 3: data-quality checks; use the de-duplicated counts from here on.
    dq_report, dedup_counts = dq_checks(
        clean_counts, clean_status, org_units, thresholds, epi_year, epi_week
    )

    # Step 4: find signals.
    districts = sorted(org_units["district"].unique())
    signal_list = find_signals(
        dedup_counts, dq_report, thresholds, districts, epi_year, epi_week
    )

    # Step 5: signals as plain dictionaries.
    signal_dicts = [dataclasses.asdict(s) for s in signal_list]

    # Step 6: build the facts.
    facts_obj = build_facts(
        dedup_counts,
        dq_report,
        signal_list,
        rejected_rows,
        {"weekly_counts": raw_counts, "reporting_status": raw_status},
        population,
        epi_year,
        epi_week,
    )
    facts = facts_to_dict(facts_obj)

    # Step 7: draft and check the narrative.
    drafted = draft_checked(facts, signal_dicts, mode, call, reviewer_comment)
    narrative = drafted["narrative"]
    guard_result = drafted["guard"]
    mode_used = drafted["mode_used"]
    attempts = drafted["attempts"]
    llm_problems = drafted["llm_problems"]

    # Step 8: render the bulletin as a draft.
    bulletin = render_bulletin(
        facts, signal_dicts, narrative, "DRAFT: awaiting human sign-off"
    )

    # Step 9: write the outputs.
    out_dir = out_root / f"{epi_year}W{epi_week:02d}"
    out_dir.mkdir(parents=True, exist_ok=True)

    guard = {
        "passed": guard_result.passed,
        "problems": guard_result.problems,
        "mode_used": mode_used,
        "attempts": attempts,
        "llm_problems": llm_problems,
    }

    rejected_rows.to_csv(out_dir / "rejected_rows.csv", index=False)
    _write_json(out_dir / "dq_report.json", dataclasses.asdict(dq_report))
    _write_json(out_dir / "signals.json", signal_dicts)
    _write_json(out_dir / "bulletin_facts.json", facts)
    _write_json(out_dir / "narrative.json", narrative)
    _write_json(out_dir / "guard_result.json", guard)
    with open(out_dir / "bulletin_draft.md", "w", encoding="utf-8") as f:
        f.write(bulletin)

    # Step 10: return results for the app and tests.
    return {
        "out_dir": out_dir,
        "facts": facts,
        "signals": signal_dicts,
        "narrative": narrative,
        "guard": guard,
        "rejected_rows": len(rejected_rows),
    }
    # Step 11: stop. The bulletin stays a DRAFT until signed off in
    # `streamlit run src/app_signoff.py`.


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the weekly bulletin pipeline (output is a DRAFT)."
    )
    parser.add_argument("--year", type=int, required=True, help="Epi year, e.g. 2026")
    parser.add_argument("--week", type=int, required=True, help="Epi week, e.g. 40")
    parser.add_argument(
        "--llm", action="store_true", help="Use the LLM drafter (Gemma 3 via Ollama)"
    )
    args = parser.parse_args()

    mode = "llm" if args.llm else "stub"
    result = run(args.year, args.week, mode=mode)

    print(f"Epi week {args.week}, {args.year}: {len(result['signals'])} signal(s)")
    for s in result["signals"]:
        print(
            f"  {s['signal_id']}: level={s['level']}, "
            f"cases={s['cases']}, threshold={s['threshold']}"
        )

    guard = result["guard"]
    status = "PASSED" if guard["passed"] else "FAILED"
    print(f"Drafter used: {guard['mode_used']}; guard {status}")
    for problem in guard["problems"]:
        print(f"  - {problem}")

    print(f"Outputs written to: {result['out_dir']}")
    print(
        "Reminder: the bulletin is a DRAFT until a person signs it off "
        "(streamlit run src/app_signoff.py)."
    )


if __name__ == "__main__":
    main()