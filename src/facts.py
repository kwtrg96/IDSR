"""build_facts(): every number the bulletin may use, CONTRACTS.md section 9.

Layout follows the sample weekly bulletin in Uganda IDSR 2021, Annex 8J (p. 360):
disease, cases, deaths, CFR %, districts in alert / epidemic, timeliness %,
completeness %. The drafter writes only from these facts and the guard checks
the draft against them.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
from dataclasses import asdict
from datetime import date

import pandas as pd

from src.dq_checks import WINDOW_WEEKS, dq_caveat_districts
from src.schemas import DISEASES, BulletinFacts, DQReport, Signal, check_bulletin_facts


def _rejected_in_window(rejected: pd.DataFrame, raw: dict, epi_year: int, epi_week: int) -> int:
    """Count rejected input rows that belong to the report week or its baseline window.

    raw maps table name -> the DataFrame as read from the CSV (before validation),
    so each rejected row's epi_week can be looked up by row_index. A row whose week
    cannot be read is counted, to be safe.
    """
    if rejected.empty:
        return 0
    first = epi_week - WINDOW_WEEKS
    rows = set()
    for _, r in rejected.iterrows():
        table = raw.get(r["table"])
        try:
            row = table.iloc[int(r["row_index"])]
            year, week = int(row["epi_year"]), int(row["epi_week"])
            if year != epi_year or not first <= week <= epi_week:
                continue
        except (AttributeError, KeyError, ValueError, TypeError, IndexError):
            pass  # unreadable: count it
        rows.add((r["table"], int(r["row_index"])))
    return len(rows)


def build_facts(counts: pd.DataFrame, dq_report: DQReport, signals: list[Signal],
                rejected_rows: pd.DataFrame, raw_tables: dict, population: pd.DataFrame,
                epi_year: int, epi_week: int) -> BulletinFacts:
    """counts = de-duplicated counts from dq_checks; raw_tables = {"weekly_counts": df, "reporting_status": df}."""
    week = counts[(counts.epi_year == epi_year) & (counts.epi_week == epi_week)]

    disease_table = []
    for disease in DISEASES:
        rows = week[week.disease == disease]
        cases, deaths = int(rows.cases.sum()), int(rows.deaths.sum())
        disease_table.append({
            "disease": disease, "cases": cases, "deaths": deaths,
            "cfr_pct": round(100 * deaths / cases, 1) if cases else None,
            "districts_in_alert": sorted(s.district for s in signals
                                         if s.disease == disease and s.level == "alert"),
            "districts_in_epidemic": sorted(s.district for s in signals
                                            if s.disease == disease and s.level == "epidemic"),
        })

    reporting = {d["district"]: {"timeliness_pct": d["timeliness_pct"],
                                 "completeness_pct": d["completeness_pct"]}
                 for d in dq_report.by_district}
    reporting["all"] = {"timeliness_pct": dq_report.overall["timeliness_pct"],
                        "completeness_pct": dq_report.overall["completeness_pct"]}

    pop = population.set_index("district")["population"]
    by_district = week.groupby(["district", "disease"], as_index=False)["cases"].sum()
    rates = []
    for _, r in by_district[by_district.cases > 0].iterrows():
        p = pop.get(r.district)
        rates.append({"district": r.district, "disease": r.disease,
                      "per_100k": round(r.cases / p * 100_000, 2) if p else None})

    facts = BulletinFacts(
        epi_year=epi_year, epi_week=epi_week,
        week_start=date.fromisocalendar(epi_year, epi_week, 1).isoformat(),
        week_end=date.fromisocalendar(epi_year, epi_week, 7).isoformat(),
        disease_table=disease_table,
        reporting=reporting,
        targets={"completeness_pct": dq_report.completeness_target_pct,
                 "timeliness_pct": dq_report.timeliness_target_pct},
        dq_caveats=dq_caveat_districts(dq_report),
        rejected_row_count=_rejected_in_window(rejected_rows, raw_tables, epi_year, epi_week),
        rates_per_100k=rates,
        signals=[s.signal_id for s in signals],
    )
    check_bulletin_facts(facts)
    return facts


def facts_to_dict(facts: BulletinFacts) -> dict:
    """Plain dict, ready for json.dumps (used by the drafter, guard and outputs)."""
    return asdict(facts)
