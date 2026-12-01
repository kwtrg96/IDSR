# CONTRACTS.md: IDSR Bulletin Agent

One contract per edge of the wire diagram. Each contract fixes the grain, columns or fields, types, allowed values, null rules, keys and meaning of the data that crosses that edge, and ends with a worked example. Code in `src/schemas.py` enforces these contracts. Tests in `tests/` use the examples.

If code and this file disagree, this file is right and the code is the bug. Changing a contract means updating this file, `schemas.py` and the tests together.

---

## 0. Standards and example story

### 0.1 Standards this contract follows

Source: Uganda Ministry of Health, *National Technical Guidelines for Integrated Disease Surveillance and Response*, 3rd ed. (2021). Printed page numbers.

| Rule | Guideline wording (summarised) | Page |
|---|---|---|
| Reporting form | HMIS 033b, Health Unit Weekly Epidemiological Surveillance Form: new cases and deaths per disease per week | 125, 127 |
| Who reports | All health units (government, PNFP, private) report weekly to the HSD and DHO | 125 |
| Frequency / due day | Weekly, every Monday | 125 |
| Epi week | Monday 00:00 to Sunday 23:59; label the report with its Monday and Sunday dates | 125, 146 |
| Zero reporting | Record 0 when no cases; a blank means missing, not zero | 110, 126, 146 |
| Late reports | Enter under the epi week they belong to and update totals | 146 |
| Completeness | 100 × (N − W) / N; district target 80% weekly | 329, 355 |
| Timeliness | 100 × T / N; district target 80% weekly | 329, 355 |
| Thresholds | Alert and epidemic thresholds per disease are in Section 11 | 105 |
| Bulletin layout | Disease, cases, deaths, fatality %, districts in alert / epidemic, timeliness %, completeness % | 360 |

Out of scope (on HMIS 033b, not in this pipeline): tested and test-positive counts, case-based forms, line lists, age and sex breakdowns.

Shared vocabulary used in every section:

- `DISEASES = ["cholera", "ebola_marburg", "measles", "trypanosomiasis"]`
- `DISTRICTS = ["Kasese", "Koboko"]`
- Epi weeks are numbered 1–53. An epi week runs Monday to Sunday.
- Counts are **suspected cases** under the Section 11 standard case definitions.

### 0.2 Example story used in every section

Epi week 40 of 2026 (Monday 28 September 00:00 to Sunday 4 October 23:59). HMIS 033b reports are due Monday 5 October (Uganda IDSR 3rd ed., 2021, pp. 125, 146). Diseases: cholera, ebola_marburg, measles and trypanosomiasis. Counts are suspected cases under the Section 11 standard case definitions.

Kasese District (Western region, Tooro sub-region; 2024 census population 853,831) has three government HC IIIs: Nyakimasa HC III (NIY73zF93pM, Bwera Subcounty, near the DRC border), Bugoye HC III (aKmOqqxiDuQ, Bugoye Subcounty) and Buhuhira HC III (NnsD6CDsZKx, Buhuhira Subcounty). Nyakimasa HC III reports 3 suspected cholera cases and no deaths, which is a single-case alert (p. 412). Bugoye HC III submits a zero report for every disease (p. 110). Buhuhira HC III sends no report, so Kasese completeness is 67%, below the 80% district target (p. 329).

Koboko District (Northern region, West Nile sub-region; 2024 census population 271,781) has three government HC IIIs: Gborokolongo HC III (gSxv8y8vQ4H, Abuku Subcounty), Dranya HC III (URmGWanfgpn, Dranya Subcounty) and Kuluba HC III (CyZwgWizfmy, Keri Town Council). The district reported 4 trypanosomiasis cases in each of weeks 36 to 39 (baseline 4.0) and reports 8 cases and no deaths in week 40. That is exactly two times the usual number, the action threshold (p. 539). Kuluba HC III's report arrives on Thursday 8 October, 3 days late, so Koboko timeliness is 67% while completeness is 100%. Ebola/Marburg and measles are 0 everywhere.

Facility names, IDs and locations: Uganda Master Facility List. Administrative names: Uganda administrative areas (villages) file. Populations: UBOS NPHC 2024 Final Report Vol. 1, Tables 2.4 C–D. All case counts, deaths and reporting dates are synthetic.

---

## 1. weekly_counts (input table: HMIS 033b counts)

**Edge:** `data/weekly_counts.csv` → `validate`

**Grain:** one row per facility per disease per epi week, the same as one disease line on one HMIS 033b report.

