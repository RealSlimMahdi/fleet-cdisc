"""first_date, last_date and argument checks: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F03, DATE-F08, DATE-F11, DATE-F14).
"""

from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)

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
