# COMPONENTS.md: what each part of the IDSR Bulletin Agent does

Each component is one node in the wire diagram (`docs/wire_diagram.pdf`). Each
edge between components has a data contract in `CONTRACTS.md`. Code was written
with Claude from the contracts and reviewed and tested by the author; the only
LLM inside the running pipeline is the optional Gemma 3 drafter.

| # | Component | File | Kind | Input | Output | Contract | Tests |
|---|---|---|---|---|---|---|---|
| 0 | Synthetic data generator | `tools/make_synthetic.py` | Tool (not in the pipeline) | none | `data/*.csv`, `data/ground_truth.json` | 1, 2, 3, 6 | `test_synthetic.py` |
| 1 | Validate | `src/validate.py` | Deterministic | weekly_counts, reporting_status, org_units | clean tables, rejected_rows | 1, 2, 4 | `test_validate.py` |
| 2 | Data quality | `src/dq_checks.py` | Deterministic | clean tables, org_units, thresholds | DQReport, de-duplicated counts | 5 | `test_dq_checks.py` |
| 3 | Signals | `src/signals.py` | Deterministic | counts, DQReport, thresholds | list of Signal | 7, 8 | `test_signals.py` |
| 4 | Facts | `src/facts.py` | Deterministic | counts, DQReport, Signals, rejected_rows, population | BulletinFacts | 9 | `test_facts.py` |
| 5 | Drafter | `src/drafter.py` | Stub (template) or LLM | facts, signals | narrative (4 paragraphs) | 10 | `test_drafter.py` |
| 6 | LLM client | `src/llm.py` | LLM (Gemma 3 via Ollama, free, local) | chat messages | JSON text | 10 | `test_llm.py` (live test optional) |
| 7 | Guard | `src/guard.py` | Deterministic check | narrative, facts, signals | GuardResult; retry and stub fallback | 10 | `test_guard.py` |
| 8 | Render | `src/render.py` | Deterministic | facts, signals, narrative | `bulletin_draft.md` | 9 (layout: Annex 8J) | `test_render.py`, `test_pipeline.py` |
| 9 | Human sign-off | `src/signoff.py`, `src/app_signoff.py` | Human decision node | draft bulletin, guard result | `signoff.json`, `bulletin_final.md` | 11 | `test_signoff.py` |
| — | Glue | `run_pipeline.py` | Glue (generated from `INSTRUCTIONS.md`) | year, week, mode | `outputs/<year>W<week>/` | all | `test_pipeline.py`, `test_smoke.py` |
| — | Contracts in code | `src/schemas.py` | Pandera models and dataclasses | — | — | 0–11 | `test_schemas.py` |

## 1. Validate (`validate_tables`)
Checks the two weekly tables against their Pandera models. A table with the wrong
shape stops the run. A bad row (negative count, blank count, unknown disease,
unknown facility, facility in the wrong district) is moved to `rejected_rows`
with the reason and never repaired. Validation repeats up to 5 times because one
bad value can hide another.

## 2. Data quality (`dq_checks`)
Computes completeness = 100 × (N − W) / N and timeliness = 100 × T / N per district
(Uganda IDSR 2021, Annex 8G; 80% target, Annex 8B). Flags duplicates,
deaths > cases and outliers (> 5 × the facility's 4-week median) in the report
week and its 4-week window, and returns the counts with duplicates removed.

## 3. Signals (`signals`)
Applies `config/thresholds.json` to district-week totals: single-case alerts for
cholera, Ebola/Marburg and measles (epidemic level never emitted without a lab
result) and a 2 × baseline epidemic rule for trypanosomiasis. Each Signal cites
the guideline page and carries a DQ caveat when district completeness is low.

## 4. Facts (`build_facts`)
The last step that calculates anything. Collects every number the bulletin may
use, in the Annex 8J layout: cases, deaths, CFR, districts in alert or epidemic,
completeness, timeliness, DQ caveats, rejected rows in the window and cases per
100,000 (2024 census).

## 5–6. Drafter and LLM client (`draft`, `call_llm`)
Turns facts and signals into four paragraphs: overview, signals, data_quality and
actions. The stub fills a template and needs no model. The LLM mode sends the
prompt in `prompts/drafter_system.md` to Gemma 3 through Ollama (free, local,
temperature 0, JSON output). The model writes words only; it never computes.

## 7. Guard (`guard`, `draft_checked`)
Rejects a draft that has the wrong keys, any number not in the facts or signals,
"outbreak", "epidemic" or "confirmed" for an alert-only disease, a missing DQ
caveat, or another disease or district. An LLM draft that fails gets one retry
with the problems as feedback, then the stub is used and the reason is recorded.

## 8. Render (`render_bulletin`)
Lays out the bulletin as Markdown with a synthetic-data banner, the disease table,
the reporting table, the narrative, the signal details and the rates.

## 9. Human sign-off (`record_signoff`, Streamlit app)
The reviewer runs the pipeline, reads the draft, signals, data-quality report and
guard result, then approves or rejects. Approval writes `bulletin_final.md`;
rejection needs a comment, which is sent back to the drafter. Approving a draft
that failed the guard needs a written reason. Every decision is saved.

## Glue (`run_pipeline.py`)
Reads the inputs, calls components 1–8 in order and writes the outputs, as
described in `INSTRUCTIONS.md`. It holds no logic of its own.
