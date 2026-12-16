"""treatment_emergent and onset_recovery: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F01, DATE-F04, DATE-F06).
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import DerivationError

# ── DATE-F01 ──────────────────────────────────────────────────────────────────

# The case grid of QC-REPORT Q2 (QC-REPORT.md is deleted; the git history keeps it): TRTSDT 2024-01-10, TRTEDT 2024-02-10, end_window=30.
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


# ── DATE-F04 ──────────────────────────────────────────────────────────────────

_TIMED = pl.from_repr("""
┌──────────┬─────────────────────┬─────────────────────┬────────────┐
│ AETERM   ┆ ASTDTM              ┆ TRTSDTM             ┆ TRTSDT     │
│ ---      ┆ ---                 ┆ ---                 ┆ ---        │
│ str      ┆ datetime[μs]        ┆ datetime[μs]        ┆ date       │
╞══════════╪═════════════════════╪═════════════════════╪════════════╡
│ NAUSEA   ┆ 2024-01-10 07:00:00 ┆ 2024-01-10 08:00:00 ┆ 2024-01-10 │
│ HEADACHE ┆ 2024-01-10 09:00:00 ┆ 2024-01-10 08:00:00 ┆ 2024-01-10 │
│ RASH     ┆ null                ┆ 2024-01-10 08:00:00 ┆ 2024-01-10 │
└──────────┴─────────────────────┴─────────────────────┴────────────┘
""")


def test_two_date_times_compare_the_time() -> None:
    """DATE-F04: a pre-dose event on the first dose day is not treatment-emergent."""
    out = (
        _TIMED.adam.occds("ADAE")
        .treatment_emergent(start_date="ASTDTM", end_date=None, trtsdt="TRTSDTM")
        .to_frame()
    )

    assert out["TRTEMFL"].to_list() == [None, "Y", "Y"]


def test_two_date_times_with_an_offset_and_a_window() -> None:
    """DATE-F04: offset_days moves the date-time reference; the end window stays at date level."""
    ae = _TIMED.with_columns(pl.date(2024, 1, 10).alias("TRTEDT"))
    out = (
        ae.adam.occds("ADAE")
        .treatment_emergent(
            start_date="ASTDTM",
            end_date=None,
            trtsdt="TRTSDTM",
            trtedt="TRTEDT",
            end_window=0,
            offset_days=-1,
        )
        .to_frame()
    )

    assert out["TRTEMFL"].to_list() == ["Y", "Y", "Y"]


def test_a_date_time_and_a_date_compare_the_day() -> None:
    """DATE-F04: with a date on one side the days are compared, as before."""
    out = (
        _TIMED.adam.occds("ADAE")
        .treatment_emergent(start_date="ASTDTM", end_date=None, trtsdt="TRTSDT")
        .to_frame()
    )

    assert out["TRTEMFL"].to_list() == ["Y", "Y", "Y"]


# ── DATE-F06 ──────────────────────────────────────────────────────────────────


def test_a_blank_end_date_is_not_recovered() -> None:
    """DATE-F06: a blank text end date is missing, as in SAS."""
    # A dict, not from_repr: a repr cannot show "" and "  " apart.
    ae = pl.DataFrame(
        {
            "AESTDTC": ["2024-01-10", "2024-01-10", "2024-01-11", "2024-01-12", "2024-01-09"],
            "AEENDTC": ["", "  ", None, "2024-01-20", "2024-01-20"],
        }
    ).with_columns(pl.date(2024, 1, 10).alias("TRTSDT"))
    out = (
        ae.adam.occds("ADAE")
        .onset_recovery("RCVRYFL", start_date="AESTDTC", end_date="AEENDTC", ref_date="TRTSDT")
        .to_frame()
    )

    assert out["RCVRYFL"].to_list() == [None, None, None, "Y", None]


def test_a_date_end_date_still_counts() -> None:
    """DATE-F06: a pl.Date end date is read as before."""
    ae = pl.from_repr("""
┌────────────┬────────────┬────────────┐
│ ASTDT      ┆ AENDT      ┆ TRTSDT     │
│ ---        ┆ ---        ┆ ---        │
│ date       ┆ date       ┆ date       │
╞════════════╪════════════╪════════════╡
│ 2024-01-12 ┆ 2024-01-20 ┆ 2024-01-10 │
│ 2024-01-12 ┆ null       ┆ 2024-01-10 │
└────────────┴────────────┴────────────┘
""")
    out = (
        ae.adam.occds("ADAE")
        .onset_recovery("RCVRYFL", start_date="ASTDT", end_date="AENDT", ref_date="TRTSDT")
        .to_frame()
    )

    assert out["RCVRYFL"].to_list() == ["Y", None]