| Column | Type | Allowed values | Nullable |
|---|---|---|---|
| `org_unit_id` | str | an `org_unit_id` in `org_units` (section 3a) | no |
| `district` | str | `DISTRICTS`; must equal the facility's district in `org_units` | no |
| `epi_year` | int | ≥ 2000 | no |
| `epi_week` | int | 1–53 | no |
| `disease` | str | `DISEASES` | no |
| `cases` | int | ≥ 0 | no |
| `deaths` | int | ≥ 0 | no |

**Key:** (`org_unit_id`, `epi_year`, `epi_week`, `disease`). The schema does not enforce uniqueness: exact duplicates are flagged by `dq_checks` (section 5) and removed before signals.

**Rules:**

- **Zero reporting:** a facility that reports sends a row for every disease, using 0 when there were no cases. A null `cases` or `deaths` is **rejected**, never filled with 0, because the guideline treats a blank as missing (pp. 110, 146).
- **Missing reports:** a facility that did not report has **no rows** for that week. Missing reports are measured from `reporting_status`, not from this table.
- **Late reports:** rows stay under the epi week they describe, not the week they arrived (p. 146).
- **Meaning:** `cases` = suspected cases under Section 11. For example, a suspected cholera case is a patient aged 5 or older with severe dehydration or death from acute watery diarrhoea (p. 411). `deaths` = deaths among those cases during the week.
- **History:** the file must include at least the 4 weeks before the report week, for the trypanosomiasis baseline (section 7) and the measles 4-week window. The synthetic file covers weeks 31–40 of 2026.
- `deaths > cases` is allowed by the schema but flagged by `dq_checks` (section 5).

**Example (week 40; Buhuhira HC III has no rows):**

```text
org_unit_id,district,epi_year,epi_week,disease,cases,deaths
NIY73zF93pM,Kasese,2026,40,cholera,3,0
NIY73zF93pM,Kasese,2026,40,ebola_marburg,0,0
NIY73zF93pM,Kasese,2026,40,measles,0,0
NIY73zF93pM,Kasese,2026,40,trypanosomiasis,0,0
aKmOqqxiDuQ,Kasese,2026,40,cholera,0,0
aKmOqqxiDuQ,Kasese,2026,40,ebola_marburg,0,0
aKmOqqxiDuQ,Kasese,2026,40,measles,0,0
aKmOqqxiDuQ,Kasese,2026,40,trypanosomiasis,0,0
gSxv8y8vQ4H,Koboko,2026,40,cholera,0,0
gSxv8y8vQ4H,Koboko,2026,40,ebola_marburg,0,0
gSxv8y8vQ4H,Koboko,2026,40,measles,0,0
gSxv8y8vQ4H,Koboko,2026,40,trypanosomiasis,3,0
URmGWanfgpn,Koboko,2026,40,cholera,0,0
URmGWanfgpn,Koboko,2026,40,ebola_marburg,0,0
URmGWanfgpn,Koboko,2026,40,measles,0,0
URmGWanfgpn,Koboko,2026,40,trypanosomiasis,3,0
CyZwgWizfmy,Koboko,2026,40,cholera,0,0
CyZwgWizfmy,Koboko,2026,40,ebola_marburg,0,0
CyZwgWizfmy,Koboko,2026,40,measles,0,0
CyZwgWizfmy,Koboko,2026,40,trypanosomiasis,2,0
```

---

## 2. reporting_status (input table: when each report arrived)

**Edge:** `data/reporting_status.csv` → `validate`

**Grain:** one row per facility per epi week that a report was expected.

| Column | Type | Allowed values | Nullable |
|---|---|---|---|
| `org_unit_id` | str | an `org_unit_id` in `org_units` | no |
| `district` | str | `DISTRICTS` | no |
| `epi_year` | int | ≥ 2000 | no |
| `epi_week` | int | 1–53 | no |
| `due_date` | date | the Monday after the epi week ends | no |
| `received_date` | date | any date | **yes** |

**Key:** (`org_unit_id`, `epi_year`, `epi_week`), unique.

**Rules:**

- `due_date` = the Monday after the epi week ends (Annex 2H, p. 125).
- **On time (T):** `received_date` ≤ `due_date`.
- **Late (L):** `received_date` > `due_date`. A late report still counts as received.
- **Not received (W):** `received_date` is null, **or** the facility has no row for that week.
- **Expected (N):** every facility in `org_units` for that district. The denominator comes from `org_units`, not from this table, so a facility with no row still counts.

**Example (week 40; Buhuhira HC III has no row):**

```text
org_unit_id,district,epi_year,epi_week,due_date,received_date
NIY73zF93pM,Kasese,2026,40,2026-10-05,2026-10-04
aKmOqqxiDuQ,Kasese,2026,40,2026-10-05,2026-10-05
gSxv8y8vQ4H,Koboko,2026,40,2026-10-05,2026-10-04
URmGWanfgpn,Koboko,2026,40,2026-10-05,2026-10-05
CyZwgWizfmy,Koboko,2026,40,2026-10-05,2026-10-08
```

