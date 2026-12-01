"""render_bulletin(): lay out the bulletin as Markdown.

Table layout follows the sample weekly bulletin in Uganda IDSR 2021, Annex 8J
(p. 360): disease, cases, deaths, CFR %, districts in alert / epidemic, then
timeliness and completeness. Every number comes from BulletinFacts.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
from datetime import date

from src.drafter import DISEASE_NAMES

SECTION_TITLES = {"overview": "Overview", "signals": "Signals this week",
                  "data_quality": "Data quality", "actions": "Recommended actions"}


def _d(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


def _cell(values: list[str]) -> str:
    return ", ".join(values) if values else "–"


def render_bulletin(facts: dict, signals: list[dict], narrative: dict, status: str) -> str:
    lines = [
        f"# Weekly IDSR Epidemiological Bulletin: Epi Week {facts['epi_week']}, {facts['epi_year']}",
        "",
        f"**Period:** {_d(facts['week_start'])} to {_d(facts['week_end'])}  ",
        f"**Districts:** {', '.join(d for d in facts['reporting'] if d != 'all')}  ",
        f"**Status:** {status}",
        "",
        "> SYNTHETIC DATA: all case counts, deaths and reporting dates are made up for "
        "testing. Facility names and populations are real public reference data.",
        "",
        "## Table 1. Priority diseases",
        "",
        "| Disease | Cases | Deaths | CFR (%) | Districts in alert | Districts in epidemic |",
        "|---|---|---|---|---|---|",
    ]
    for row in facts["disease_table"]:
        cfr = "–" if row["cfr_pct"] is None else f"{row['cfr_pct']:.1f}"
        name = DISEASE_NAMES[row['disease']]
        lines.append(f"| {name[0].upper() + name[1:]} | {row['cases']} | {row['deaths']} | {cfr} "
                     f"| {_cell(row['districts_in_alert'])} | {_cell(row['districts_in_epidemic'])} |")

    t = facts["targets"]
    lines += ["", f"## Table 2. Reporting (target {t['completeness_pct']}%)", "",
              "| District | Completeness (%) | Timeliness (%) |", "|---|---|---|"]
    for district, r in facts["reporting"].items():
        name = "**All districts**" if district == "all" else district
        lines.append(f"| {name} | {r['completeness_pct']} | {r['timeliness_pct']} |")

    for key, title in SECTION_TITLES.items():
        lines += ["", f"## {title}", "", narrative[key]]

    if signals:
        lines += ["", "## Signal details", "",
                  "| Signal | Rule | Cases | Baseline | Threshold | Level | Source |",
                  "|---|---|---|---|---|---|---|"]
        for s in signals:
            base = "–" if s["baseline"] is None else f"{s['baseline']:g}"
            lines.append(f"| {s['signal_id']} | {s['rule']} | {s['cases']} | {base} "
                         f"| {s['threshold']:g} | {s['level']} | {s['rule_source']} |")
    if facts["rates_per_100k"]:
        lines += ["", "## Cases per 100,000 population (2024 census)", ""]
        for r in facts["rates_per_100k"]:
            rate = "population not available" if r["per_100k"] is None else f"{r['per_100k']:.2f}"
            lines.append(f"- {r['district']}, {DISEASE_NAMES[r['disease']]}: {rate}")
    if facts["rejected_row_count"]:
        lines += ["", f"_{facts['rejected_row_count']} input row(s) failed validation and were "
                      "excluded; see rejected_rows.csv._"]
    lines += ["", "---", "Thresholds: Uganda National Technical Guidelines for IDSR, 3rd ed. (2021). "
              "Completeness and timeliness: Annex 8G formulas, Annex 8B targets.", ""]
    return "\n".join(lines)
