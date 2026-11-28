"""Check the synthetic data against CONTRACTS.md sections 1, 2, 3 and 6."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pandera.pandas as pa
import pytest

from src.schemas import DistrictPopulation, OrgUnits, ReportingStatus, WeeklyCounts

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module", autouse=True)
def make_data():
    subprocess.run([sys.executable, str(ROOT / "tools" / "make_synthetic.py")], check=True)


def counts():
    return pd.read_csv(DATA / "weekly_counts.csv")


def status():
    return pd.read_csv(DATA / "reporting_status.csv")


def test_reference_tables_valid():
    OrgUnits.validate(pd.read_csv(DATA / "org_units.csv"))
    DistrictPopulation.validate(pd.read_csv(DATA / "district_population.csv"))


def test_status_valid():
    ReportingStatus.validate(status())


def test_only_planted_negative_fails_schema():  # P3 is the only schema failure
    with pytest.raises(pa.errors.SchemaErrors) as err:
        WeeklyCounts.validate(counts(), lazy=True)
    fails = err.value.failure_cases
    assert len(fails) == 1 and fails.iloc[0]["failure_case"] == -2


def test_week40_matches_contract_example():  # sections 1 and 2 examples
    w = counts().query("epi_week == 40")
    assert len(w) == 20  # 5 reporting facilities x 4 diseases
    assert "NnsD6CDsZKx" not in set(w.org_unit_id)  # P1
    pos = w[w.cases > 0].set_index(["org_unit_id", "disease"]).cases.to_dict()
    assert pos == {("NIY73zF93pM", "cholera"): 3, ("gSxv8y8vQ4H", "trypanosomiasis"): 3,
                   ("URmGWanfgpn", "trypanosomiasis"): 3, ("CyZwgWizfmy", "trypanosomiasis"): 2}
    late = status().query("epi_week == 40 and org_unit_id == 'CyZwgWizfmy'")
    assert late.received_date.item() == "2026-10-08"  # P2


def test_koboko_trypanosomiasis_totals():  # section 6 table
    c = counts().drop_duplicates()
    k = c[(c.district == "Koboko") & (c.disease == "trypanosomiasis") & (c.cases >= 0)]
    totals = k.groupby("epi_week").cases.sum().to_dict()
    assert totals == {31: 4, 32: 4, 33: 3, 34: 4, 35: 22, 36: 4, 37: 4, 38: 4, 39: 4, 40: 8}


def test_ground_truth_lists_all_planted_problems():
    gt = json.loads((DATA / "ground_truth.json").read_text())
    assert [p["id"] for p in gt["planted"]] == [f"P{i}" for i in range(1, 9)]
    assert gt["synthetic"] is True
