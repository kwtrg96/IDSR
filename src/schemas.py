"""Data contracts in code. See CONTRACTS.md: that file is the source of truth.

Tables (CSV files) are checked with Pandera DataFrameModel classes.
Single objects (reports, signals, facts) are dataclasses with a check_*() function.
"""
from dataclasses import dataclass, field

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

# ---- Shared vocabulary (CONTRACTS.md section 0.1) -------------------------
DISEASES = ["cholera", "ebola_marburg", "measles", "trypanosomiasis"]
DISTRICTS = ["Kasese", "Koboko"]
LEVELS = ["alert", "epidemic"]
RULES = ["absolute", "baseline_ratio"]
NARRATIVE_KEYS = ["overview", "signals", "data_quality", "actions"]
REJECTED_COLUMNS = ["table", "row_index", "column", "check", "failure_case"]


# ---- Section 1: weekly_counts ----------------------------------------------
class WeeklyCounts(pa.DataFrameModel):
    """One row per facility per disease per epi week (one HMIS 033b line)."""

    org_unit_id: Series[str]
    district: Series[str] = pa.Field(isin=DISTRICTS)
    epi_year: Series[int] = pa.Field(ge=2000)
    epi_week: Series[int] = pa.Field(ge=1, le=53)
    disease: Series[str] = pa.Field(isin=DISEASES)
    # Nullable integer type, so a blank is reported as not_nullable
    # (a blank is missing, never zero: IDSR 2021 pp. 110, 146).
    cases: Series[pd.Int64Dtype] = pa.Field(ge=0, nullable=False)
    deaths: Series[pd.Int64Dtype] = pa.Field(ge=0, nullable=False)

    class Config:
        strict = True   # no missing or extra columns
        coerce = True   # convert text from the CSV to the right types


# ---- Section 2: reporting_status -------------------------------------------
class ReportingStatus(pa.DataFrameModel):
    """One row per facility per epi week that a report was expected."""

    org_unit_id: Series[str]
    district: Series[str] = pa.Field(isin=DISTRICTS)
    epi_year: Series[int] = pa.Field(ge=2000)
    epi_week: Series[int] = pa.Field(ge=1, le=53)
    due_date: Series[pa.DateTime]
    received_date: Series[pa.DateTime] = pa.Field(nullable=True)  # null = not received

    @pa.dataframe_check
    def due_date_is_monday(cls, df: pd.DataFrame) -> Series[bool]:
        return df["due_date"].dt.day_of_week == 0

    class Config:
        strict = True
        coerce = True
        unique = ["org_unit_id", "epi_year", "epi_week"]


# ---- Section 3a: org_units -------------------------------------------------
class OrgUnits(pa.DataFrameModel):
    org_unit_id: Series[str] = pa.Field(unique=True)
    facility_name: Series[str]
    level: Series[str]
    ownership: Series[str]
    subcounty: Series[str]
    district: Series[str] = pa.Field(isin=DISTRICTS)
    subregion: Series[str]
    region: Series[str]
    latitude: Series[float] = pa.Field(ge=-1.5, le=4.5)    # Uganda's latitude range
    longitude: Series[float] = pa.Field(ge=29.5, le=35.0)  # Uganda's longitude range

    class Config:
        strict = True
        coerce = True


# ---- Section 3b: district_population ---------------------------------------
class DistrictPopulation(pa.DataFrameModel):
    district: Series[str] = pa.Field(isin=DISTRICTS, unique=True)
    census_year: Series[int]
    population: Series[int] = pa.Field(gt=0)
    male: Series[int] = pa.Field(ge=0)
    female: Series[int] = pa.Field(ge=0)
    source: Series[str]

    @pa.dataframe_check
    def population_is_male_plus_female(cls, df: pd.DataFrame) -> Series[bool]:
        return df["population"] == df["male"] + df["female"]

    class Config:
        strict = True
        coerce = True


# ---- Section 5: DQReport ---------------------------------------------------
@dataclass
class DQReport:
    epi_year: int
    epi_week: int
    by_district: list      # one dict per district: expected, on_time, late, ...
    overall: dict
    flags: list            # dicts: type, org_unit_id, disease, epi_week, detail
    completeness_target_pct: int = 80
    timeliness_target_pct: int = 80


def check_dq_report(r: DQReport) -> None:
    for d in r.by_district + [r.overall]:
        n, t, late, w = d["expected"], d["on_time"], d["late"], d["not_received"]
        assert n > 0, "expected (N) must be > 0"
        assert t + late + w == n, "on_time + late + not_received must equal expected"
        assert d["timeliness_pct"] == round(100 * t / n), "timeliness = 100*T/N"
        assert d["completeness_pct"] == round(100 * (n - w) / n), "completeness = 100*(N-W)/N"
    for f in r.flags:
        assert f["type"] in {"duplicate", "deaths_gt_cases", "outlier"}, f"bad flag {f}"


