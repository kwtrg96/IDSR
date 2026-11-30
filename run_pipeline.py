"""Run the IDSR Bulletin Agent for one epi week.

TEMPORARY GLUE (Task 4d). In Task 6 this file is regenerated from INSTRUCTIONS.md.

    python run_pipeline.py --year 2026 --week 40          # stub drafter (no LLM)
    python run_pipeline.py --year 2026 --week 40 --llm    # Gemma 3 via Ollama

Steps: validate -> dq_checks -> signals -> facts -> draft + guard -> render.
Writes outputs/<year>W<week>/. Nothing is final until a person signs off
(src/app_signoff.py).
"""
import argparse
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from src.dq_checks import dq_checks
from src.facts import build_facts, facts_to_dict
from src.guard import draft_checked
from src.render import render_bulletin
from src.signals import signals as find_signals
from src.validate import validate_tables

ROOT = Path(__file__).resolve().parent


def run(epi_year: int, epi_week: int, mode: str = "stub", data_dir: Path = ROOT / "data",
        config_file: Path = ROOT / "config" / "thresholds.json", out_root: Path = ROOT / "outputs",
        call=None, reviewer_comment: str | None = None) -> dict:
    # 1. Read inputs
    raw_counts = pd.read_csv(data_dir / "weekly_counts.csv")
    raw_status = pd.read_csv(data_dir / "reporting_status.csv")
    org_units = pd.read_csv(data_dir / "org_units.csv")
    population = pd.read_csv(data_dir / "district_population.csv")
    thresholds = json.loads(Path(config_file).read_text())

    # 2. Validate (CONTRACTS.md section 4)
    counts, status, rejected = validate_tables(raw_counts, raw_status, org_units)
    # 3. Data quality (section 5)
    dq_report, deduped = dq_checks(counts, status, org_units, thresholds, epi_year, epi_week)
    # 4. Signals (sections 7-8)
    districts = sorted(org_units.district.unique())
    sigs = find_signals(deduped, dq_report, thresholds, districts, epi_year, epi_week)
    # 5. Facts (section 9)
    facts = facts_to_dict(build_facts(
        deduped, dq_report, sigs, rejected,
        {"weekly_counts": raw_counts, "reporting_status": raw_status},
        population, epi_year, epi_week))
    signal_dicts = [asdict(s) for s in sigs]
    # 6. Draft + guard (section 10)
    drafted = draft_checked(facts, signal_dicts, mode=mode, call=call,
                            reviewer_comment=reviewer_comment)
    # 7. Render and write
    status_line = "DRAFT: awaiting human sign-off"
    bulletin = render_bulletin(facts, signal_dicts, drafted["narrative"], status_line)

    out = Path(out_root) / f"{epi_year}W{epi_week:02d}"
    out.mkdir(parents=True, exist_ok=True)
    rejected.to_csv(out / "rejected_rows.csv", index=False)
    (out / "dq_report.json").write_text(json.dumps(asdict(dq_report), indent=2))
    (out / "signals.json").write_text(json.dumps(signal_dicts, indent=2))
    (out / "bulletin_facts.json").write_text(json.dumps(facts, indent=2))
    (out / "narrative.json").write_text(json.dumps(drafted["narrative"], indent=2))
    guard_info = {"passed": drafted["guard"].passed, "problems": drafted["guard"].problems,
                  "mode_used": drafted["mode_used"], "attempts": drafted["attempts"],
                  "llm_problems": drafted["llm_problems"]}
    (out / "guard_result.json").write_text(json.dumps(guard_info, indent=2))
    (out / "bulletin_draft.md").write_text(bulletin)

    return {"out_dir": out, "facts": facts, "signals": signal_dicts,
            "narrative": drafted["narrative"], "guard": guard_info,
            "rejected_rows": len(rejected)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Draft the weekly IDSR bulletin for one epi week.")
    parser.add_argument("--year", type=int, required=True, help="epi year, e.g. 2026")
    parser.add_argument("--week", type=int, required=True, help="epi week, 1-53")
    parser.add_argument("--llm", action="store_true",
                        help="draft with Gemma 3 via Ollama (default: stub drafter, no LLM)")
    args = parser.parse_args()

    result = run(args.year, args.week, mode="llm" if args.llm else "stub")
    g = result["guard"]
    print(f"Epi week {args.week} of {args.year}: {len(result['signals'])} signal(s)")
    for s in result["signals"]:
        print(f"  - {s['signal_id']}: {s['level']} ({s['cases']} cases, threshold {s['threshold']:g})")
    print(f"Drafter: {g['mode_used']}; guard {'PASSED' if g['passed'] else 'FAILED'}")
    for p in g["problems"] + g["llm_problems"]:
        print(f"  ! {p}")
    print(f"Wrote {result['out_dir']} (bulletin_draft.md is a DRAFT until signed off)")


if __name__ == "__main__":
    main()