---

## 3. Reference tables (fixed, committed, real public data)

### 3a. org_units (Master Facility List + administrative areas)

**Edge:** `data/org_units.csv` → `dq_checks` (expected facilities) and `facts` (names and places)

**Grain:** one row per health facility. **Key:** `org_unit_id`, unique.

| Column | Type | Notes |
|---|---|---|
| `org_unit_id` | str | DHIS2 ID from the MFL `dhis2_id` |
| `facility_name` | str | MFL `facility_name` |
| `level` | str | MFL `level` |
| `ownership` | str | MFL `ownership` |
| `subcounty` | str | MFL `subcounty`, " Subcounty" removed |
| `district` | str | MFL `district`, " District" removed |
| `subregion` | str | MFL `region` (which holds the sub-region) |
| `region` | str | `region_name` from the administrative areas file |
| `latitude`, `longitude` | float | MFL |

```text
org_unit_id,facility_name,level,ownership,subcounty,district,subregion,region,latitude,longitude
NIY73zF93pM,Nyakimasa Health Centre III,HC III,GOV,Bwera,Kasese,Tooro,Western,0.053984,29.761121
aKmOqqxiDuQ,Bugoye Health Centre III,HC III,GOV,Bugoye,Kasese,Tooro,Western,0.301658,30.098497
NnsD6CDsZKx,Buhuhira Health Centre III,HC III,GOV,Buhuhira,Kasese,Tooro,Western,0.384475,30.125279
gSxv8y8vQ4H,Gborokolongo Health Centre III,HC III,GOV,Abuku,Koboko,West Nile,Northern,3.42925,31.063889
URmGWanfgpn,Dranya Health Centre III,HC III,GOV,Dranya,Koboko,West Nile,Northern,3.367821,30.959675
CyZwgWizfmy,Kuluba Health Centre III,HC III,GOV,Keri Town Council,Koboko,West Nile,Northern,3.505875,30.942302
```

**Harmonisation rules:**

- Strip " District" and " Subcounty" from MFL names. A city maps to its parent district.
- The MFL column called `region` holds the **sub-region**. Take `region` from `region_name` in the administrative areas file.
- Every district and subcounty name above appears in the administrative areas file.

### 3b. district_population (2024 census)

**Edge:** `data/district_population.csv` → `facts`

**Grain:** one row per district. **Key:** `district`, unique.

```text
district,census_year,population,male,female,source
Kasese,2024,853831,408524,445307,"UBOS NPHC 2024 Final Vol. 1, Table 2.4 D, p. 27"
Koboko,2024,271781,130234,141547,"UBOS NPHC 2024 Final Vol. 1, Table 2.4 C, p. 26"
```

**Rules:**

- `population` > 0 and `population` = `male` + `female`.
- Used **only** for the bulletin's cases per 100,000. No threshold uses it.
- If a district is missing, its rate is null and the bulletin says "population not available".

### 3c. Source mismatches and decisions

1. **Kasese sub-region.** The MFL and the administrative areas file put Kasese in Tooro. The 2024 census places it in a new Rwenzori sub-region. Decision: keep Tooro, because it joins the MFL to the administrative areas, and join census rows on **district** only.
2. **MFL short names.** Buhuhira and Nyakimasa are "HC II" in `short_name` but HC III in `level`. Decision: use `facility_name` and `level`, never `short_name`.
3. **Kuluba HC III's subcounty.** The MFL places it in Keri Town Council, although the administrative areas list also has a Kuluba subcounty. Decision: trust the MFL subcounty for facilities.

---

## 4. Validation policy and rejected_rows

**Edge:** `validate` → `dq_checks` and `signals` (clean tables); `validate` → `facts` (`rejected_rows`)

**Function:** `validate_tables(counts, status, org_units=None) -> (clean_counts, clean_status, rejected_rows)`

**Policy:**

1. Validate each table against its Pandera model (`strict=True`, `coerce=True`) with `lazy=True`, so every failure is collected in one pass.
2. **Table-level failure → stop the run.** A missing column, an extra column or a column that cannot be coerced as a whole (Pandera `schema_context == "DataFrameSchema"`) raises `ValueError` with the Pandera message. Nothing downstream runs on a table with the wrong shape.
3. **Row-level failure → set the row aside.** Each failing row (a failure case with a row index) moves to `rejected_rows` and is dropped from the clean table.
4. **Repeat until clean,** at most 5 passes, because a coercion failure in one row can hide other failures. If the table is still failing after 5 passes, raise `ValueError`.
5. Rejected rows are never repaired or filled in. They are reported in the bulletin's data-quality note.
6. If `org_units` is given, rows with an unknown `org_unit_id` or a mismatched district are rejected (checks `org_unit_id_in_org_units`, `district_matches_org_units`).

