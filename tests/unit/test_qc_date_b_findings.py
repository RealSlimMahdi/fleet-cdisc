"""date() imputation and time: findings of the QC report of 9 November 2026.

Each test names its finding ID (DATE-F02, DATE-F05, DATE-F07, DATE-F09).
"""

from __future__ import annotations

import datetime as dt
import warnings

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)

# ── DATE-F02 ──────────────────────────────────────────────────────────────────

_AE_F02 = pl.from_repr("""
┌───────────────┬──────────┐
│ AESTDTC       ┆ TIME     │
│ ---           ┆ ---      │
│ str           ┆ time     │
╞═══════════════╪══════════╡
│ 2024-03-15    ┆ 08:15:00 │
│ 2024-03-15T10 ┆ 09:00:00 │
└───────────────┴──────────┘
""")


@pytest.mark.parametrize(
    ("impute_time", "first_time"),
    [("TIME", dt.time(8, 15)), ("12:34:56", dt.time(12, 34, 56))],
)
def test_impute_time_reads_a_column_that_starts_with_t_and_a_clock_literal(
    impute_time: str, first_time: dt.time
) -> None:
    """DATE-F02: a column named TIME is a column, not the clock text 'IME'."""
    out = _AE_F02.adam.date("ASTDTM", source="AESTDTC", impute_time=impute_time).to_frame()

    assert out["ASTDTM"].to_list() == [
        dt.datetime.combine(dt.date(2024, 3, 15), first_time),
        dt.datetime(2024, 3, 15, 10),
    ]
    assert out["ASTTMF"].to_list() == ["H", "M"]


# ── DATE-F05 ──────────────────────────────────────────────────────────────────


def test_mid_imputation_of_a_missing_month_gives_30_june() -> None:
    """DATE-F05: admiral derive_vars_dt(date_imputation = "mid") gives 30 June, not 15 June."""
    ae = pl.from_repr("""
┌────────────┐
│ AESTDTC    │
│ ---        │
│ str        │
╞════════════╡
│ 2024       │
│ 2024---15  │
│ 2024-03    │
│ 2024-03-20 │
└────────────┘
""")
    out = ae.adam.date("ASTDT", source="AESTDTC", impute="mid", highest="M").to_frame()

    assert out["ASTDT"].to_list() == [
        dt.date(2024, 6, 30),
        dt.date(2024, 6, 30),
        dt.date(2024, 3, 15),
        dt.date(2024, 3, 20),
    ]
    assert out["ASTDTF"].to_list() == ["M", "M", "D", None]


# ── DATE-F07 ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
def test_time_column_join_runs_once(namespace: str) -> None:
    """DATE-F07: the joined text runs once, so one bad time gives one warning, not 81."""
    ex = pl.from_repr("""
┌────────────┬────────┐
│ EXSTDTC    ┆ EXSTTM │
│ ---        ┆ ---    │
│ str        ┆ str    │
╞════════════╪════════╡
│ 2024-03-15 ┆ 08:15  │
│ 2024-03-16 ┆ 0815   │
└────────────┴────────┘
""")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        out = getattr(ex, namespace).date("ASTDTM", source="EXSTDTC", time="EXSTTM").to_frame()

    assert len(caught) == 1
    assert "EXSTTM" in str(caught[0].message)
    assert out.columns == ["EXSTDTC", "EXSTTM", "ASTDTM", "ASTDTF", "ASTTMF"]
    assert out["ASTDTM"].to_list() == [dt.datetime(2024, 3, 15, 8, 15), dt.datetime(2024, 3, 16)]


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
def test_time_column_join_warns_once_for_an_unreadable_date(namespace: str) -> None:
    """#216: with time=, a bad date gives the same one warning as without time=, not none."""
    ae = pl.from_repr("""
┌─────────┬─────────┐
│ ae_date ┆ ae_time │
│ ---     ┆ ---     │
│ str     ┆ str     │
╞═════════╪═════════╡
│ 2014-02 ┆ 08:30   │
│ UNK     ┆ null    │
└─────────┴─────────┘
""")
    texts = []
    for time in (None, "ae_time"):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            out = getattr(ae, namespace).date("ASTDTM", source="ae_date", time=time).to_frame()
        assert len(caught) == 1
        assert out["ASTDTM"][1] is None
        texts.append(str(caught[0].message))

    expected = (
        "date('ASTDTM'): 1 value(s) of ae_date are not ISO 8601, so ASTDTM is null for them. "
        "Values: ['UNK']"
    )
    assert texts == [expected, expected]


# ── DATE-F09 ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("namespace", ["adam", "sdtm"])
def test_a_literal_time_is_an_imputed_time(namespace: str) -> None:
    """DATE-F09: time="23:59:59" on a date with no time gives TMF H, not null."""
    ae = pl.from_repr("""
┌──────────────────┐
│ AEENDTC          │
│ ---              │
│ str              │
╞══════════════════╡
│ 2024-03-15       │
│ 2024-03-16T10:30 │
│ null             │
└──────────────────┘
""")
    ns = getattr(ae, namespace)
    out = ns.date("AENDTM", source="AEENDTC", time="23:59:59").to_frame()

    assert out["AENDTM"].to_list() == [
        dt.datetime(2024, 3, 15, 23, 59, 59),
        dt.datetime(2024, 3, 16, 10, 30),
        None,
    ]
    assert out["AENTMF"].to_list() == ["H", "S", None]
