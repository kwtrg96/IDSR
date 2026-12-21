"""Tests for src/validate.py, using CONTRACTS.md section 4 and the planted problems."""
import io
from pathlib import Path

import pandas as pd
import pytest

from src.validate import validate_tables

DATA = Path(__file__).resolve().parent.parent / "data"
HEADER = "org_unit_id,district,epi_year,epi_week,disease,cases,deaths\n"
STATUS = ("org_unit_id,district,epi_year,epi_week,due_date,received_date\n"
          "NIY73zF93pM,Kasese,2026,40,2026-10-05,2026-10-04\n")


def read(text):
    return pd.read_csv(io.StringIO(text))


def test_synthetic_data_rejects_only_p3():
    counts = pd.read_csv(DATA / "weekly_counts.csv")
    status = pd.read_csv(DATA / "reporting_status.csv")
    org = pd.read_csv(DATA / "org_units.csv")
    clean_counts, clean_status, rejected = validate_tables(counts, status, org)
    assert len(rejected) == 1
    r = rejected.iloc[0]
    assert (r.table, r.row_index, r.column, r.failure_case) == ("weekly_counts", 72, "cases", "-2")
    assert len(clean_counts) == len(counts) - 1
    assert len(clean_status) == len(status)


def test_blank_count_rejected_not_zero():
    counts = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,3,0\n"
                           "aKmOqqxiDuQ,Kasese,2026,40,measles,,0\n")
    clean, _, rejected = validate_tables(counts, read(STATUS))
    assert len(clean) == 1
    assert rejected.iloc[0].check == "not_nullable" and rejected.iloc[0].row_index == 1


def test_text_in_number_column_rejected():  # a coercion failure is row-level
    counts = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,3,0\n"
                           "aKmOqqxiDuQ,Kasese,2026,40,measles,three,0\n")
    clean, _, rejected = validate_tables(counts, read(STATUS))
    assert len(clean) == 1 and rejected.iloc[0].column == "cases"


def test_missing_column_stops_run():
    counts = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,3,0\n").drop(columns="deaths")
    with pytest.raises(ValueError, match="table-level"):
        validate_tables(counts, read(STATUS))


def test_unknown_facility_rejected():
    counts = read(HEADER + "XXXXXXXXXXX,Kasese,2026,40,cholera,1,0\n")
    org = pd.read_csv(DATA / "org_units.csv")
    clean, _, rejected = validate_tables(counts, read(STATUS), org)
    assert clean.empty and rejected.iloc[0].check == "org_unit_id_in_org_units"


def test_wrong_district_for_facility_rejected():
    counts = read(HEADER + "NIY73zF93pM,Koboko,2026,40,cholera,1,0\n")
    org = pd.read_csv(DATA / "org_units.csv")
    _, _, rejected = validate_tables(counts, read(STATUS), org)
    assert rejected.iloc[0].check == "district_matches_org_units"


def test_clean_data_has_no_rejections():
    counts = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,3,0\n")
    _, _, rejected = validate_tables(counts, read(STATUS))
    assert rejected.empty


def test_unknown_disease_rejected():  # only the four bulletin diseases are accepted
    counts = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,1,0\n"
                           "NIY73zF93pM,Kasese,2026,40,malaria,40,0\n")
    clean, _, rejected = validate_tables(counts, read(STATUS))
    assert list(clean.disease) == ["cholera"]
    assert rejected.iloc[0].column == "disease"


def test_extra_column_stops_run():  # no patient-level fields such as a name can enter
    counts = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,1,0\n").assign(patient_name="A")
    with pytest.raises(ValueError, match="table-level"):
        validate_tables(counts, read(STATUS))