**rejected_rows grain:** one row per failing value.

| Column | Type | Meaning |
|---|---|---|
| `table` | str | `weekly_counts` or `reporting_status` |
| `row_index` | int | position of the row in the input file (0-based, excluding the header) |
| `column` | str | the column that failed |
| `check` | str | Pandera check name, e.g. `greater_than_or_equal_to(0)`, `not_nullable`, `isin(...)` |
| `failure_case` | str | the failing value, as text |

**Example** (planted problem P3, row 72 of `data/weekly_counts.csv`):

Input row: `CyZwgWizfmy,Koboko,2026,33,trypanosomiasis,-2,0`

```text
table,row_index,column,check,failure_case
weekly_counts,72,cases,greater_than_or_equal_to(0),-2
```

The row is dropped, so Kuluba HC III has no trypanosomiasis count for week 33 and Koboko's week-33 total is 3 instead of 4.

A row with a blank `cases` value gives `check = not_nullable`, `failure_case = <NA>`. It is rejected, not read as 0.

---

## 5. DQReport (output of dq_checks)

**Edge:** `dq_checks` → `signals` (DQ caveats) and `facts`

**Function:** `dq_checks(counts, status, org_units, thresholds, epi_year, epi_week) -> (DQReport, deduplicated_counts)`

**Input:** clean `weekly_counts`, clean `reporting_status`, `org_units`, the report week, and the targets in `config/thresholds.json`.

**Fields (dataclass `DQReport`):**

| Field | Type | Meaning |
|---|---|---|
| `epi_year`, `epi_week` | int | the report week |
| `by_district` | list of dict | one entry per district, fields below |
| `overall` | dict | the same measures summed over all districts |
| `flags` | list of dict | row-level problems found in the report week and its 4-week baseline window |
| `completeness_target_pct`, `timeliness_target_pct` | int | 80, from `config/thresholds.json` |

Each `by_district` entry: `district`, `expected` (N), `on_time` (T), `late` (L), `not_received` (W), `completeness_pct`, `timeliness_pct`, `below_target` (list of the measures below 80).

**Formulas (Annex 8G, p. 355):**

- timeliness = 100 × T / N
- completeness = 100 × (N − W) / N
- Both are rounded to whole numbers. Target 80% (Annex 8B, p. 329). Below target means strictly less than 80.

**Flags (each flag: `type`, `org_unit_id`, `disease`, `epi_week`, `detail`):**

| `type` | Rule |
|---|---|
| `duplicate` | two or more identical rows for the same key; one copy is kept downstream |
| `deaths_gt_cases` | `deaths` > `cases` |
| `outlier` | facility count > 5 × the median of that facility's previous 4 weeks for that disease, and that median > 0 (project choice) |

**DQ caveat (used by signals):** a district has a DQ caveat when its completeness is below target, because unreported facilities may hide cases. Late reports are still counted, so low timeliness alone does not add a caveat.

**Example (week 40):**

| District | N | T | L | W | Timeliness | Completeness | Below target |
|---|---|---|---|---|---|---|---|
| Kasese | 3 | 2 | 0 | 1 | 67 | 67 | completeness, timeliness |
| Koboko | 3 | 2 | 1 | 0 | 67 | 100 | timeliness |
| **All** | 6 | 4 | 1 | 1 | 67 | 83 | timeliness |

```json
{
  "epi_year": 2026, "epi_week": 40,
  "by_district": [
    {"district": "Kasese", "expected": 3, "on_time": 2, "late": 0, "not_received": 1,
     "completeness_pct": 67, "timeliness_pct": 67,
     "below_target": ["completeness", "timeliness"]},
    {"district": "Koboko", "expected": 3, "on_time": 2, "late": 1, "not_received": 0,
     "completeness_pct": 100, "timeliness_pct": 67, "below_target": ["timeliness"]}
  ],
  "overall": {"expected": 6, "on_time": 4, "late": 1, "not_received": 1,
              "completeness_pct": 83, "timeliness_pct": 67},
  "flags": [],
  "completeness_target_pct": 80, "timeliness_target_pct": 80
}
```

Week 40's window (weeks 36–40) has no row-level flags. An example flag from the planted problems (section 6):

```json
{"type": "outlier", "org_unit_id": "gSxv8y8vQ4H", "disease": "trypanosomiasis",
 "epi_week": 35, "detail": "20 cases; previous 4-week median 2"}
```

---

## 6. ground_truth.json (planted problems, for tests only)

