# IDSR Bulletin Agent

![tests](https://github.com/kwtrg96/IDSR/actions/workflows/tests.yml/badge.svg)

A Python pipeline that turns weekly district surveillance data into a draft **Integrated Disease Surveillance and Response (IDSR) weekly epidemiological bulletin**, then waits for a person to approve it.

You give it two weekly CSV files (case counts and report arrival dates) and choose an epi week. It returns a district IDSR bulletin that a human has signed off.

Final project for **EPID 695/895: Agentic AI in Healthcare and Public Health**, CUNY Graduate School of Public Health and Health Policy (instructor: Nash Rochman). Author: Keanu Renne-Glover, MPH.

> **All case counts, deaths and reporting dates in this repository are synthetic.** Facility names and IDs come from the public Uganda Master Facility List and populations come from the 2024 census, but no real surveillance data is included. Do not commit real patient or surveillance data.

---

## What it does

Each week the pipeline:

1. **Validates** the input tables against their data contracts (Pandera). Bad rows are set aside in `rejected_rows` with the reason. A wrong column or wrong type stops the run.
2. **Checks data quality**: completeness and timeliness per district (Uganda IDSR 2021, Annex 8G formulas, 80% district target), plus duplicates, deaths greater than cases, and outliers.
3. **Detects signals**: compares each district-week count with the alert and epidemic thresholds in `config/thresholds.json` (Uganda IDSR 2021, Section 11).
4. **Builds bulletin facts**: one JSON object holding every number the bulletin may use, laid out like the sample bulletin in Annex 8J.
5. **Drafts the narrative** with a free, local LLM (Gemma 3 through Ollama).
6. **Guards the draft**: rejects any narrative that contains a number not in the facts, or that calls an unconfirmed alert an outbreak.
7. **Asks a person to sign off** in a Streamlit app. Nothing is final until an epidemiologist approves it.

Every step except the drafter is deterministic and tested. If Ollama is not running, a stub drafter returns template text so the pipeline still runs end to end.

## How it works

The diagram below follows [`INSTRUCTIONS.md`](INSTRUCTIONS.md). Components are left **untyped** because that file does not identify them as atomic protocols or disposable components. Approval takes place **after** the draft pipeline stops, through the separate Streamlit sign-off app.

```mermaid
flowchart TB
    user_in(["Bulletin operator"]):::person
    weekly_counts[("weekly_counts.csv")]:::data
    reporting_status[("reporting_status.csv")]:::data
    org_units[("org_units.csv")]:::data
    district_population[("district_population.csv")]:::data
    thresholds[("thresholds.json")]:::data
    validate_tables["<b>Validate tables</b><br/>Uses table contracts to clean weekly counts and reporting status; rejects invalid rows."]:::untyped
    validation_check{"Glue rule<br/>table shape valid, or ValueError"}:::decision
    validation_stops{{"Run stops"}}:::stop
    dq_checks["<b>Dq checks</b><br/>Measures reporting quality and removes duplicate counts."]:::untyped
    signals["<b>Signals</b><br/>Applies disease thresholds to identify district surveillance signals."]:::untyped
    build_facts["<b>Build facts</b><br/>Combines quality results, signals, population and rejected rows into bulletin facts."]:::untyped
    draft_checked["<b>Draft checked</b><br/>Drafts via stub or Gemma 3 through Ollama; guards, retries once and falls back to stub."]:::untyped
    render_bulletin["<b>Render bulletin</b><br/>Formats validated facts and narrative as a draft bulletin."]:::untyped
    draft_outputs[/"Draft output files:<br/>rejected_rows.csv, dq_report.json, signals.json,<br/>bulletin_facts.json, narrative.json,<br/>guard_result.json, bulletin_draft.md"/]:::data
    draft_stops{{"Run stops"}}:::stop
    reviewer(["Human reviewer"]):::person
    reviewer_choice{"Reviewer decides<br/>approve or reject"}:::decision
    signoff_approve["<b>Record signoff: approval</b><br/>Records the human approval and makes the bulletin final."]:::untyped
    signoff_reject["<b>Record signoff: rejection</b><br/>Records rejection and reviewer comment; draft remains unapproved."]:::untyped
    final_outputs[/"bulletin_final.md, signoff.json"/]:::data
    rejected_record[/"signoff.json"/]:::data

    user_in -- "epi year and week (int), drafter mode (str)" --> validate_tables
    weekly_counts -- "weekly counts (DataFrame)" --> validate_tables
    reporting_status -- "reporting status (DataFrame)" --> validate_tables
    validate_tables -- "clean tables and rejected rows (tuple)" --> validation_check
    validation_check -- "ValueError · invalid table shape" --> validation_stops
    validation_check -- "valid · cleaned tables (DataFrames)" --> dq_checks
    org_units -- "organization units (DataFrame)" --> dq_checks
    thresholds -- "threshold configuration (dict)" --> dq_checks
    dq_checks -- "DQReport and deduplicated counts (tuple)" --> signals
    signals -- "signals (list[dict])" --> build_facts
    district_population -- "district population (DataFrame)" --> build_facts
    build_facts -- "bulletin facts (dict)" --> draft_checked
    draft_checked -- "checked narrative and guard result (dict)" --> render_bulletin
    render_bulletin -- "draft bulletin (str)" --> draft_stops
    render_bulletin -. "then, write seven output files" .-> draft_outputs
    draft_outputs -. "later, review draft in the sign-off app" .-> reviewer
    reviewer -- "approval or rejection (choice)" --> reviewer_choice
    reviewer_choice -- "approve · signed decision" --> signoff_approve
    reviewer_choice -- "reject · reviewer comment (str)" --> signoff_reject
    signoff_approve -- "approved bulletin and sign-off record (files)" --> final_outputs
    signoff_reject -- "rejection record (file)" --> rejected_record

    classDef atomic fill:#1F3A5F,stroke:#1F3A5F,color:#FFFFFF
    classDef disposable fill:#DCE9F5,stroke:#5B9BD5,color:#1F3A5F
    classDef untyped fill:#FFFFFF,stroke:#6B7280,color:#1F2937
    classDef data fill:#F3F4F6,stroke:#6B7280,color:#1F2937
    classDef person fill:#FFFFFF,stroke:#1F3A5F,color:#1F3A5F
    classDef decision fill:#FFFFFF,stroke:#1F3A5F,color:#1F3A5F
    classDef stop fill:#FDECEC,stroke:#B42318,color:#7A271A
```

The original PDF in `docs/wire_diagram.pdf` is a **legacy diagram** and has not been regenerated to reflect this proposed Mermaid revision. Individual component interfaces and data contracts are documented in [`CONTRACTS.md`](CONTRACTS.md).

## Inputs

| File | Who provides it | What it holds |
|---|---|---|
| `data/weekly_counts.csv` | User (each run) | One row per facility per disease per epi week: `org_unit_id, district, epi_year, epi_week, disease, cases, deaths`. Include at least 4 weeks before the report week, because the trypanosomiasis baseline and the measles outbreak check need them. |
| `data/reporting_status.csv` | User (each run) | One row per facility per epi week: `org_unit_id, district, epi_year, epi_week, due_date, received_date`. A missing row or blank `received_date` means the report was not received. |
| Epi year and week | User (each run) | For example `2026`, week `40`. |
| `config/thresholds.json` | Project (fixed) | Alert and epidemic rules and the 80% reporting targets, with page citations. |
| `data/org_units.csv` | Project (fixed) | Facility → subcounty → district → sub-region → region, from the Uganda Master Facility List and administrative areas. |
| `data/district_population.csv` | Project (fixed) | District populations from the 2024 census, used only for cases per 100,000. |

In this project the two weekly files are generated by `tools/make_synthetic.py`, which also writes `data/ground_truth.json` listing the problems it planted. The tests use the ground truth. The pipeline does not read it. In real use, a district biostatistician would export the same two tables from DHIS2 (HMIS 033b weekly data and report receipt dates).

## Outputs

Written to `outputs/<year>W<week>/`, for example `outputs/2026W40/`:

| File | Contents |
|---|---|
| `rejected_rows.csv` | Rows removed by validation, with table, row, column, check and failing value |
| `dq_report.json` | Completeness and timeliness per district and overall, and DQ flags |
| `signals.json` | One record per threshold crossing, with rule, threshold, level and source page |
| `bulletin_facts.json` | Every number the bulletin may use |
| `bulletin_draft.md` | Draft bulletin (table plus narrative) |
| `narrative.json` | The four narrative paragraphs (overview, signals, data_quality, actions) |
| `guard_result.json` | Whether the draft passed the guard, and why not |
| `bulletin_final.md` and `signoff.json` | Written only after a person approves |

## Diseases and thresholds

Source: Uganda Ministry of Health, *National Technical Guidelines for Integrated Disease Surveillance and Response*, 3rd ed. (2021). Page numbers are the printed page numbers.

| Disease | Alert | Epidemic / action | Pipeline rule | Pages |
|---|---|---|---|---|
| Cholera | A single suspected case | A suspected case is confirmed | Alert at ≥ 1 case; epidemic level never emitted (needs a laboratory result) | 411–412 |
| Ebola or Marburg virus disease | A single suspected case | A single case is confirmed | Alert at ≥ 1 case; epidemic level never emitted | 438–439 |
| Measles | An outbreak is suspected (elimination target: report every suspected case) | > 5 cases in a district in a month; 3 of 5 cases laboratory confirmed | Alert at ≥ 1 case; a note is added when the 4-week district total is > 5 | 480–483 |
| Trypanosomiasis | Cases increasing over time (no number given) | Two times the number usually seen in a similar period | Alert when cases are above baseline; epidemic at ≥ 2 × baseline (baseline = mean of the previous 4 weeks) | 538–539 |

Reporting targets: completeness and timeliness of 80% weekly at district level (Annex 8B, p. 329), where timeliness = 100 × T / N and completeness = 100 × (N − W) / N (Annex 8G, p. 355).

**Project choices**, which are not guideline values: the 4-week trypanosomiasis baseline, the trypanosomiasis alert rule, treating "a month" as 4 epi weeks for measles, and treating a count equal to a threshold as meeting it (≥).

## Repository layout

```text
IDSR/
├── README.md               this file
├── CONTRACTS.md            data contract for every edge, each with a worked example
├── INSTRUCTIONS.md         plain-language steps; run_pipeline.py is generated from it
├── run_pipeline.py         glue: runs the components in order
├── requirements.txt
├── Dockerfile
├── pytest.ini
├── src/
│   ├── schemas.py          Pandera models and dataclasses (the contracts in code)
│   ├── validate.py         validate_tables() → clean tables + rejected_rows
│   ├── dq_checks.py        completeness, timeliness, duplicates, outliers
│   ├── signals.py          threshold rules → Signal records
│   ├── facts.py            BulletinFacts
│   ├── llm.py              call_llm(): Gemma 3 through Ollama
│   ├── drafter.py          narrative from facts (LLM or stub)
│   ├── guard.py            number and wording checks on the draft; retry and stub fallback
│   ├── render.py           lays out the bulletin (Annex 8J layout)
│   ├── signoff.py          record_signoff(): the human decision
│   └── app_signoff.py      Streamlit human sign-off
├── config/thresholds.json
├── prompts/
│   └── drafter_system.md    instructions for the LLM drafter
├── data/
│   ├── weekly_counts.csv        synthetic
│   ├── reporting_status.csv     synthetic
│   ├── ground_truth.json        planted problems, for tests only
│   ├── org_units.csv            Master Facility List extract
│   └── district_population.csv  2024 census
├── tools/make_synthetic.py
├── tests/                  one test file per component, plus an end-to-end smoke test
├── docs/
│   ├── COMPONENTS.md       what each component does, its input and output
│   ├── wire_diagram.pdf
│   ├── wire_diagram.dot    source of the PDF (Graphviz)
│   └── RISK_ASSESSMENT.md  risks and the control and test for each
└── .github/workflows/tests.yml   runs pytest on every push
```

## Setup

You need **Python 3.14** (from [python.org](https://www.python.org/downloads/)), Git and [Ollama](https://ollama.com). Docker Desktop is optional.

Pinned packages (`requirements.txt`):

| Package | Version | Used for |
|---|---|---|
| pandas | 3.1.1 | tables |
| pandera | 0.36.0 | data contracts |
| pytest | 8.4.2 | tests |
| ollama | 0.6.3 | calling the local Gemma 3 model |
| streamlit | 1.67.0 | human sign-off app |

pandas 3 needs Python 3.11 or newer, so the virtual environment must be built with Python 3.14, not an older Python from Anaconda or the system.

```bash
git clone https://github.com/kwtrg96/IDSR.git
cd IDSR

python3.14 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python --version                   # must say Python 3.14.x
pip install -r requirements.txt

ollama pull gemma3:4b              # free local model, about 3 GB
```

If you use Anaconda, run `conda deactivate` before creating or activating `.venv`, so the `(base)` environment's Python is not used. If `python3.14` is not found on a Mac, give the full path: `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 -m venv .venv`.

Keep the project in a folder that iCloud or another sync service does not manage (for example `~/Projects/IDSR`, not `~/Documents` or `~/Desktop` with iCloud sync on). Sync services can remove local copies of files, which breaks git and the virtual environment.

The model can be changed with an environment variable, for example `export IDSR_MODEL=gemma3:1b` on a smaller machine. No API key or paid service is used.

## Run it

```bash
# 1. Make the synthetic data (only needed once)
python tools/make_synthetic.py

# 2. Run the pipeline for one week (stub drafter, no LLM needed)
python run_pipeline.py --year 2026 --week 40

# 3. Review and sign off
streamlit run src/app_signoff.py
```

The Streamlit app shows the DQ report, the signals, the draft bulletin and the guard result. Approve to write `bulletin_final.md`, or reject with a comment to send it back for a new draft.

To draft the narrative with Gemma 3 instead of the stub (Ollama must be running, see Setup):

```bash
python run_pipeline.py --year 2026 --week 40 --llm
```

If the model's draft fails the guard twice, the pipeline falls back to the stub text and records why in `guard_result.json`.

## Run with Docker

```bash
docker build -t idsr-bulletin .
docker run --rm -p 8501:8501 \
  -e OLLAMA_HOST=http://host.docker.internal:11434 \
  idsr-bulletin
```

Then open http://localhost:8501. The image is built from `python:3.14-slim`, installs the same `requirements.txt` and runs as a non-root user. Ollama is optional and runs on your computer, outside the container; without it the app uses the stub drafter. On Linux, add `--add-host=host.docker.internal:host-gateway` so the container can reach Ollama on the host.

GitHub Actions builds this image on every push, runs all the tests inside it and checks that the app starts (the `docker` job in `.github/workflows/tests.yml`). Docker Desktop needs a recent macOS, so on older Macs rely on the CI build.

## Tests

```bash
pytest
```

The tests use the hand-written examples in `CONTRACTS.md` and the planted problems in `data/ground_truth.json`. They check that:

- validation rejects a negative count and a null count (a blank is not a zero) and stops on a wrong column;
- completeness and timeliness match the Annex 8G formulas;
- the duplicate row, the deaths-greater-than-cases row and the 10× outlier are flagged;
- a count exactly at a threshold fires the signal, and a count one below does not;
- the guard rejects a draft with a number that is not in the facts.

GitHub Actions runs the same tests on every push, on Python 3.14 with the same pinned packages. The LLM is never called in CI: the tests use the stub.

One test is not run by default: `test_live_gemma_drafts_a_passing_bulletin` (marked `live`) needs Ollama with Gemma 3 and is deselected by `pytest.ini`, so CI never calls a model. Run it where Ollama is available with `python -m pytest -m live -s`. No tests are marked as expected failures (xfail).

## Example (epi week 40, 2026, synthetic)

- **Kasese:** Nyakimasa HC III reports 3 suspected cholera cases → cholera **alert, pending laboratory confirmation**. Buhuhira HC III did not report, so completeness is 67%, below the 80% target, and the signal carries a data-quality caveat.
- **Koboko:** trypanosomiasis rises from a baseline of 4.0 to 8 cases, exactly 2 × baseline → **epidemic (action) threshold**. Kuluba HC III reported 3 days late, so timeliness is 67% while completeness is 100%.

The full worked example runs through every section of `CONTRACTS.md`.

## Limitations

- The pipeline uses weekly aggregate suspected-case counts only. It has no laboratory results, case-based forms, line lists or age and sex breakdowns, so it never declares a confirmed outbreak.
- The thresholds are Uganda's national adaptation. Other countries' values may differ.
- The trypanosomiasis baseline uses recent weeks, not the same weeks in earlier years, because the synthetic data covers one season.
- The LLM can be wrong. The guard and the human sign-off exist because of this. The bulletin is a draft until a person approves it.
- The live Gemma 3 drafter has not yet been run on the author's computer: Ollama requires macOS 14 or newer. All tests and CI use the stub drafter and a fake model; the live test runs with `python -m pytest -m live` where Ollama is available.

## Data sources

- Uganda Ministry of Health. *National Technical Guidelines for Integrated Disease Surveillance and Response*, 3rd ed. 2021. https://www.afro.who.int/sites/default/files/2021-09/2_Uganda%203rd%20IDSR%20Tech%20Guideline_PrintVersion_10Sep2021.pdf
- Uganda Bureau of Statistics. *National Population and Housing Census 2024, Final Report, Volume 1 (Main)*. Tables 2.4 C–D. https://statistics.ubos.org/nphc/reports/National-Population-and-Housing-Census-2024-Final-Report-Volume-1-Main.pdf
- Uganda Ministry of Health. Master Facility List (facility names, DHIS2 IDs, locations).
- Uganda administrative areas (region, sub-region, district, subcounty names).
- WHO Regional Office for Africa. *Integrated Disease Surveillance and Response Technical Guidelines*, 3rd ed. 2019.

## Acknowledgements

Built for EPID 695/895 at CUNY SPH. Code and tests were written with help from Claude. The bulletin narrative is drafted by Gemma 3 running locally through Ollama.
