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


# ── DATE-F14 ──────────────────────────────────────────────────────────────────

_EX_F14 = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ EXENDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-10 │
│ S1      ┆ 2024-01-12 │
└─────────┴────────────┘
""")

_AE_F14 = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ ASTDT      │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-12 │
│ S2      ┆ 2024-01-20 │
└─────────┴────────────┘
""")

_ADSL_F14 = pl.from_repr("""
┌─────────┬─────┬────────────┐
│ USUBJID ┆ AGE ┆ TRTSDT     │
│ ---     ┆ --- ┆ ---        │
│ str     ┆ i64 ┆ date       │
╞═════════╪═════╪════════════╡
│ S1      ┆ 30  ┆ 2024-01-10 │
│ S2      ┆ 40  ┆ 2024-01-15 │
└─────────┴─────┴────────────┘
""")

_ADSL_NUM_KEY = pl.from_repr("""
┌─────────┬─────┬────────────┐
│ USUBJID ┆ AGE ┆ TRTSDT     │
│ ---     ┆ --- ┆ ---        │
│ i64     ┆ i64 ┆ date       │
╞═════════╪═════╪════════════╡
│ 1       ┆ 30  ┆ 2024-01-10 │
│ 2       ┆ 40  ┆ 2024-01-15 │
└─────────┴─────┴────────────┘
""")


def test_date_agg_names_a_wrong_impute_value() -> None:
    """DATE-F14: impute='lst' is a typing error, not a column name."""
    with pytest.raises(DerivationError, match=r"last_date\('TRTEDT'\).*'lst'.*'last'"):
        _DM.adam.adsl.last_date("TRTEDT", from_dataset=_EX_F14, date_col="EXENDTC", impute="lst")


def test_date_agg_and_count_events_accept_a_list_of_frames() -> None:
    """DATE-F14: from_dataset=[ex] is read as the frames stacked, as the message says."""
    out = (
        _DM.adam.adsl.last_date("TRTEDT", from_dataset=[_EX_F14], date_col="EXENDTC")
        .count_events("NEX", from_dataset=[_EX_F14, _EX_F14])
        .to_frame()
    )

    assert out["TRTEDT"].to_list() == [dt.date(2024, 1, 12), None]
    assert out["NEX"].to_list() == [4, 0]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"where": pl.col("NOPE") > 0}, r"where=.*'NOPE'.*from_dataset"),
        ({"by": ["SUBJID"]}, r"'SUBJID' \(did you mean 'USUBJID'\?\)"),
    ],
)
def test_date_agg_names_a_wrong_column(kwargs: dict, message: str) -> None:
    """DATE-F14: a wrong where= or by= column gives a DerivationError, not a Polars error."""
    with pytest.raises(DerivationError, match=message):
        _DM.adam.adsl.first_date("TRTSDT", from_dataset=_EX_F14, date_col="EXENDTC", **kwargs)


def test_joins_name_a_key_of_two_types() -> None:
    """DATE-F14: a key of two types gives a DerivationError in each join verb."""
    ex_num = _EX_F14.with_columns(pl.lit(1, dtype=pl.Int64).alias("USUBJID"))
    calls = [
        lambda: _DM.adam.adsl.first_date("TRTSDT", from_dataset=ex_num, date_col="EXENDTC"),
        lambda: _DM.adam.adsl.count_events("NEX", from_dataset=ex_num),
        lambda: _AE_F14.adam.occds("ADAE").merge_adsl(_ADSL_NUM_KEY, keep=["AGE"]),
        lambda: _AE_F14.adam.occds("ADAE").pin("ADSL", _ADSL_NUM_KEY).join_adsl("AGE"),
        lambda: _AE_F14.adam.occds("ADAE").study_day("ASTDY", date_col="ASTDT", adsl=_ADSL_NUM_KEY),
    ]
    for call in calls:
        with pytest.raises(DerivationError, match=r"key 'USUBJID' is String .* Int64"):
            call().to_frame()


def test_merge_adsl_and_study_day_accept_a_lazyframe() -> None:
    """DATE-F14: an ADSL LazyFrame is collected, as merge and pin do."""
    out = (
        _AE_F14.adam.occds("ADAE")
        .merge_adsl(_ADSL_F14.lazy(), keep=["AGE"])
        .study_day("ASTDY", date_col="ASTDT", adsl=_ADSL_F14.lazy())
        .to_frame()
    )

    assert out["AGE"].to_list() == [30, 40]
    assert out["ASTDY"].to_list() == [3, 6]


def test_study_day_names_a_missing_column() -> None:
    """DATE-F14: a wrong date_col and a pinned ADSL with no TRTSDT name the column."""
    pinned = _AE_F14.adam.occds("ADAE").pin("ADSL", _ADSL_F14)
    with pytest.raises(DerivationError, match=r"'ASTDTX' \(did you mean 'ASTDT'\?\)"):
        pinned.study_day("ASTDY", date_col="ASTDTX").to_frame()

    no_trtsdt = _AE_F14.adam.occds("ADAE").pin("ADSL", _ADSL_F14.drop("TRTSDT"))
    with pytest.raises(DerivationError, match=r"'TRTSDT' not found in the pinned ADSL"):
        no_trtsdt.study_day("ASTDY", date_col="ASTDT").to_frame()


def test_flag_first_reads_a_text_by_as_one_name() -> None:
    """DATE-F14: by='USUBJID' is a list of one name, as order_by= reads it."""
    out = (
        _AE_F14.vstack(_AE_F14)
        .adam.occds("ADAE")
        .flag_first("AOCCFL", by="USUBJID", order_by="ASTDT")
        .to_frame()
    )

    assert out["AOCCFL"].to_list() == ["Y", "Y", None, None]


def test_date_reads_a_column_of_nulls_and_a_bound_with_a_time() -> None:
    """DATE-F14: an all-null source gives nulls; a min_date text with a time is read."""
    ae = pl.from_repr("""
┌─────────┬─────────┬──────────────────┐
│ USUBJID ┆ AESTDTC ┆ RFSTDTC          │
│ ---     ┆ ---     ┆ ---              │
│ str     ┆ null    ┆ str              │
╞═════════╪═════════╪══════════════════╡
│ S1      ┆ null    ┆ 2024-01-10T08:00 │
└─────────┴─────────┴──────────────────┘
""")
    out = ae.adam.date("ASTDT", source="AESTDTC").to_frame()
    assert out["ASTDT"].to_list() == [None]

    partial = ae.with_columns(pl.lit("2024-01").alias("AESTDTC"))
    out = partial.adam.date("ASTDT", source="AESTDTC", min_date="RFSTDTC").to_frame()
    assert out["ASTDT"].to_list() == [dt.date(2024, 1, 10)]