**Edge:** `tools/make_synthetic.py` → `tests/`. The pipeline never reads this file.

**Synthetic data design:**

- Weeks 31–40 of 2026, the six facilities in `org_units`, all four diseases, a zero-reported row for every disease every week.
- Cholera, Ebola/Marburg and measles are 0 everywhere, except the planted cholera cases.
- Kasese trypanosomiasis is 0 every week. Gambiense sleeping sickness is a West Nile disease, not a Rwenzori one.
- Koboko trypanosomiasis background is **fixed, not random**: Gborokolongo 2, Dranya 1, Kuluba 1, a district total of 4 per week. A random background would fire the "above baseline" alert by chance.
- All reports are received on the due date or earlier, except where planted.

**Planted problems:**

| id | Problem | Where | Caught by |
|---|---|---|---|
| P1 | Missing report | Buhuhira HC III (NnsD6CDsZKx), week 40: no counts rows, no status row | DQ completeness (Kasese 67%) |
| P2 | Late report | Kuluba HC III (CyZwgWizfmy), week 40: received 2026-10-08, 3 days late | DQ timeliness (Koboko 67%) |
| P3 | Negative count | Kuluba HC III, week 33, trypanosomiasis: cases = −2 | validate → rejected_rows |
| P4 | Duplicate row | Gborokolongo HC III (gSxv8y8vQ4H), week 32, trypanosomiasis row appears twice | DQ `duplicate` |
| P5 | Deaths > cases | Dranya HC III (URmGWanfgpn), week 34, trypanosomiasis: 1 case, 3 deaths | DQ `deaths_gt_cases` |
| P6 | 10× outlier | Gborokolongo HC III, week 35, trypanosomiasis: 20 cases where its usual count is 2 (Koboko total 22) | DQ `outlier`; also a signal: epidemic, baseline 3.75 (weeks 31–34 = 4, 4, 3, 4), 22 ≥ 7.5 |
| P7 | Real threshold crossing | Nyakimasa HC III (NIY73zF93pM), Kasese, week 40: 3 suspected cholera cases | signals: cholera alert |
| P8 | Count exactly at threshold | Koboko, week 40, trypanosomiasis: 8 cases, baseline 4.0 (weeks 36–39) | signals: epidemic at exactly 2 × baseline |

**Koboko trypanosomiasis district totals after validation and de-duplication:**

| Week | 31 | 32 | 33 | 34 | 35 | 36 | 37 | 38 | 39 | 40 |
|---|---|---|---|---|---|---|---|---|---|---|
| Total | 4 | 4 | 3 | 4 | 22 | 4 | 4 | 4 | 4 | 8 |

Check that P6 cannot leak into week 40. Week 40's baseline uses weeks 36–39 only (4, 4, 4, 4 → 4.0). Weeks 36–39 are each 4, below their baselines (8.25, 8.25, 8.5 and 8.5), so they fire no alerts.

**File shape:**

```json
{
  "epi_year": 2026,
  "planted": [
    {"id": "P1", "type": "missing_report", "org_unit_id": "NnsD6CDsZKx", "epi_week": 40},
    {"id": "P2", "type": "late_report", "org_unit_id": "CyZwgWizfmy", "epi_week": 40,
     "days_late": 3},
    {"id": "P3", "type": "negative_count", "org_unit_id": "CyZwgWizfmy", "epi_week": 33,
     "disease": "trypanosomiasis", "value": -2},
    {"id": "P4", "type": "duplicate", "org_unit_id": "gSxv8y8vQ4H", "epi_week": 32,
     "disease": "trypanosomiasis"},
    {"id": "P5", "type": "deaths_gt_cases", "org_unit_id": "URmGWanfgpn", "epi_week": 34,
     "disease": "trypanosomiasis", "cases": 1, "deaths": 3},
    {"id": "P6", "type": "outlier", "org_unit_id": "gSxv8y8vQ4H", "epi_week": 35,
     "disease": "trypanosomiasis", "value": 20},
    {"id": "P7", "type": "signal", "signal_id": "cholera-Kasese-2026W40", "level": "alert"},
    {"id": "P8", "type": "signal", "signal_id": "trypanosomiasis-Koboko-2026W40",
     "level": "epidemic", "boundary": true}
  ],
  "expected_signals": {
    "2026W35": ["trypanosomiasis-Koboko-2026W35"],
    "2026W40": ["cholera-Kasese-2026W40", "trypanosomiasis-Koboko-2026W40"]
  }
}
```

---

## 7. Thresholds (config/thresholds.json)

**Edge:** `config/thresholds.json` → `dq_checks` (targets) and `signals` (rules)

