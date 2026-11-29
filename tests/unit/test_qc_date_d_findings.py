"""merge, age, periods, messages and duration: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F10, DATE-F12, DATE-F13, DATE-F15,
DATE-F16, DATE-F17).
"""

from __future__ import annotations

import datetime as dt
import warnings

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


# ── DATE-F12 ──────────────────────────────────────────────────────────────────

_DM_F12 = pl.from_repr("""
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ BRTHDT     ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2001-03-01 ┆ 2000-02-29 │
│ S2      ┆ 1956-06-01 ┆ 2021-05-31 │
│ S3      ┆ 2001-02-28 ┆ 2000-02-29 │
│ S4      ┆ 2003-02-28 ┆ 2000-02-28 │
└─────────┴────────────┴────────────┘
""")


def test_age_before_birth_counts_completed_years_and_warns() -> None:
    """DATE-F12: a reference date before birth gives the admiral age (-1, not -2) and a warning."""
    with pytest.warns(UserWarning, match=r"age_from_dates: 3 record\(s\).*before the birth"):
        out = _DM_F12.adam.adsl.age_from_dates("AAGE").to_frame()

    # S1: one year and one day before birth. S3: one day less than a year. S4: 3 years.
    assert out["AAGE"].to_list() == [-1, 64, 0, -3]
    assert out["AAGE"].dtype == pl.Int64


def test_age_with_no_date_error_gives_no_warning() -> None:
    """DATE-F12: a frame with no reference date before birth gives no warning."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = _DM_F12.filter(pl.col("USUBJID") == "S2").adam.adsl.age_from_dates("AAGE").to_frame()

    assert out["AAGE"].to_list() == [64]


def test_peds_age_years_follows_the_same_rule() -> None:
    """DATE-F12: peds.age_years uses the same helper, so it gives -1 and the warning."""
    with pytest.warns(UserWarning, match=r"age_years: 3 record\(s\)"):
        out = _DM_F12.adam.peds.age_years(
            "AAGE", birth_date="BRTHDT", analysis_date="TRTSDT"
        ).to_frame()

    assert out["AAGE"].to_list() == [-1, 64, 0, -3]


# ── DATE-F13 ──────────────────────────────────────────────────────────────────

_DM_F13 = pl.from_repr("""
┌─────────┬────────────┬────────────┬────────┬─────────┐
│ USUBJID ┆ TR01SDT    ┆ TR01EDT    ┆ ARM    ┆ RAWDTC  │
│ ---     ┆ ---        ┆ ---        ┆ ---    ┆ ---     │
│ str     ┆ date       ┆ date       ┆ str    ┆ str     │
╞═════════╪════════════╪════════════╪════════╪═════════╡
│ S1      ┆ 2024-01-01 ┆ 2024-02-01 ┆ DRUG A ┆ 2024-01 │
└─────────┴────────────┴────────────┴────────┴─────────┘
""")

_P1 = {"number": 1, "start": "TR01SDT", "end": "TR01EDT"}


def test_derive_period_good_entry_still_works() -> None:
    """DATE-F13: a correct entry gives AP01SDT, AP01EDT and TRT01P."""
    out = _DM_F13.adam.adsl.derive_period(periods=[{**_P1, "treatment": "ARM"}]).to_frame()

    assert out["AP01SDT"].to_list() == [dt.date(2024, 1, 1)]
    assert out["AP01EDT"].to_list() == [dt.date(2024, 2, 1)]
    assert out["TRT01P"].to_list() == ["DRUG A"]


@pytest.mark.parametrize(
    ("periods", "error", "match"),
    [
        (
            [{**_P1, "treatmnt": "ARM"}],
            DerivationError,
            r"unknown key\(s\) 'treatmnt' \(did you mean 'treatment'\?\)",
        ),
        ([{"number": 1, "start": "TR01SDT"}], DerivationError, r"has no \['end'\] key"),
        ([{**_P1, "number": 100}], DerivationError, r"number=100 must be a whole number.*1 to 99"),
        ([{**_P1, "number": "1"}], DerivationError, r"number='1' must be a whole number"),
        ([{**_P1, "number": True}], DerivationError, r"number=True must be a whole number"),
        (
            [{**_P1, "start": "RAWDTC"}],
            DerivationError,
            r"start column 'RAWDTC' is String, but AP01SDT needs a date column.*\.date\(\)",
        ),
        ([{**_P1, "end": "TR01EDTT"}], DerivationError, r"'TR01EDTT' \(did you mean 'TR01EDT'\?\)"),
        ([_P1, _P1], DerivationError, r"period 1 is given two times"),
        (_P1, VerbUsageError, r"periods must be a list of dictionaries"),
    ],
)
def test_derive_period_checks_each_entry_at_the_call(periods, error, match) -> None:
    """DATE-F13: a wrong period entry raises at the call and names derive_period."""
    with pytest.raises(error, match=r"derive_period\(\).*" + match):
        _DM_F13.adam.adsl.derive_period(periods=periods)
