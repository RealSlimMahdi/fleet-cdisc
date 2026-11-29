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


# ── DATE-F15 ──────────────────────────────────────────────────────────────────

_AE_F15 = pl.from_repr("""
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ AESTDTC    ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-03    ┆ 2024-03-20 │
│ S2      ┆ 2024-03-15 ┆ 2024-03-01 │
└─────────┴────────────┴────────────┘
""")

_TIMES_F15 = pl.from_repr("""
┌─────────┬─────────────────────┬────────┐
│ USUBJID ┆ AESTDTC             ┆ AESTTM │
│ ---     ┆ ---                 ┆ ---    │
│ str     ┆ str                 ┆ str    │
╞═════════╪═════════════════════╪════════╡
│ S1      ┆ 2024-03-15T24:00    ┆ 10:30  │
│ S2      ┆ 2024-03-15T10:30:60 ┆ 10:30  │
│ S3      ┆ 2024-03-15T10:30    ┆ 11:00  │
│ S4      ┆ 2024-03-15T10:30    ┆ 10:30  │
│ S5      ┆ 2024-03-15          ┆ 09:15  │
└─────────┴─────────────────────┴────────┘
""")


def test_merge_keep_empty_list_brings_no_column() -> None:
    """DATE-F15: merge(keep=[]) brings no column of the right frame, as merge_adsl(keep=[])."""
    by_merge = _AE_F15.adam.occds("ADAE").merge(_ADSL, on="USUBJID", keep=[]).to_frame()
    by_merge_adsl = _AE_F15.adam.occds("ADAE").merge_adsl(_ADSL, keep=[]).to_frame()

    assert by_merge.columns == ["USUBJID", "AESTDTC", "TRTSDT"]
    assert by_merge.equals(by_merge_adsl)

    every = _AE_F15.adam.occds("ADAE").merge(_ADSL, on="USUBJID").to_frame()
    assert every.columns == ["USUBJID", "AESTDTC", "TRTSDT", "AGE"]


def test_custom_flag_name_on_dtm_target_must_name_the_time_flag() -> None:
    """DATE-F15: flag="MYF" on a *DTM target raises; a name with DTF gives the two flags."""
    with pytest.raises(DerivationError, match=r"date\('ASTDTM'\): flag='MYF' names the date flag"):
        _AE_F15.adam.date("ASTDTM", source="AESTDTC", flag="MYF")

    out = _AE_F15.adam.date("ASTDTM", source="AESTDTC", flag="XDTF").to_frame()
    assert out["XDTF"].to_list() == ["D", None]
    assert out["XTMF"].to_list() == ["H", "H"]

    dt_target = _AE_F15.adam.date("ASTDT", source="AESTDTC", flag="MYF").to_frame()
    assert dt_target["MYF"].to_list() == ["D", None]


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
@pytest.mark.parametrize("bound", ["min_date", "max_date"])
def test_bound_literal_that_is_not_a_real_date_raises(namespace: str, bound: str) -> None:
    """DATE-F15: min_date="2024-02-30" raises; before, the bound was dropped with no message."""
    verbs = getattr(_AE_F15, namespace)
    with pytest.raises(DerivationError, match=rf"{bound}=\): '2024-02-30' is not a real date"):
        verbs.date("ASTDT", source="AESTDTC", **{bound: "2024-02-30"})

    good = verbs.date("ASTDT", source="AESTDTC", min_date="2024-03-20").to_frame()
    assert good["ASTDT"].to_list() == [dt.date(2024, 3, 20), dt.date(2024, 3, 15)]


def test_dt_target_warning_says_the_date_is_kept() -> None:
    """DATE-F15: a good date with a bad time keeps the date, and the warning says so."""
    with pytest.warns(UserWarning) as caught:
        out = _TIMES_F15.adam.date("ASTDT", source="AESTDTC").to_frame()

    assert out["ASTDT"].to_list() == [dt.date(2024, 3, 15)] * 5
    messages = [str(w.message) for w in caught]
    assert any("the time part of 2 value(s) of AESTDTC is not ISO 8601" in m for m in messages)
    assert any("the date is kept in ASTDT" in m for m in messages)
    assert not any("is null for them" in m for m in messages)