| Disease | Alert (guideline) | Action / epidemic (guideline) | Pipeline rule | Page |
|---|---|---|---|---|
| Cholera | "If a single case is suspected" | "If a suspected case is confirmed" | alert when district-week cases ≥ 1; epidemic level never emitted (needs a lab result) | 411–412 |
| Ebola/Marburg | "If a single case is suspected" | "If a single case is confirmed" | alert when cases ≥ 1; epidemic level never emitted | 438–439 |
| Measles | "If an outbreak is suspected"; Uganda's elimination target means each suspected case is reported | Outbreak threshold > 5 cases in a district in a month; outbreak confirmed when 3 of 5 cases are lab-positive | alert when cases ≥ 1; status note added when the 4-week district total is > 5 | 480–483 |
| Trypanosomiasis | "Number of cases or deaths is increasing over a period of time" (no number given) | "Two times the number usually seen in a similar period in the past" | alert when cases > baseline; epidemic when cases ≥ 2 × baseline (baseline = mean of the previous 4 weeks) | 538–539 |

```json
{
  "source": "Uganda MoH IDSR Technical Guidelines, 3rd ed. (2021)",
  "completeness_target_pct": {"value": 80, "source": "Annex 8B (district level), p. 329"},
  "timeliness_target_pct":   {"value": 80, "source": "Annex 8B (district level), p. 329"},
  "report_due": {"weekday": "Monday", "after_epi_week": true, "source": "Annex 2H, p. 125"},
  "diseases": {
    "cholera": {"rule": "absolute", "alert": 1, "epidemic": null,
      "status_note": "pending laboratory confirmation",
      "source": "S11, pp. 411-412"},
    "ebola_marburg": {"rule": "absolute", "alert": 1, "epidemic": null,
      "status_note": "pending laboratory confirmation; report case-based information immediately",
      "source": "S11, pp. 438-439"},
    "measles": {"rule": "absolute", "alert": 1, "epidemic": null,
      "status_note": "pending laboratory confirmation",
      "outbreak_check": {"window_weeks": 4, "more_than": 5,
        "status_note": "suspected outbreak (>5 cases in district in a month): collect blood from 5 cases"},
      "source": "S11, pp. 480-483"},
    "trypanosomiasis": {"rule": "baseline_ratio", "baseline_weeks": 4,
      "alert_ratio": 1.0, "epidemic_ratio": 2.0,
      "source": "S11, pp. 538-539"}
  }
}
```

**Rule semantics:**

