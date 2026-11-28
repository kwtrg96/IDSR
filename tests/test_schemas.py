"""Tests for src/schemas.py, using the examples in CONTRACTS.md."""
import io

import pandas as pd
import pandera.pandas as pa
import pytest

from src.schemas import DistrictPopulation, ReportingStatus, Signal, WeeklyCounts, check_signal

HEADER = "org_unit_id,district,epi_year,epi_week,disease,cases,deaths\n"


def read(text):
    return pd.read_csv(io.StringIO(text))


def test_good_row_passes():
    WeeklyCounts.validate(read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,3,0\n"))


def test_negative_count_fails():  # planted problem P3
    with pytest.raises(pa.errors.SchemaError):
        WeeklyCounts.validate(read(HEADER + "CyZwgWizfmy,Koboko,2026,33,trypanosomiasis,-2,0\n"))


def test_blank_count_fails_not_zero():  # a blank is missing, never zero
    with pytest.raises(pa.errors.SchemaError):
        WeeklyCounts.validate(read(HEADER + "aKmOqqxiDuQ,Kasese,2026,40,measles,,0\n"))


def test_unknown_disease_fails():
    with pytest.raises(pa.errors.SchemaError):
        WeeklyCounts.validate(read(HEADER + "aKmOqqxiDuQ,Kasese,2026,40,malaria,1,0\n"))


def test_missing_column_fails():
    df = read(HEADER + "NIY73zF93pM,Kasese,2026,40,cholera,3,0\n").drop(columns="deaths")
    with pytest.raises(pa.errors.SchemaError):
        WeeklyCounts.validate(df)


def test_blank_received_date_allowed():  # null = not received
    df = read("org_unit_id,district,epi_year,epi_week,due_date,received_date\n"
              "CyZwgWizfmy,Koboko,2026,40,2026-10-05,\n")
    ReportingStatus.validate(df)


def test_population_must_add_up():
    df = pd.DataFrame({"district": ["Kasese"], "census_year": [2024], "population": [853831],
                       "male": [408524], "female": [1], "source": ["UBOS"]})
    with pytest.raises(pa.errors.SchemaError):
        DistrictPopulation.validate(df)


def test_cholera_never_epidemic():
    thresholds = {"diseases": {"cholera": {"epidemic": None}}}
    bad = Signal("cholera-Kasese-2026W40", "cholera", "Kasese", 2026, 40, "absolute",
                 3, 3, None, 1, "epidemic", "", "p. 412", True)
    with pytest.raises(AssertionError):
        check_signal(bad, thresholds)
