# INSTRUCTIONS.md: how the pipeline runs, in plain language

This file describes, step by step, what `run_pipeline.py` must do. It is written
for people first. `run_pipeline.py` is generated from this file (Task 6): if the
two disagree, this file is right and the glue is regenerated.

Every component named here already exists in `src/` and has its own contract in
`CONTRACTS.md`. The glue only reads files, calls the components in order, and
writes files. It does no calculations of its own.

## Inputs

The user gives:
- **epi year** and **epi week** (for example 2026 and 40), and
- the choice of drafter: the **stub** (default, no LLM) or the **LLM** (Gemma 3 via
  Ollama, chosen with `--llm`).

The pipeline reads these files:

| File | Contract |
|---|---|
| `data/weekly_counts.csv` | section 1 |
| `data/reporting_status.csv` | section 2 |
| `data/org_units.csv` | section 3a |
| `data/district_population.csv` | section 3b |
| `config/thresholds.json` | section 7 |

## Steps

1. **Read** the five input files. Keep the two weekly CSVs exactly as read
   ("raw tables"); step 6 needs them to find the week of each rejected row.

2. **Validate** the two weekly tables with
   `validate_tables(counts, status, org_units)` from `src/validate.py`.
   It returns the clean counts, the clean reporting status and `rejected_rows`.
   If it raises `ValueError` (a missing column, for example), stop: nothing
   downstream may run on a table with the wrong shape.

3. **Check data quality** with
   `dq_checks(clean_counts, clean_status, org_units, thresholds, year, week)`
   from `src/dq_checks.py`. It returns the DQReport and the counts with
   duplicate rows removed. Use the de-duplicated counts from here on.

4. **Find signals** with
   `signals(deduplicated_counts, dq_report, thresholds, districts, year, week)`
   from `src/signals.py`, where `districts` is the sorted list of districts in
   `org_units`.

5. **Turn each Signal into a plain dictionary** (`dataclasses.asdict`), because the
   drafter, the guard and the output files all use dictionaries.

6. **Build the facts** with `build_facts(...)` from `src/facts.py`, passing the
   de-duplicated counts, the DQReport, the Signals, `rejected_rows`, the raw
   tables as `{"weekly_counts": ..., "reporting_status": ...}`, the population
   table, the year and the week. Convert the result with `facts_to_dict`.

7. **Draft and check the narrative** with
   `draft_checked(facts, signal_dicts, mode, call, reviewer_comment)` from
   `src/guard.py`. `mode` is `"stub"` or `"llm"`. It drafts, runs the guard,
   retries an LLM draft once with the guard's problems as feedback, and falls
   back to the stub if the LLM fails twice. It returns ONE dictionary (not a
   tuple) with the keys `"narrative"` (dict of the four paragraphs), `"guard"`
   (a GuardResult with `.passed` and `.problems`), `"mode_used"` (text),
   `"attempts"` (number) and `"llm_problems"` (list). Read each value by its key,
   for example `drafted = draft_checked(...)` then `drafted["narrative"]`.

8. **Render the bulletin** with
   `render_bulletin(facts, signal_dicts, narrative, "DRAFT: awaiting human sign-off")`
   from `src/render.py`.

9. **Write the outputs** to `outputs/<year>W<week as two digits>/`
   (for example `outputs/2026W40/`), creating the folder if needed:

   | File | Contents |
   |---|---|
   | `rejected_rows.csv` | `rejected_rows`, without the index |
   | `dq_report.json` | the DQReport as a dictionary |
   | `signals.json` | the signal dictionaries |
   | `bulletin_facts.json` | the facts dictionary |
   | `narrative.json` | the four narrative paragraphs |
   | `guard_result.json` | `passed`, `problems`, `mode_used`, `attempts`, `llm_problems` |
   | `bulletin_draft.md` | the rendered bulletin |

   JSON files are indented by 2 spaces.

10. **Return** (for the app and the tests) a dictionary with: `out_dir`, `facts`,
    `signals`, `narrative`, `guard` (the same content as `guard_result.json`) and
    `rejected_rows` (the number of rejected rows).

11. **Stop.** The bulletin stays a DRAFT. Only a person can make it final, in the
    sign-off app (`streamlit run src/app_signoff.py`), which calls
    `record_signoff` from `src/signoff.py` and writes `bulletin_final.md` and
    `signoff.json` on approval.

## Command line

```bash
python run_pipeline.py --year 2026 --week 40          # stub drafter
python run_pipeline.py --year 2026 --week 40 --llm    # Gemma 3 via Ollama
```

`--year` and `--week` are required whole numbers. After the run, print:
- the epi week and year and the number of signals,
- one line per signal: its ID, level, cases and threshold,
- the drafter used and whether the guard PASSED or FAILED, then each problem,
- the output folder, with a reminder that the bulletin is a draft until signed off.

## Function the app and tests call

`run(epi_year, epi_week, mode="stub", data_dir=<project>/data,
config_file=<project>/config/thresholds.json, out_root=<project>/outputs,
call=None, reviewer_comment=None)` runs steps 1 to 10. `call` lets tests replace
the LLM with a fake; `reviewer_comment` passes a rejected draft's comment to the
drafter.