- All rules are applied to **district-week totals** (the sum over that district's facilities, after validation and de-duplication).
- `absolute`: alert when cases ≥ `alert`. `epidemic: null` means the epidemic level is never emitted.
- `baseline_ratio`: baseline = mean of the district totals for the previous `baseline_weeks` weeks. Epidemic when cases ≥ `epidemic_ratio` × baseline. Otherwise alert when cases > `alert_ratio` × baseline (strictly greater). Only the highest level is emitted.
- If any baseline week is missing from the data, or the baseline is 0, no `baseline_ratio` signal is emitted for that district-week.
- For `measles`, if the sum over the report week and the 3 weeks before it is > 5, the `outbreak_check` status note replaces the default note.

**Project choices** (not guideline values): the 4-week trypanosomiasis baseline (the guideline means the same period in earlier years, and the synthetic data covers one season), the trypanosomiasis alert rule (the guideline gives no number), treating "a month" as 4 epi weeks for measles, and treating a count equal to a threshold as meeting it (≥).

**Worked example (Koboko trypanosomiasis, week 40):** weeks 36–39 = 4, 4, 4, 4 → baseline 4.0 → epidemic threshold 2 × 4.0 = 8.0. Week 40 = 8, and 8 ≥ 8.0, so the result is **epidemic**. With 7 cases the result would be **alert** (7 > 4.0 but 7 < 8.0).

---

## 8. Signal (output of signals)

**Edge:** `signals` → `facts`

**Function:** `signals(counts, dq_report, thresholds, districts, epi_year, epi_week) -> list[Signal]` (counts = the de-duplicated counts from `dq_checks`)

**Grain:** one Signal per district per disease per epi week where a rule fires. No Signal is created when nothing fires.

**Fields (dataclass `Signal`):**

| Field | Type | Meaning |
|---|---|---|
| `signal_id` | str | `"{disease}-{district}-{epi_year}W{epi_week:02d}"`, unique |
| `disease` | str | `DISEASES` |
| `district` | str | `DISTRICTS` |
| `epi_year` | int | report year |
| `epi_week` | int | report week |
| `rule` | str | `absolute` or `baseline_ratio` |
| `cases` | int | district-week suspected cases |
| `observed` | float | the value compared with the threshold (equal to `cases` for both rules) |
| `baseline` | float or null | baseline mean for `baseline_ratio`; null for `absolute` |
| `threshold` | float | the threshold that was met (`alert` value, or ratio × baseline) |
| `level` | str | `alert` or `epidemic` |
| `status_note` | str | from `thresholds.json`; empty string if none |
| `rule_source` | str | guideline citation from `thresholds.json` |
| `dq_caveat` | bool | true when the district's completeness is below target (section 5) |

`check_signal()` must confirm that: `level` is allowed for that disease (never `epidemic` when `epidemic` is null); `baseline` is null exactly when `rule` is `absolute`; `observed` ≥ `threshold`.

**Example (week 40):**

```json
[
  {"signal_id": "cholera-Kasese-2026W40", "disease": "cholera", "district": "Kasese",
   "epi_year": 2026, "epi_week": 40, "rule": "absolute", "cases": 3, "observed": 3,
   "baseline": null, "threshold": 1, "level": "alert",
   "status_note": "pending laboratory confirmation",
   "rule_source": "Uganda IDSR 3rd ed. (2021), S11, pp. 411-412", "dq_caveat": true},
  {"signal_id": "trypanosomiasis-Koboko-2026W40", "disease": "trypanosomiasis",
   "district": "Koboko", "epi_year": 2026, "epi_week": 40, "rule": "baseline_ratio",
   "cases": 8, "observed": 8, "baseline": 4.0, "threshold": 8.0, "level": "epidemic",
   "status_note": "", "rule_source": "Uganda IDSR 3rd ed. (2021), S11, pp. 538-539",
   "dq_caveat": false}
]
```

---

## 9. BulletinFacts (output of facts)

**Edge:** `facts` → `drafter` and `guard`

**Function:** `build_facts(counts, dq_report, signals, rejected_rows, raw_tables, population, epi_year, epi_week) -> BulletinFacts` (counts = de-duplicated counts from `dq_checks`; raw_tables = the two input CSVs as read, used to find each rejected row's week)

**Meaning:** every number the bulletin may use. The drafter writes only from this object, and the guard checks the draft against it. The layout follows the sample weekly bulletin in Annex 8J (p. 360).

**Fields (dataclass `BulletinFacts`):**

| Field | Type | Meaning |
|---|---|---|
| `epi_year`, `epi_week` | int | report week |
| `week_start`, `week_end` | str (ISO date) | Monday and Sunday of the epi week |
| `disease_table` | list of dict | one entry per disease in `DISEASES`, always all four |
| `reporting` | dict | timeliness and completeness per district and `all`, from DQReport |
| `targets` | dict | `completeness_pct` and `timeliness_pct` (80) |
| `dq_caveats` | list of str | districts with completeness below target |
| `rejected_row_count` | int | number of rejected input rows from the report week and its 4-week baseline window |
| `rates_per_100k` | list of dict | cases per 100,000 for each district-disease with cases > 0; `per_100k` is null if the district has no population |
| `signals` | list of str | `signal_id` values in this bulletin |

Each `disease_table` entry: `disease`, `cases`, `deaths`, `cfr_pct`, `districts_in_alert`, `districts_in_epidemic`.

**Rules:**

- Totals are summed over all districts for the report week, after validation and de-duplication.
- **CFR** = 100 × deaths / cases, rounded to 1 decimal place. `cfr_pct` is null when cases = 0.
- A district with an `epidemic` Signal is listed only under `districts_in_epidemic`, not also under alert.
- Percentages are whole numbers. **Rates** are rounded to 2 decimal places, using `district_population`.

**Example (week 40):**

```json
{
  "epi_year": 2026, "epi_week": 40, "week_start": "2026-09-28", "week_end": "2026-10-04",
  "disease_table": [
    {"disease": "cholera", "cases": 3, "deaths": 0, "cfr_pct": 0.0,
     "districts_in_alert": ["Kasese"], "districts_in_epidemic": []},
    {"disease": "ebola_marburg", "cases": 0, "deaths": 0, "cfr_pct": null,
     "districts_in_alert": [], "districts_in_epidemic": []},
    {"disease": "measles", "cases": 0, "deaths": 0, "cfr_pct": null,
     "districts_in_alert": [], "districts_in_epidemic": []},
    {"disease": "trypanosomiasis", "cases": 8, "deaths": 0, "cfr_pct": 0.0,
     "districts_in_alert": [], "districts_in_epidemic": ["Koboko"]}
  ],
  "reporting": {"Kasese": {"timeliness_pct": 67, "completeness_pct": 67},
                "Koboko": {"timeliness_pct": 67, "completeness_pct": 100},
                "all":    {"timeliness_pct": 67, "completeness_pct": 83}},
  "targets": {"completeness_pct": 80, "timeliness_pct": 80},
  "dq_caveats": ["Kasese"],
  "rejected_row_count": 0,
  "rates_per_100k": [
    {"district": "Kasese", "disease": "cholera", "per_100k": 0.35},
    {"district": "Koboko", "disease": "trypanosomiasis", "per_100k": 2.94}],
  "signals": ["cholera-Kasese-2026W40", "trypanosomiasis-Koboko-2026W40"]
}
```

`rejected_row_count` is 0 here because only the week-40 run's input window (weeks 36–40) is counted. The P3 negative count is in week 33.

Rate check: 3 / 853,831 × 100,000 = 0.35; 8 / 271,781 × 100,000 = 2.94.

---

## 10. Narrative (output of drafter, checked by guard)

**Edge:** `drafter` → `guard`, then `guard` → human sign-off

**Function:** `draft(facts, signals, mode="stub" or "llm", call=None, feedback=None) -> dict` (facts = BulletinFacts as a dict; signals = the Signals as dicts, because each signal sentence needs its own district count; `stub` fills a template with no LLM; `llm` sends the prompt in `prompts/drafter_system.md` to the model)

**Drafter output:** a JSON object with exactly these keys (`NARRATIVE_KEYS`), each a short paragraph of plain text:

| Key | Content |
|---|---|
| `overview` | the week, the districts and what was found, in one or two sentences |
| `signals` | one sentence per signal: disease, district, cases, level, status note |
| `data_quality` | completeness and timeliness against the 80% target, and DQ caveats |
| `actions` | the guideline's next steps for each signal level, without adding numbers |

**Guard rules (GuardResult = `passed: bool`, `problems: list[str]`):**

1. All four keys are present, and there are no other keys.
2. Every number in the text appears in BulletinFacts or the Signals (cases, deaths, percentages, rates, baselines, thresholds, week number, year, 80, the day numbers of the dates). Any other number is a problem.
3. A disease with no epidemic-level signal must not be called an "outbreak", "epidemic" or "confirmed". Each of these words is attributed to the nearest disease name in its clause. "Suspected outbreak" (the measles note) is allowed.
4. Every district in `dq_caveats` must be named in `data_quality`.
5. No other IDSR disease (e.g. malaria, meningitis) and no "<Name> District" that is not in BulletinFacts.

**Function:** `guard(narrative, facts, signals) -> GuardResult`; `draft_checked(facts, signals, mode, call, reviewer_comment)` runs draft + guard with one retry and the stub fallback.

If the guard fails, the draft goes back to the drafter once with the problems listed. If it fails again, the stub text is used and the reviewer sees the guard problems in the sign-off app.

**Example (passes the guard):**

```json
{
  "overview": "In epidemiological week 40 of 2026 (28 September to 4 October), Kasese and Koboko districts reported a cholera alert and a trypanosomiasis epidemic signal.",
  "signals": "Kasese reported 3 suspected cholera cases with no deaths, an alert pending laboratory confirmation. Koboko reported 8 trypanosomiasis cases with no deaths, reaching the epidemic (action) threshold of two times the usual number.",
  "data_quality": "Kasese completeness was 67%, below the 80% target, because one facility did not report, so the cholera count may be an undercount. Koboko completeness was 100%, but timeliness was 67% in both districts.",
  "actions": "For the cholera alert, report case-based information immediately, collect stool specimens for laboratory confirmation and search for further cases. For trypanosomiasis, review prevention activities, conduct active case finding and carry out vector control."
}
```

**Example (fails the guard):** "Kasese is experiencing a cholera outbreak with 5 cases." Two problems: "outbreak" is used for an alert-level signal (rule 3), and 5 is not in the facts (rule 2).

---

## 11. Sign-off record (output of the human decision node)

**Edge:** `app_signoff` → final bulletin

**Function:** `record_signoff(out_dir, reviewer, approved, comment) -> Signoff` (in `src/signoff.py`; the Streamlit page `src/app_signoff.py` calls it)

**Fields (`signoff.json`):** `epi_year` (int), `epi_week` (int), `approved` (bool), `reviewer` (str, not empty), `timestamp` (ISO date-time), `comment` (str; required when `approved` is false), `guard_passed` (bool).

**Rules:** `bulletin_final.md` is written only when `approved` is true, with the status line changed to "APPROVED by <reviewer> on <timestamp>". A rejection deletes any earlier `bulletin_final.md` and sends the comment back to the drafter as extra instructions. Approving a draft that failed the guard requires a comment.

**Example:**

```json
{"epi_year": 2026, "epi_week": 40, "approved": true, "reviewer": "District Surveillance Focal Person",
 "timestamp": "2026-10-06T10:15:00", "comment": "", "guard_passed": true}
```