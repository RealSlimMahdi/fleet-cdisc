"""merge, age, periods, messages and duration: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F10, DATE-F12, DATE-F13, DATE-F15,
DATE-F16, DATE-F17).
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import DerivationError, VerbUsageError

_ADSL = pl.from_repr("""
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 30  │
│ S2      ┆ 40  │
└─────────┴─────┘
""")


# ── DATE-F10 ──────────────────────────────────────────────────────────────────

_AE_F10 = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ AETERM │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S1      ┆ NAUSEA │
│ S9      ┆ RASH   │
└─────────┴────────┘
""")

_LB_F10 = pl.from_repr("""
┌──────────┬──────┐
│ VISITNUM ┆ AVAL │
│ ---      ┆ ---  │
│ i64      ┆ f64  │
╞══════════╪══════╡
│ 1        ┆ 5.1  │
│ 2        ┆ 5.4  │
└──────────┴──────┘
""")

_TV_F10 = pl.from_repr("""
┌──────────┬────────┐
│ VISITNUM ┆ AVISIT │
│ ---      ┆ ---    │
│ f64      ┆ str    │
╞══════════╪════════╡
│ 1.0      ┆ WEEK 1 │
│ 2.0      ┆ WEEK 2 │
└──────────┴────────┘
""")


def test_merge_how_outer_stops_and_names_full() -> None:
    """DATE-F10: how="outer" raises at the call and the message names how="full"."""
    with pytest.raises(VerbUsageError, match=r"merge\(how='outer'\).*Use how='full'"):
        _AE_F10.adam.merge(_ADSL, on="USUBJID", how="outer")

    full = _AE_F10.adam.merge(_ADSL, on="USUBJID", how="full").to_frame()
    assert full.columns == ["USUBJID", "AETERM", "AGE"]
    assert full["USUBJID"].to_list() == ["S1", "S9", "S2"]


def test_merge_whole_number_key_against_decimal_key_stops_at_the_call() -> None:
    """DATE-F10: an Int64 key against a Float64 key raises at merge, with the cast to write."""
    with pytest.raises(DerivationError) as err:
        _LB_F10.adam.merge(_TV_F10, on="VISITNUM")

    message = str(err.value)
    assert "merge(on=...): key 'VISITNUM' is Int64 in the pipeline and Float64" in message
    assert "pl.col('VISITNUM').cast(pl.Float64)" in message
    assert "character on one side" not in message

    cast = _LB_F10.with_columns(pl.col("VISITNUM").cast(pl.Float64))
    out = cast.adam.merge(_TV_F10, on="VISITNUM").to_frame()
    assert out["AVISIT"].to_list() == ["WEEK 1", "WEEK 2"]