# ---- Section 8: Signal -----------------------------------------------------
@dataclass
class Signal:
    signal_id: str
    disease: str
    district: str
    epi_year: int
    epi_week: int
    rule: str
    cases: int
    observed: float
    baseline: float | None
    threshold: float
    level: str
    status_note: str
    rule_source: str
    dq_caveat: bool


def check_signal(s: Signal, thresholds: dict) -> None:
    assert s.disease in DISEASES, f"unknown disease {s.disease}"
    assert s.district in DISTRICTS, f"unknown district {s.district}"
    assert s.rule in RULES, f"unknown rule {s.rule}"
    assert s.level in LEVELS, f"unknown level {s.level}"
    assert s.signal_id == f"{s.disease}-{s.district}-{s.epi_year}W{s.epi_week:02d}"
    assert (s.baseline is None) == (s.rule == "absolute"), "baseline null only for absolute"
    assert s.observed >= s.threshold, "observed must be >= threshold"
    rule = thresholds["diseases"][s.disease]
    if rule.get("epidemic", "x") is None:
        assert s.level != "epidemic", f"{s.disease} never emits epidemic"


# ---- Section 9: BulletinFacts ----------------------------------------------
@dataclass
class BulletinFacts:
    epi_year: int
    epi_week: int
    week_start: str
    week_end: str
    disease_table: list
    reporting: dict
    targets: dict
    dq_caveats: list
    rejected_row_count: int
    rates_per_100k: list
    signals: list = field(default_factory=list)


def check_bulletin_facts(f: BulletinFacts) -> None:
    assert [row["disease"] for row in f.disease_table] == DISEASES, "all four diseases, in order"
    for row in f.disease_table:
        if row["cases"] == 0:
            assert row["cfr_pct"] is None, "CFR is null when cases = 0"
        else:
            assert row["cfr_pct"] == round(100 * row["deaths"] / row["cases"], 1)
        both = set(row["districts_in_alert"]) & set(row["districts_in_epidemic"])
        assert not both, "a district is listed under alert or epidemic, not both"


# ---- Section 10: guard result ----------------------------------------------
@dataclass
class GuardResult:
    passed: bool
    problems: list = field(default_factory=list)


# ---- Section 11: sign-off record -------------------------------------------
@dataclass
class Signoff:
    epi_year: int
    epi_week: int
    approved: bool
    reviewer: str
    timestamp: str
    comment: str
    guard_passed: bool


def check_signoff(s: Signoff) -> None:
    assert s.reviewer.strip(), "reviewer must not be empty"
    if not s.approved:
        assert s.comment.strip(), "a rejection needs a comment"


# ---- Section 4: rejected_rows (the policy itself is in src/validate.py) ----
class RejectedRows(pa.DataFrameModel):
    """One row per failing value set aside by validate_tables()."""

    table: Series[str] = pa.Field(isin=["weekly_counts", "reporting_status"])
    row_index: Series[int] = pa.Field(ge=0)
    column: Series[str]
    check: Series[str]
    failure_case: Series[str]

    class Config:
        strict = True
        coerce = True


# ---- Section 7: config/thresholds.json (the values live in the JSON file) --
def check_thresholds(t: dict) -> None:
    """Check the shape of config/thresholds.json before signals uses it."""
    for key in ["completeness_target_pct", "timeliness_target_pct"]:
        assert 0 < t[key]["value"] <= 100, f"{key} must be a percentage"
        assert t[key]["source"], f"{key} needs a source"
    assert sorted(t["diseases"]) == sorted(DISEASES), "one entry per disease, no others"
    for name, rule in t["diseases"].items():
        assert rule["rule"] in RULES, f"{name}: unknown rule {rule['rule']}"
        assert rule.get("source"), f"{name}: every rule needs a guideline source"
        if rule["rule"] == "absolute":
            assert rule["alert"] >= 1, f"{name}: alert must be >= 1"
            assert "epidemic" in rule, f"{name}: say epidemic (a number or null)"
        else:  # baseline_ratio
            assert rule["baseline_weeks"] >= 1, f"{name}: baseline_weeks must be >= 1"
            assert 0 < rule["alert_ratio"] <= rule["epidemic_ratio"], \
                f"{name}: need 0 < alert_ratio <= epidemic_ratio"
