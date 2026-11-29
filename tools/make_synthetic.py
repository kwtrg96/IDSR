"""Make the synthetic input data for the IDSR Bulletin Agent.

Writes, into data/:
  weekly_counts.csv        CONTRACTS.md section 1 (synthetic)
  reporting_status.csv     CONTRACTS.md section 2 (synthetic)
  org_units.csv            CONTRACTS.md section 3a (real, Master Facility List)
  district_population.csv  CONTRACTS.md section 3b (real, 2024 census)
  ground_truth.json        CONTRACTS.md section 6 (answer key for tests)

Weeks 31-40 of 2026, six facilities, four diseases. No randomness: the
background is fixed so the planted problems P1-P8 are the only surprises.
All case counts, deaths and reporting dates are SYNTHETIC.

Run from the project folder:  python tools/make_synthetic.py
Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import csv
import json
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
YEAR = 2026
WEEKS = range(31, 41)  # 31..40
DISEASES = ["cholera", "ebola_marburg", "measles", "trypanosomiasis"]

# Section 3a: real facilities (Uganda Master Facility List)
ORG_UNITS = [
    # org_unit_id, facility_name, level, ownership, subcounty, district, subregion, region, lat, lon
    ("NIY73zF93pM", "Nyakimasa Health Centre III", "HC III", "GOV", "Bwera", "Kasese", "Tooro", "Western", 0.053984, 29.761121),
    ("aKmOqqxiDuQ", "Bugoye Health Centre III", "HC III", "GOV", "Bugoye", "Kasese", "Tooro", "Western", 0.301658, 30.098497),
    ("NnsD6CDsZKx", "Buhuhira Health Centre III", "HC III", "GOV", "Buhuhira", "Kasese", "Tooro", "Western", 0.384475, 30.125279),
    ("gSxv8y8vQ4H", "Gborokolongo Health Centre III", "HC III", "GOV", "Abuku", "Koboko", "West Nile", "Northern", 3.42925, 31.063889),
    ("URmGWanfgpn", "Dranya Health Centre III", "HC III", "GOV", "Dranya", "Koboko", "West Nile", "Northern", 3.367821, 30.959675),
    ("CyZwgWizfmy", "Kuluba Health Centre III", "HC III", "GOV", "Keri Town Council", "Koboko", "West Nile", "Northern", 3.505875, 30.942302),
]
ORG_COLS = ["org_unit_id", "facility_name", "level", "ownership", "subcounty",
            "district", "subregion", "region", "latitude", "longitude"]

# Section 3b: real populations (UBOS NPHC 2024 Final Report Vol. 1)
POPULATION = [
    ("Kasese", 2024, 853831, 408524, 445307, "UBOS NPHC 2024 Final Vol. 1, Table 2.4 D, p. 27"),
    ("Koboko", 2024, 271781, 130234, 141547, "UBOS NPHC 2024 Final Vol. 1, Table 2.4 C, p. 26"),
]
POP_COLS = ["district", "census_year", "population", "male", "female", "source"]

# Section 6: fixed trypanosomiasis background (Koboko total 4 per week; Kasese 0)
TRYP_BACKGROUND = {"gSxv8y8vQ4H": 2, "URmGWanfgpn": 1, "CyZwgWizfmy": 1}

# IDs used by the planted problems
NYAKIMASA, BUGOYE, BUHUHIRA = "NIY73zF93pM", "aKmOqqxiDuQ", "NnsD6CDsZKx"
GBOROKOLONGO, DRANYA, KULUBA = "gSxv8y8vQ4H", "URmGWanfgpn", "CyZwgWizfmy"


def week_monday(week: int) -> date:
    """Monday of the epi week (ISO weeks: week 40 of 2026 starts 28 September)."""
    return date.fromisocalendar(YEAR, week, 1)


def due_date(week: int) -> date:
    """Reports are due the Monday after the epi week ends (Annex 2H, p. 125)."""
    return week_monday(week) + timedelta(days=7)


def make_counts() -> list[dict]:
    rows = []
    for week in WEEKS:
        for unit in ORG_UNITS:
            org_id, district = unit[0], unit[5]
            if org_id == BUHUHIRA and week == 40:
                continue  # P1: missing report, no rows at all
            for disease in DISEASES:
                cases, deaths = 0, 0  # zero reporting: 0, never blank
                if disease == "trypanosomiasis":
                    cases = TRYP_BACKGROUND.get(org_id, 0)

                # Planted problems (CONTRACTS.md section 6)
                if (org_id, week, disease) == (KULUBA, 33, "trypanosomiasis"):
                    cases = -2                      # P3: negative count
                if (org_id, week, disease) == (DRANYA, 34, "trypanosomiasis"):
                    cases, deaths = 1, 3            # P5: deaths > cases
                if (org_id, week, disease) == (GBOROKOLONGO, 35, "trypanosomiasis"):
                    cases = 20                      # P6: 10x outlier (usual 2)
                if (org_id, week, disease) == (NYAKIMASA, 40, "cholera"):
                    cases = 3                       # P7: cholera alert
                if week == 40 and disease == "trypanosomiasis" and district == "Koboko":
                    cases = {GBOROKOLONGO: 3, DRANYA: 3, KULUBA: 2}[org_id]  # P8: total 8

                row = {"org_unit_id": org_id, "district": district, "epi_year": YEAR,
                       "epi_week": week, "disease": disease, "cases": cases, "deaths": deaths}
                rows.append(row)
                if (org_id, week, disease) == (GBOROKOLONGO, 32, "trypanosomiasis"):
                    rows.append(dict(row))          # P4: exact duplicate row
    return rows


def make_status() -> list[dict]:
    rows = []
    for week in WEEKS:
        due = due_date(week)
        for i, unit in enumerate(ORG_UNITS):
            org_id, district = unit[0], unit[5]
            if org_id == BUHUHIRA and week == 40:
                continue  # P1: no status row either
            # On time: first and third facility in each district send a day early,
            # the second on the due date itself.
            received = due - timedelta(days=1) if i % 3 != 1 else due
            if org_id == KULUBA and week == 40:
                received = due + timedelta(days=3)  # P2: 3 days late
            rows.append({"org_unit_id": org_id, "district": district, "epi_year": YEAR,
                         "epi_week": week, "due_date": due.isoformat(),
                         "received_date": received.isoformat()})
    return rows


GROUND_TRUTH = {
    "epi_year": YEAR,
    "synthetic": True,
    "planted": [
        {"id": "P1", "type": "missing_report", "org_unit_id": BUHUHIRA, "epi_week": 40},
        {"id": "P2", "type": "late_report", "org_unit_id": KULUBA, "epi_week": 40, "days_late": 3},
        {"id": "P3", "type": "negative_count", "org_unit_id": KULUBA, "epi_week": 33,
         "disease": "trypanosomiasis", "value": -2},
        {"id": "P4", "type": "duplicate", "org_unit_id": GBOROKOLONGO, "epi_week": 32,
         "disease": "trypanosomiasis"},
        {"id": "P5", "type": "deaths_gt_cases", "org_unit_id": DRANYA, "epi_week": 34,
         "disease": "trypanosomiasis", "cases": 1, "deaths": 3},
        {"id": "P6", "type": "outlier", "org_unit_id": GBOROKOLONGO, "epi_week": 35,
         "disease": "trypanosomiasis", "value": 20},
        {"id": "P7", "type": "signal", "signal_id": "cholera-Kasese-2026W40", "level": "alert"},
        {"id": "P8", "type": "signal", "signal_id": "trypanosomiasis-Koboko-2026W40",
         "level": "epidemic", "boundary": True},
    ],
    "expected_signals": {
        "2026W35": ["trypanosomiasis-Koboko-2026W35"],
        "2026W40": ["cholera-Kasese-2026W40", "trypanosomiasis-Koboko-2026W40"],
    },
}


def write_csv(path: Path, columns: list[str], rows: list) -> None:
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row[c] for c in columns] if isinstance(row, dict) else row)


def main() -> None:
    DATA.mkdir(exist_ok=True)
    counts, status = make_counts(), make_status()
    write_csv(DATA / "weekly_counts.csv",
              ["org_unit_id", "district", "epi_year", "epi_week", "disease", "cases", "deaths"],
              counts)
    write_csv(DATA / "reporting_status.csv",
              ["org_unit_id", "district", "epi_year", "epi_week", "due_date", "received_date"],
              status)
    write_csv(DATA / "org_units.csv", ORG_COLS, ORG_UNITS)
    write_csv(DATA / "district_population.csv", POP_COLS, POPULATION)
    (DATA / "ground_truth.json").write_text(json.dumps(GROUND_TRUTH, indent=2) + "\n")
    print(f"weekly_counts.csv: {len(counts)} rows; reporting_status.csv: {len(status)} rows")
    print(f"Wrote 5 files to {DATA} (counts and dates are SYNTHETIC)")


if __name__ == "__main__":
    main()