def test_dtm_target_gives_null_for_second_60() -> None:
    """DATE-F15: second 60 is out of the range, so ASTDTM is null, as the warning says."""
    with pytest.warns(UserWarning, match=r"2 value\(s\) of AESTDTC are not ISO 8601.*null"):
        out = _TIMES_F15.adam.date("ASTDTM", source="AESTDTC").to_frame()

    assert out["ASTDTM"].to_list()[:3] == [None, None, dt.datetime(2024, 3, 15, 10, 30)]
    assert out["ASTTMF"].to_list()[:3] == [None, None, "S"]


def test_time_column_that_differs_from_the_time_of_the_source_warns() -> None:
    """DATE-F15: a source that holds a time keeps it; one warning counts the other times."""
    with pytest.warns(UserWarning) as caught:
        out = _TIMES_F15.adam.date("ASTDTM", source="AESTDTC", time="AESTTM").to_frame()

    assert out["ASTDTM"].to_list()[2:] == [
        dt.datetime(2024, 3, 15, 10, 30),
        dt.datetime(2024, 3, 15, 10, 30),
        dt.datetime(2024, 3, 15, 9, 15),
    ]
    differs = [str(w.message) for w in caught if "differs from AESTTM" in str(w.message)]
    assert len(differs) == 1
    assert "1 value(s) of AESTDTC already hold a time" in differs[0]
    assert "AESTTM is not used" in differs[0]


def test_first_date_with_impute_does_not_say_pass_impute() -> None:
    """DATE-F15: with impute= given, the warning for 2024-02-30 does not say "Pass impute="."""
    ex = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ EXSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-02-30 │
│ S1      ┆ 2024-03-01 │
└─────────┴────────────┘
""")
    with pytest.warns(UserWarning) as caught:
        out = _ADSL.adam.adsl.first_date(
            "TRTSDT", from_dataset=ex, date_col="EXSTDTC", impute="first"
        ).to_frame()

    assert out["TRTSDT"].to_list() == [dt.date(2024, 3, 1), None]
    message = str(caught[0].message)
    assert "1 value(s) that are not a real date" in message
    assert "Pass impute=" not in message

    with pytest.warns(UserWarning, match=r"Pass impute= to impute partial dates"):
        _ADSL.adam.adsl.first_date("TRTSDT", from_dataset=ex, date_col="EXSTDTC").to_frame()


def test_age_years_counts_an_age_with_no_unit() -> None:
    """DATE-F15: AGE 30 with a null AGEU is in the count of the age_years warning."""
    dm = pl.from_repr("""
