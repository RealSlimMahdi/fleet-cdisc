"""first_date, last_date and argument checks: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F03, DATE-F08, DATE-F11, DATE-F14).
"""

from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import DerivationError

_DM = pl.from_repr("""
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S2      │
└─────────┘
""")


# ── DATE-F03 ──────────────────────────────────────────────────────────────────

_EX_F03 = pl.from_repr("""
┌─────────┬──────────────────┬──────────────────┐
│ USUBJID ┆ EXSTDTC          ┆ EXENDTC          │
│ ---     ┆ ---              ┆ ---              │
│ str     ┆ str              ┆ str              │
╞═════════╪══════════════════╪══════════════════╡
│ S1      ┆ 2024-01-10T08:00 ┆ 2024-01-10T08:00 │
│ S1      ┆ 2024-01-03       ┆ 2024-01-12       │
│ S2      ┆ 2024-02-01       ┆ 2024-02          │
└─────────┴──────────────────┴──────────────────┘
""")


def test_dtm_target_imputes_the_time_of_a_date_only_value() -> None:
    """DATE-F03: a date with no time takes 00:00:00 (first) or 23:59:59 (last) and TMF H."""
    out = (
        _DM.adam.adsl.first_date("TRTSDT", from_dataset=_EX_F03, date_col="EXSTDTC")
        .first_date("TRTSDTM", from_dataset=_EX_F03, date_col="EXSTDTC")
        .to_frame()
    )

    assert out["TRTSDT"].to_list() == [dt.date(2024, 1, 3), dt.date(2024, 2, 1)]
    assert out["TRTSDTM"].to_list() == [dt.datetime(2024, 1, 3), dt.datetime(2024, 2, 1)]
    assert out["TRTSTMF"].to_list() == ["H", "H"]

    with pytest.warns(UserWarning, match=r"EXENDTC.*1 partial.*2024-02"):
        last = _DM.adam.adsl.last_date(
            "TRTEDTM", from_dataset=_EX_F03, date_col="EXENDTC"
        ).to_frame()

    assert last["TRTEDTM"].to_list() == [dt.datetime(2024, 1, 12, 23, 59, 59), None]
    assert last["TRTETMF"].to_list() == ["H", None]


# ── DATE-F08 ──────────────────────────────────────────────────────────────────

_EX_F08 = pl.from_repr("""
┌─────────┬───────┬──────────────────┐
│ USUBJID ┆ EXSEQ ┆ EXSTDTC          │
│ ---     ┆ ---   ┆ ---              │
│ str     ┆ i64   ┆ str              │
╞═════════╪═══════╪══════════════════╡
│ S1      ┆ 1     ┆ 2024-01-03T10:00 │
│ S1      ┆ 2     ┆ 2024-01-03       │
│ S1      ┆ 3     ┆ 2024-01-03T08:00 │
│ S1      ┆ 4     ┆ 2024-01-05       │
│ S2      ┆ 1     ┆ 2024-02-07       │
│ S2      ┆ 2     ┆ 2024-02-07T09:00 │
│ S2      ┆ 3     ┆ 2024-02-07T21:00 │
└─────────┴───────┴──────────────────┘
""")


@pytest.mark.parametrize("descending", [False, True])
def test_dtc_target_takes_the_earliest_time_whatever_the_row_order(descending: bool) -> None:
    """DATE-F08: the *DTC text does not depend on the order of the records of the first day."""
    ex = _EX_F08.sort("EXSEQ", descending=descending)

    first = _DM.adam.adsl.first_date("RFXSTDTC", from_dataset=ex, date_col="EXSTDTC").to_frame()
    last = _DM.adam.adsl.last_date("RFXENDTC", from_dataset=ex, date_col="EXSTDTC").to_frame()

    assert first["RFXSTDTC"].to_list() == ["2024-01-03T08:00", "2024-02-07T09:00"]
    assert last["RFXENDTC"].to_list() == ["2024-01-05", "2024-02-07T21:00"]


# ── DATE-F11 ──────────────────────────────────────────────────────────────────


def test_numeric_date_column_raises() -> None:
    """DATE-F11: a SAS date number is not taken as a date (ADR-0022)."""
    ex = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ EXSTDT │
│ ---     ┆ ---    │
│ str     ┆ i64    │
╞═════════╪════════╡
│ S1      ┆ 23385  │
│ S1      ┆ 23392  │
└─────────┴────────┘
""")

    with pytest.raises(DerivationError, match=r"first_date\('TRTSDT'\).*EXSTDT.*number"):
        _DM.adam.adsl.first_date("TRTSDT", from_dataset=ex, date_col="EXSTDT")


def test_date_column_to_a_dtm_target_gives_a_datetime() -> None:
    """DATE-F11: a pl.Date source gives a pl.Datetime for a *DTM target."""
    ex = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ EXSTDT     │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-03 │
│ S1      ┆ 2024-01-10 │
└─────────┴────────────┘
""")

    out = _DM.adam.adsl.first_date("TRTSDTM", from_dataset=ex, date_col="EXSTDT").to_frame()

    assert out.schema["TRTSDTM"] == pl.Datetime("us")
    assert out["TRTSDTM"].to_list() == [dt.datetime(2024, 1, 3), None]
