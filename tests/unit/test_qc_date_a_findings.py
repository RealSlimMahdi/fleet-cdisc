"""treatment_emergent and onset_recovery: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F01, DATE-F04, DATE-F06).
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import DerivationError

# ── DATE-F01 ──────────────────────────────────────────────────────────────────

# The case grid of QC-REPORT Q2: TRTSDT 2024-01-10, TRTEDT 2024-02-10, end_window=30.
_Q2_GRID = pl.from_repr("""
┌──────┬─────────┬────────────┬────────────┬────────────┬────────────┬─────────┐
│ CASE ┆ AESTDTC ┆ AEENDTC    ┆ TRTSDT     ┆ TRTEDT     ┆ ASTDT_EXP  ┆ EXPECT  │
│ ---  ┆ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---        ┆ ---     │
│ i64  ┆ str     ┆ str        ┆ date       ┆ date       ┆ date       ┆ str     │
╞══════╪═════════╪════════════╪════════════╪════════════╪════════════╪═════════╡
│ 1    ┆ null    ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ null       ┆ Y       │
│ 2    ┆ null    ┆ 2023-12-01 ┆ 2024-01-10 ┆ 2024-02-10 ┆ null       ┆ null    │
│ 3    ┆ null    ┆ 2024-01-20 ┆ 2024-01-10 ┆ 2024-02-10 ┆ null       ┆ Y       │
│ 4    ┆ 2023-06 ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ 2023-06-01 ┆ null    │
│ 5    ┆ 2023-06 ┆ 2023-07    ┆ 2024-01-10 ┆ 2024-02-10 ┆ 2023-06-01 ┆ null    │
│ 6    ┆ 2023-06 ┆ 2023-07-15 ┆ 2024-01-10 ┆ 2024-02-10 ┆ 2023-06-01 ┆ null    │
│ 7    ┆ 2023    ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ 2023-01-01 ┆ null    │
│ 8    ┆ 2024-01 ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ 2024-01-10 ┆ Y       │
│ 9    ┆ 2025    ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ 2025-01-01 ┆ null    │
└──────┴─────────┴────────────┴────────────┴────────────┴────────────┴─────────┘
""")


def test_imputed_dates_give_the_q2_grid() -> None:
    """DATE-F01: .date() (first day, not before TRTSDT; last day) then treatment_emergent."""
    out = (
        _Q2_GRID.adam.occds("ADAE")
        .date("ASTDT", source="AESTDTC", min_date="TRTSDT")
        .date("AENDT", source="AEENDTC", impute="last")
        .treatment_emergent(
            start_date="ASTDT",
            end_date="AENDT",
            trtsdt="TRTSDT",
            trtedt="TRTEDT",
            end_window=30,
        )
        .to_frame()
    )

    assert out["ASTDT"].to_list() == out["ASTDT_EXP"].to_list()
    assert out["TRTEMFL"].to_list() == out["EXPECT"].to_list()


@pytest.mark.parametrize(
    ("column", "value"),
    [("AESTDTC", "2023-06"), ("AESTDTC", "10JAN2024"), ("AEENDTC", "2023-07")],
)
def test_partial_or_unreadable_text_is_refused(column: str, value: str) -> None:
    """DATE-F01: a partial or unreadable text date is not a missing date; the error names .date()."""
    ae = _Q2_GRID.select("AESTDTC", "AEENDTC", "TRTSDT").head(1)
    ae = ae.with_columns(pl.lit(value).alias(column))
    with pytest.raises(DerivationError, match=rf"{column}.*'{value}'.*no complete date.*\.date\("):
        ae.adam.occds("ADAE").treatment_emergent(
            start_date="AESTDTC", end_date="AEENDTC", trtsdt="TRTSDT"
        )


def test_complete_text_dates_are_still_read() -> None:
    """DATE-F01: a complete --DTC text (with or without a time) and a blank are accepted."""
    ae = pl.from_repr("""
┌──────────────────┬─────────┬────────────┐
│ AESTDTC          ┆ AEENDTC ┆ TRTSDT     │
│ ---              ┆ ---     ┆ ---        │
│ str              ┆ str     ┆ date       │
╞══════════════════╪═════════╪════════════╡
│ 2024-01-09       ┆         ┆ 2024-01-10 │
│ 2024-01-10T08:00 ┆ null    ┆ 2024-01-10 │
└──────────────────┴─────────┴────────────┘
""")
    out = (
        ae.adam.occds("ADAE")
        .treatment_emergent(start_date="AESTDTC", end_date="AEENDTC", trtsdt="TRTSDT")
        .to_frame()
    )

    assert out["TRTEMFL"].to_list() == [None, "Y"]
