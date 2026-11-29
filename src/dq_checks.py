"""dq_checks(): data-quality report, CONTRACTS.md section 5.

Completeness and timeliness per district use the Uganda IDSR 2021 formulas
(Annex 8G, p. 355): timeliness = 100*T/N, completeness = 100*(N-W)/N,
with an 80% district target (Annex 8B, p. 329).
Row-level flags (duplicate, deaths_gt_cases, outlier) cover the report week
and the 4 weeks before it (the baseline window).

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import pandas as pd

from src.schemas import DQReport, check_dq_report

WINDOW_WEEKS = 4        # baseline window, CONTRACTS.md sections 5 and 7
OUTLIER_FACTOR = 5      # project choice: count > 5 x previous 4-week median


def _pct(numerator: int, denominator: int) -> int:
    return round(100 * numerator / denominator)


def _reporting(status: pd.DataFrame, org_units: pd.DataFrame, epi_year: int, epi_week: int,
               completeness_target: int, timeliness_target: int) -> tuple[list, dict]:
    week = status[(status.epi_year == epi_year) & (status.epi_week == epi_week)]
    rows = []
    for district in sorted(org_units.district.unique()):
        expected_ids = set(org_units.loc[org_units.district == district, "org_unit_id"])
        got = week[week.org_unit_id.isin(expected_ids) & week.received_date.notna()]
        on_time = int((got.received_date <= got.due_date).sum())
        late = int((got.received_date > got.due_date).sum())
        n = len(expected_ids)
        not_received = n - on_time - late          # no row, or a blank received_date
        entry = {"district": district, "expected": n, "on_time": on_time, "late": late,
                 "not_received": not_received,
                 "completeness_pct": _pct(n - not_received, n),
                 "timeliness_pct": _pct(on_time, n)}
        entry["below_target"] = (
            (["completeness"] if entry["completeness_pct"] < completeness_target else [])
            + (["timeliness"] if entry["timeliness_pct"] < timeliness_target else []))
        rows.append(entry)
    totals = {k: sum(r[k] for r in rows) for k in ["expected", "on_time", "late", "not_received"]}
    totals["completeness_pct"] = _pct(totals["expected"] - totals["not_received"], totals["expected"])
    totals["timeliness_pct"] = _pct(totals["on_time"], totals["expected"])
    return rows, totals


def _flags(counts: pd.DataFrame, epi_year: int, epi_week: int) -> list[dict]:
    first_week = epi_week - WINDOW_WEEKS
    in_window = (counts.epi_year == epi_year) & counts.epi_week.between(first_week, epi_week)
    flags = []

    # duplicate: identical rows (CONTRACTS.md section 5)
    dups = counts[in_window & counts.duplicated(keep="first")]
    for _, r in dups.iterrows():
        flags.append({"type": "duplicate", "org_unit_id": r.org_unit_id, "disease": r.disease,
                      "epi_week": int(r.epi_week), "detail": "identical row appears more than once"})

    deduped = counts.drop_duplicates()
    window = deduped[in_window.loc[deduped.index]]

    # deaths_gt_cases
    for _, r in window[window.deaths > window.cases].iterrows():
        flags.append({"type": "deaths_gt_cases", "org_unit_id": r.org_unit_id, "disease": r.disease,
                      "epi_week": int(r.epi_week),
                      "detail": f"{int(r.deaths)} deaths but {int(r.cases)} cases"})

    # outlier: facility count > 5 x median of that facility's previous 4 weeks (median > 0)
    year = deduped[deduped.epi_year == epi_year]
    for _, r in window.iterrows():
        prev = year[(year.org_unit_id == r.org_unit_id) & (year.disease == r.disease)
                    & year.epi_week.between(r.epi_week - WINDOW_WEEKS, r.epi_week - 1)]
        if prev.empty:
            continue
        median = prev.cases.median()
        if median > 0 and r.cases > OUTLIER_FACTOR * median:
            flags.append({"type": "outlier", "org_unit_id": r.org_unit_id, "disease": r.disease,
                          "epi_week": int(r.epi_week),
                          "detail": f"{int(r.cases)} cases; previous 4-week median {median:g}"})
    return sorted(flags, key=lambda f: (f["epi_week"], f["type"], f["org_unit_id"]))


def dq_checks(counts: pd.DataFrame, status: pd.DataFrame, org_units: pd.DataFrame,
              thresholds: dict, epi_year: int, epi_week: int) -> tuple[DQReport, pd.DataFrame]:
    """Return (DQReport, de-duplicated counts) for the report week.

    counts and status must be the clean tables from validate_tables().
    """
    completeness_target = thresholds["completeness_target_pct"]["value"]
    timeliness_target = thresholds["timeliness_target_pct"]["value"]
    by_district, overall = _reporting(status, org_units, epi_year, epi_week,
                                      completeness_target, timeliness_target)
    report = DQReport(epi_year=epi_year, epi_week=epi_week, by_district=by_district,
                      overall=overall, flags=_flags(counts, epi_year, epi_week),
                      completeness_target_pct=completeness_target,
                      timeliness_target_pct=timeliness_target)
    check_dq_report(report)
    return report, counts.drop_duplicates().reset_index(drop=True)


def dq_caveat_districts(report: DQReport) -> list[str]:
    """Districts whose completeness is below target (CONTRACTS.md section 5)."""
    return [d["district"] for d in report.by_district if "completeness" in d["below_target"]]
