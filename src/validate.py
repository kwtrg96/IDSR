"""validate_tables(): the validation policy in CONTRACTS.md section 4.

- Table-level failure (missing or extra column, a whole column of the wrong
  type) -> raise ValueError and stop the run.
- Row-level failure (a bad value in a row) -> move the row to rejected_rows,
  drop it, and validate again, up to MAX_PASSES times.
- Rejected rows are never repaired or filled in.

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import pandas as pd
import pandera.pandas as pa

from src.schemas import REJECTED_COLUMNS, RejectedRows, ReportingStatus, WeeklyCounts

MAX_PASSES = 5


def _validate_one(df: pd.DataFrame, model, table: str) -> tuple[pd.DataFrame, list[dict]]:
    """Validate one table, removing bad rows until it passes."""
    work = df.copy()
    rejected: list[dict] = []
    for _ in range(MAX_PASSES):
        try:
            clean = model.validate(work, lazy=True)
            return clean.reset_index(drop=True), rejected
        except pa.errors.SchemaErrors as err:
            fails = err.failure_cases
            row_level = fails[fails["index"].notna()]
            table_level = fails[fails["index"].isna()]
            # A failure with no row index is about the whole table. If there are
            # also bad rows, remove those first: a bad value (e.g. text in a number
            # column) can make a column check crash. Stop only when table-level
            # failures remain with no bad rows left to remove.
            if row_level.empty:
                raise ValueError(
                    f"{table}: table-level contract failure, run stopped.\n"
                    f"{table_level[['schema_context', 'column', 'check', 'failure_case']].to_string(index=False)}"
                ) from err
            fails = row_level
            for _, f in fails.iterrows():
                rejected.append({
                    "table": table,
                    "row_index": int(f["index"]),
                    "column": str(f["column"]),
                    "check": str(f["check"]),
                    "failure_case": str(f["failure_case"]),
                })
            work = work.drop(index=fails["index"].astype(int).unique())
    raise ValueError(f"{table}: still failing after {MAX_PASSES} passes")


def _check_org_units(df: pd.DataFrame, org_units: pd.DataFrame, table: str) -> tuple[pd.DataFrame, list[dict]]:
    """Section 1/2 rule: org_unit_id must be in org_units, with the same district."""
    home = org_units.set_index("org_unit_id")["district"]
    rejected = []
    bad_index = []
    for i, row in df.iterrows():
        if row["org_unit_id"] not in home.index:
            check, column = "org_unit_id_in_org_units", "org_unit_id"
        elif home[row["org_unit_id"]] != row["district"]:
            check, column = "district_matches_org_units", "district"
        else:
            continue
        bad_index.append(i)
        rejected.append({"table": table, "row_index": int(i), "column": column,
                         "check": check, "failure_case": str(row[column])})
    return df.drop(index=bad_index), rejected


def validate_tables(counts: pd.DataFrame, status: pd.DataFrame,
                    org_units: pd.DataFrame | None = None):
    """Return (clean_counts, clean_status, rejected_rows).

    row_index is the row's position in the input file (0-based, header excluded),
    so the input DataFrames must come straight from pd.read_csv.
    """
    rejected: list[dict] = []
    counts, status = counts.reset_index(drop=True), status.reset_index(drop=True)
    if org_units is not None:
        counts, r1 = _check_org_units(counts, org_units, "weekly_counts")
        status, r2 = _check_org_units(status, org_units, "reporting_status")
        rejected += r1 + r2
    clean_counts, r3 = _validate_one(counts, WeeklyCounts, "weekly_counts")
    clean_status, r4 = _validate_one(status, ReportingStatus, "reporting_status")
    rejected += r3 + r4
    rejected_rows = RejectedRows.validate(pd.DataFrame(rejected, columns=REJECTED_COLUMNS))
    return clean_counts, clean_status, rejected_rows
