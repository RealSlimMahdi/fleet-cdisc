"""Defects that the review of the QC fixes found (TA and DATE findings, part A).

Each test names the finding ID of the fix that it repairs.
"""

from __future__ import annotations

import datetime as dt
import warnings
from decimal import Decimal

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import DerivationError

# ── TA-F04 ────────────────────────────────────────────────────────────────────

_IS_F04 = pl.from_repr("""
┌─────────┬──────────┬────────┐
│ ISORRES ┆ ISSTRESN ┆ ISLLOQ │
│ ---     ┆ ---      ┆ ---    │
│ str     ┆ f64      ┆ f64    │
╞═════════╪══════════╪════════╡
│ >1:1280 ┆ null     ┆ 10.0   │
│ >1,280  ┆ null     ┆ 10.0   │
│ >1.28E3 ┆ null     ┆ 10.0   │
│ > 1280  ┆ null     ┆ 10.0   │
│ >=1280  ┆ null     ┆ 10.0   │
│ 1:<10   ┆ null     ┆ 10.0   │
└─────────┴──────────┴────────┘
""")


def test_ta_f04_aval_adis_reads_all_the_text_after_the_sign():
    """TA-F04: with no ULOQ column, the text after ``>`` must be one number.

    As admiralvaccine ``as.numeric(gsub("^.*?>", "", ISORRES))``: a titre
    ``>1:1280`` or ``>1,280`` is not a number and gives null, not AVAL 1.
    ``>=1280`` gives 1280, where admiralvaccine gives NA (ADR-0027).
    """
    out = _IS_F04.adam.vaccine.aval_adis("AVAL", uloq_col=None).to_frame()
    assert out["AVAL"].to_list() == [None, None, 1280.0, 1280.0, 1280.0, 5.0]


# ── DATE-F09 ──────────────────────────────────────────────────────────────────

_AE_F09 = pl.from_repr("""
┌─────────────────────┐
│ AEENDTC             │
│ ---                 │
│ str                 │
╞═════════════════════╡
│ 2024-03-15          │
│ 2024-03-16T10       │
│ 2024-03-16T10:30    │
│ 2024-03-16T10:30:15 │
└─────────────────────┘
""")


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
def test_date_f09_literal_time_keeps_the_flag_of_a_collected_hour(namespace):
    """DATE-F09: a literal ``time=`` gives ``H`` only where the source has no hour.

    ``2024-03-16T10`` has a collected hour, so the minutes and seconds are
    imputed and the flag is ``M`` (ADaMIG 1.3 section 3.3.3).
    """
    out = getattr(_AE_F09, namespace).date("AENDTM", source="AEENDTC", time="23:59:59").to_frame()
    assert out["AENDTM"].dt.to_string("%H:%M:%S").to_list() == [
        "23:59:59",
        "10:00:00",
        "10:30:00",
        "10:30:15",
    ]
    assert out["AENTMF"].to_list() == ["H", "M", "S", None]


# ── DATE-F14 (bounds) ─────────────────────────────────────────────────────────

