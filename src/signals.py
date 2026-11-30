"""signals(): apply the threshold rules in CONTRACTS.md section 7, output Signals (section 8).

Rules run on district-week totals of suspected cases, after validation and
de-duplication. Thresholds come from config/thresholds.json (Uganda IDSR 2021,
Section 11). A count equal to a threshold meets it.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import pandas as pd

from src.dq_checks import dq_caveat_districts
from src.schemas import DISEASES, DQReport, Signal, check_signal, check_thresholds

SOURCE_PREFIX = "Uganda IDSR 3rd ed. (2021), "


def district_week_totals(counts: pd.DataFrame, epi_year: int) -> pd.DataFrame:
    """Cases per district, disease and week (one row each); counts must be de-duplicated."""
    year = counts[counts.epi_year == epi_year]
    return year.groupby(["district", "disease", "epi_week"], as_index=False)["cases"].sum()


def _total(totals: pd.DataFrame, district: str, disease: str, week: int) -> int | None:
    """District-week total, or None if the district sent no rows that week."""
    hit = totals[(totals.district == district) & (totals.disease == disease) & (totals.epi_week == week)]
    return int(hit.cases.iloc[0]) if len(hit) else None


def signals(counts: pd.DataFrame, dq_report: DQReport, thresholds: dict,
            districts: list[str], epi_year: int, epi_week: int) -> list[Signal]:
    """Return one Signal per district and disease where a rule fires in the report week."""
    check_thresholds(thresholds)
    totals = district_week_totals(counts, epi_year)
    caveats = set(dq_caveat_districts(dq_report))
    found = []

    for district in districts:
        for disease in DISEASES:
            rule = thresholds["diseases"][disease]
            cases = _total(totals, district, disease, epi_week)
            if cases is None:
                continue  # no report from this district this week: nothing to compare
            level, threshold, baseline = None, None, None
            note = rule.get("status_note", "")

            if rule["rule"] == "absolute":
                if rule.get("epidemic") is not None and cases >= rule["epidemic"]:
                    level, threshold = "epidemic", rule["epidemic"]
                elif cases >= rule["alert"]:
                    level, threshold = "alert", rule["alert"]
                check = rule.get("outbreak_check")
                if level and check:  # measles: > 5 cases in the district in a month
                    weeks = range(epi_week - check["window_weeks"] + 1, epi_week + 1)
                    window = sum(_total(totals, district, disease, w) or 0 for w in weeks)
                    if window > check["more_than"]:
                        note = check["status_note"]

            else:  # baseline_ratio
                weeks = range(epi_week - rule["baseline_weeks"], epi_week)
                history = [_total(totals, district, disease, w) for w in weeks]
                if any(h is None for h in history):
                    continue  # a baseline week is missing: no signal (section 7)
                baseline = sum(history) / len(history)
                if baseline == 0:
                    continue  # baseline 0: no ratio rule (section 7)
                epidemic_at = rule["epidemic_ratio"] * baseline
                alert_at = rule["alert_ratio"] * baseline
                if cases >= epidemic_at:
                    level, threshold = "epidemic", epidemic_at
                elif cases > alert_at:  # strictly above baseline
                    level, threshold = "alert", alert_at

            if level is None:
                continue
            s = Signal(
                signal_id=f"{disease}-{district}-{epi_year}W{epi_week:02d}",
                disease=disease, district=district, epi_year=epi_year, epi_week=epi_week,
                rule=rule["rule"], cases=cases, observed=cases, baseline=baseline,
                threshold=threshold, level=level, status_note=note,
                rule_source=SOURCE_PREFIX + rule["source"],
                dq_caveat=district in caveats,
            )
            check_signal(s, thresholds)
            found.append(s)
    return found