┌─────────┬──────┬───────┐
│ USUBJID ┆ AGE  ┆ AGEU  │
│ ---     ┆ ---  ┆ ---   │
│ str     ┆ i64  ┆ str   │
╞═════════╪══════╪═══════╡
│ S1      ┆ 30   ┆ null  │
│ S2      ┆ 40   ┆ YEAR  │
│ S3      ┆ 50   ┆ YEARS │
│ S4      ┆ null ┆ null  │
└─────────┴──────┴───────┘
""")
    with pytest.warns(UserWarning, match=r"age_years\(\): 2 row\(s\) have an AGEU that is missing"):
        out = dm.adam.adsl.age_years().to_frame()

    assert out["AAGE"].to_list() == [None, None, 50.0, None]


# ── DATE-F16 ──────────────────────────────────────────────────────────────────

_DS_F16 = pl.from_repr("""
┌─────────┬───────────────┬────────────┐
│ USUBJID ┆ DSDECOD       ┆ DSSTDTC    │
│ ---     ┆ ---           ┆ ---        │
│ str     ┆ str           ┆ str        │
╞═════════╪═══════════════╪════════════╡
│ S1      ┆ COMPLETED     ┆ 2024-03-01 │
│ S1      ┆ ADVERSE EVENT ┆ 2024-03-02 │
│ S2      ┆ COMPLETED     ┆ 2024-03-05 │
└─────────┴───────────────┴────────────┘
""")


def test_adsl_merge_raises_when_the_right_frame_repeats_a_subject() -> None:
    """DATE-F16: on df.adam.adsl a repeated subject in the right frame raises at to_frame()."""
    plan = _ADSL.adam.adsl.merge(_DS_F16, on="USUBJID", keep=["DSDECOD"])

    with pytest.raises(DerivationError) as err:
        plan.to_frame()

    message = str(err.value)
    assert "the right frame has more than one row for 1 value(s) of USUBJID (USUBJID=S1)" in message
    assert "ADSL holds one record per subject (ADaMIG 1.3 section 3.2)" in message


def test_adsl_merge_with_one_record_per_subject_runs() -> None:
    """DATE-F16: a where= that leaves one record per subject gives one ADSL record per subject."""
    out = _ADSL.adam.adsl.merge(
        _DS_F16, on="USUBJID", keep=["DSDECOD"], where=pl.col("DSDECOD") == "COMPLETED"
    ).to_frame()

    assert out["USUBJID"].to_list() == ["S1", "S2"]
    assert out["DSDECOD"].to_list() == ["COMPLETED", "COMPLETED"]


def test_adsl_merge_1_to_m_does_not_permit_a_repeat() -> None:
    """DATE-F16: validate="1:m" does not open the door to a repeated subject on ADSL."""
    with pytest.raises(DerivationError, match=r"the right frame has more than one row"):
        _ADSL.adam.adsl.merge(_DS_F16, on="USUBJID", keep=["DSDECOD"], validate="1:m").to_frame()


def test_adsl_semi_merge_and_generic_merge_keep_their_rule() -> None:
    """DATE-F16: a semi join adds no record; the generic merge still permits one-to-many."""
    semi = _ADSL.adam.adsl.merge(_DS_F16, on="USUBJID", how="semi").to_frame()
    assert semi["USUBJID"].to_list() == ["S1", "S2"]

    generic = _ADSL.adam.merge(_DS_F16, on="USUBJID", keep=["DSDECOD"]).to_frame()
    assert generic["USUBJID"].to_list() == ["S1", "S1", "S2"]


# ── DATE-F17 ──────────────────────────────────────────────────────────────────

_PC_F17 = pl.from_repr("""
┌─────────┬─────────────────────┬────────────┬──────────────────┬─────────────────────┐
│ USUBJID ┆ EXSTDTM             ┆ PCDT       ┆ PCDTC            ┆ PCDTM               │
│ ---     ┆ ---                 ┆ ---        ┆ ---              ┆ ---                 │
│ str     ┆ datetime[μs]        ┆ date       ┆ str              ┆ datetime[μs]        │
╞═════════╪═════════════════════╪════════════╪══════════════════╪═════════════════════╡
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02       ┆ 2024-01-02 01:00:00 │
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02T01:00 ┆ 2024-01-02 01:00:00 │
└─────────┴─────────────────────┴────────────┴──────────────────┴─────────────────────┘
""")


@pytest.mark.parametrize("unit", ["hours", "minutes", "seconds"])
def test_sub_day_duration_from_a_date_column_is_null_with_a_warning(unit: str) -> None:
    """DATE-F17: a pl.Date column has no time, so a sub-day duration is null, not from midnight."""
    with pytest.warns(UserWarning, match=r"duration\('HRS'\): PCDT is a date with no time"):
        plan = _PC_F17.adam.duration("HRS", start="EXSTDTM", end="PCDT", unit=unit)

    out = plan.to_frame()
    assert out["HRS"].to_list() == [None, None]
    assert out["HRS"].dtype == pl.Float64


def test_sub_day_duration_from_a_date_start_is_null_too() -> None:
    """DATE-F17: the rule applies to start= as to end=, and to out="iso8601"."""
    with pytest.warns(UserWarning, match=r"PCDT is a date with no time"):
        out = _PC_F17.adam.duration(
            "ELTM", start="PCDT", end="PCDTM", unit="hours", out="iso8601"
        ).to_frame()

    assert out["ELTM"].to_list() == [None, None]


def test_date_time_columns_and_day_units_do_not_change() -> None:
    """DATE-F17: a date-time gives the hours, and a date in days gives the day count."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = (
            _PC_F17.adam.duration("HRS", start="EXSTDTM", end="PCDTM", unit="hours")
            .duration("DAYS", start="EXSTDTM", end="PCDT", unit="days", add_one=False)
            .to_frame()
        )

    assert out["HRS"].to_list() == [2.0, 2.0]
    assert out["DAYS"].to_list() == [1, 1]