_AE_F14 = pl.from_repr("""
┌─────────┬────────────┐
│ AESTDTC ┆ RFSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ 2024-01 ┆ 2024-01-10 │
│ 2024-01 ┆ 2024-01    │
│ 2024-01 ┆ x          │
│ 2024-01 ┆            │
│ 2024-01 ┆ null       │
└─────────┴────────────┘
""")


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
@pytest.mark.parametrize("bound", ["min_date", "max_date"])
def test_date_f14_partial_bound_gives_one_warning(namespace, bound):
    """DATE-F14: a bound value that is not a complete date gives one warning at collect."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        chain = getattr(_AE_F14, namespace).date("ASTDT", source="AESTDTC", **{bound: "RFSTDTC"})
        assert caught == []  # the chain is lazy: no message before collect
        out = chain.to_frame()
    messages = [str(w.message) for w in caught]
    assert len(messages) == 1
    assert f"date('ASTDT', {bound}=): 2 value(s) of RFSTDTC" in messages[0]
    assert "['2024-01', 'x']" in messages[0]
    first = dt.date(2024, 1, 10) if bound == "min_date" else dt.date(2024, 1, 1)
    assert out["ASTDT"].to_list() == [first] + [dt.date(2024, 1, 1)] * 4


def test_date_f14_blank_or_null_bound_gives_no_warning():
    """DATE-F14: a blank or null bound, and a ``pl.Date`` bound, give no warning."""
    frame = _AE_F14.filter(pl.col("RFSTDTC").fill_null("").is_in(["2024-01-10", "", " "]))
    assert frame.height == 3
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        frame.adam.date("ASTDT", source="AESTDTC", min_date="RFSTDTC").to_frame()
        frame.with_columns(pl.col("RFSTDTC").str.to_date(strict=False)).adam.date(
            "ASTDT", source="AESTDTC", min_date="RFSTDTC"
        ).to_frame()


# ── TA-F02, TA-F05 ────────────────────────────────────────────────────────────


def test_ta_f02_logmar_to_etdrs_is_exact_for_two_decimals():
    """TA-F02, TA-F05: each logMAR from -0.30 to 1.70 gives the exact letter score.

    The expected value is ``85 - 50 * logMAR`` in decimal arithmetic.  No
    result is rounded: a logMAR with three decimals keeps its decimals.
    """
    logmar = [Decimal(n) / 100 for n in range(-30, 171)]
    frame = pl.DataFrame({"LOGMAR": [float(x) for x in logmar]})
    out = frame.adam.ophtha.logmar_to_etdrs("ETDRS", source="LOGMAR").to_frame()
    assert out["ETDRS"].to_list() == [float(85 - 50 * x) for x in logmar]

    fine = pl.DataFrame({"LOGMAR": [0.123, None]})
    out = fine.adam.ophtha.logmar_to_etdrs("ETDRS", source="LOGMAR").to_frame()
    assert out["ETDRS"].to_list() == [pytest.approx(78.85, abs=1e-12), None]


def test_ta_f02_bcva_criterion_on_a_small_letter_score():
    """TA-F02, TA-F05: logMAR 1.60 is 5 letters and 1.62 is 4, so ">= 5" and ">= 4" give Y."""
    frame = pl.from_repr("""
    ┌────────┐
    │ LOGMAR │
    │ ---    │
    │ f64    │
    ╞════════╡
    │ 1.6    │
    │ 1.62   │
    └────────┘
    """)
    out = (
        frame.adam.ophtha.logmar_to_etdrs("ETDRS", source="LOGMAR")
        .bcva_criterion("CRIT5FL", value_col="ETDRS", threshold=5)
        .bcva_criterion("CRIT4FL", value_col="ETDRS", threshold=4)
        .to_frame()
    )
    assert out["ETDRS"].to_list() == [5.0, 4.0]
    assert out["CRIT5FL"].to_list() == ["Y", None]
    assert out["CRIT4FL"].to_list() == ["Y", "Y"]


# ── TA-F06 ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("dtype", [pl.Float64, pl.Int64])
@pytest.mark.parametrize("responses", [[1.0, 2.0], [1, 2]])
def test_ta_f06_numeric_source_with_numeric_responses(dtype, responses):
    """TA-F06: a numeric AVAL with numeric ``responses=`` gives the flag, not an error.

    AVAL 3 (SD) is a known code of ``aval_resp``, so its flag is null.
    """
    adrs = pl.from_repr("""
    ┌─────────┬──────┐
    │ USUBJID ┆ AVAL │
    │ ---     ┆ ---  │
    │ str     ┆ f64  │
    ╞═════════╪══════╡
    │ S1      ┆ 1.0  │
    │ S2      ┆ 2.0  │
    │ S3      ┆ 3.0  │
    │ S4      ┆ null │
    └─────────┴──────┘
    """).with_columns(pl.col("AVAL").cast(dtype))
    out = adrs.adam.onco.tumor_response_flag("RSPFL", source="AVAL", responses=responses)
    assert out.to_frame()["RSPFL"].to_list() == ["Y", "Y", None, None]


def test_ta_f06_unknown_value_still_raises():
    """TA-F06: an unknown number, and a number against response text, raise."""
    adrs = pl.from_repr("""
    ┌──────┬───────┐
    │ AVAL ┆ AVALC │
    │ ---  ┆ ---   │
    │ f64  ┆ str   │
    ╞══════╪═══════╡
    │ 1.0  ┆ CR    │
    │ 9.0  ┆ pr    │
    └──────┴───────┘
    """)
    with pytest.raises(DerivationError, match=r"unknown response values \[9\.0\]"):
        adrs.adam.onco.tumor_response_flag("RSPFL", source="AVAL", responses=[1, 2])
    with pytest.raises(DerivationError, match=r"unknown response values \['1\.0', '9\.0'\]"):
        adrs.adam.onco.tumor_response_flag("RSPFL", source="AVAL")
    with pytest.raises(DerivationError, match=r"unknown response values \['pr'\]"):
        adrs.adam.onco.tumor_response_flag("RSPFL", source="AVALC")


# ── DATE-F02 ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
@pytest.mark.parametrize(
    ("literal", "clock"),
    [("T12:00:00", "12:00:00"), ("T12:34", "12:34:00"), ("12:34", "12:34:00")],
)
def test_date_f02_impute_time_literal_with_t(namespace, literal, clock):
    """DATE-F02: ``impute_time="T12:00:00"`` is a literal, not a column name."""
    ae = pl.from_repr("""
    ┌────────────┐
    │ AESTDTC    │
    │ ---        │
    │ str        │
    ╞════════════╡
    │ 2024-03-15 │
    └────────────┘
    """)
    out = getattr(ae, namespace).date("ASTDTM", source="AESTDTC", impute_time=literal).to_frame()
    assert out["ASTDTM"].dt.to_string("%H:%M:%S").to_list() == [clock]
    assert out["ASTTMF"].to_list() == ["H"]


def test_date_f02_column_that_starts_with_t_stays_a_column():
    """DATE-F02: ``TIME`` and ``TRTSTM`` are read as columns; a wrong clock literal raises."""
    ae = pl.DataFrame(
        {
            "AESTDTC": ["2024-03-15"],
            "TIME": [dt.time(8, 15)],
            "TRTSTM": [dt.time(9, 30, 15)],
        }
    )
    for column, clock in (("TIME", "08:15:00"), ("TRTSTM", "09:30:15")):
        out = ae.adam.date("ASTDTM", source="AESTDTC", impute_time=column).to_frame()
        assert out["ASTDTM"].dt.to_string("%H:%M:%S").to_list() == [clock]
    with pytest.raises(DerivationError, match="T12:00:99.*not a clock time"):
        ae.adam.date("ASTDTM", source="AESTDTC", impute_time="T12:00:99")
    with pytest.raises(DerivationError, match="'T1' not found"):
        ae.adam.date("ASTDTM", source="AESTDTC", impute_time="T1")


# ── DATE-F14 (merge_adsl) ─────────────────────────────────────────────────────


@pytest.mark.parametrize(("by", "where"), [(["NOPE"], "the pipeline"), (["AETERM"], "ADSL")])
def test_date_f14_merge_adsl_names_a_wrong_by_with_keep(by, where):
    """DATE-F14: ``merge_adsl(keep=..., by=...)`` with a wrong key gives the Fleet error."""
    adsl = pl.from_repr("""
    ┌─────────┬─────┐
    │ USUBJID ┆ AGE │
    │ ---     ┆ --- │
    │ str     ┆ i64 │
    ╞═════════╪═════╡
    │ S1      ┆ 30  │
    └─────────┴─────┘
    """)
    ae = pl.from_repr("""
    ┌─────────┬────────┐
    │ USUBJID ┆ AETERM │
    │ ---     ┆ ---    │
    │ str     ┆ str    │
    ╞═════════╪════════╡
    │ S1      ┆ NAUSEA │
    └─────────┴────────┘
    """)
    with pytest.raises(DerivationError, match=rf"merge_adsl\(by=\.\.\.\).*not found in {where}"):
        ae.adam.merge_adsl(adsl, keep=["AGE"], by=by)
    assert ae.adam.merge_adsl(adsl, keep=["AGE"]).to_frame().columns == [
        "USUBJID",
        "AETERM",
        "AGE",
    ]


# ── DATE-F11 ──────────────────────────────────────────────────────────────────

_DM_F11 = pl.from_repr("""
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S2      │
└─────────┘
""")

_EX_F11 = pl.from_repr("""
┌─────────┬────────────┬─────────────────────┬───────┐
│ USUBJID ┆ EXSTDT     ┆ EXSTDTM             ┆ EXFL  │
│ ---     ┆ ---        ┆ ---                 ┆ ---   │
│ str     ┆ date       ┆ datetime[ms]        ┆ bool  │
╞═════════╪════════════╪═════════════════════╪═══════╡
│ S1      ┆ 2024-01-05 ┆ 2024-01-05 10:30:00 ┆ true  │
│ S1      ┆ 2024-01-02 ┆ 2024-01-02 08:00:01 ┆ false │
└─────────┴────────────┴─────────────────────┴───────┘
""")


@pytest.mark.parametrize(
    ("verb", "date_col", "expected"),
    [
        ("first_date", "EXSTDT", "2024-01-02"),
        ("last_date", "EXSTDT", "2024-01-05"),
        ("first_date", "EXSTDTM", "2024-01-02T08:00:01"),
        ("last_date", "EXSTDTM", "2024-01-05T10:30:00"),
    ],
)
def test_date_f11_dtc_target_from_a_date_column_is_iso_text(verb, date_col, expected):
    """DATE-F11: a ``pl.Date`` or ``pl.Datetime`` column gives ISO 8601 text for ``*DTC``."""
    adsl = getattr(_DM_F11.adam.adsl, verb)("RFXSTDTC", from_dataset=_EX_F11, date_col=date_col)
    out = adsl.to_frame()
    assert out.schema["RFXSTDTC"] == pl.String
    assert out["RFXSTDTC"].to_list() == [expected, None]


@pytest.mark.parametrize("target", ["TRTSDT", "TRTSDTM", "RFXSTDTC"])
def test_date_f11_boolean_date_column_raises(target):
    """DATE-F11: a column that is not text, a date or a date-time raises."""
    with pytest.raises(DerivationError, match="EXFL is Boolean, which is not a date"):
        _DM_F11.adam.adsl.first_date(target, from_dataset=_EX_F11, date_col="EXFL")


def test_date_f11_dtm_target_is_microseconds():
    """DATE-F11: a ``Datetime("ms")`` column gives ``Datetime("us")`` for ``*DTM``."""
    out = _DM_F11.adam.adsl.first_date(
        "TRTSDTM", from_dataset=_EX_F11, date_col="EXSTDTM"
    ).to_frame()
    assert out.schema["TRTSDTM"] == pl.Datetime("us")
    assert out["TRTSDTM"].to_list() == [dt.datetime(2024, 1, 2, 8, 0, 1), None]
