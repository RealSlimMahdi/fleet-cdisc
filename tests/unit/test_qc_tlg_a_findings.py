"""Tables and listings: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F01 to TLG-F08).
"""

from __future__ import annotations

import warnings

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.tlg import AESocPtSpec, GroupPool, LBAbnormalSpec

_ADSL_AB = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ B      │
│ S04     ┆ B      │
└─────────┴────────┘
""")


def _stat(ard: pl.DataFrame, arm: str, level: str, stat_name: str) -> float | None:
    """Return one ARD statistic of an arm and a row level."""
    return ard.filter(
        (pl.col("group1_level") == arm)
        & (pl.col("variable_level") == level)
        & (pl.col("stat_name") == stat_name)
    )["stat"].item()


# ── TLG-F01 ───────────────────────────────────────────────────────────────────

_ADAE_F01 = pl.from_repr("""
┌─────────┬──────┬──────────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      ┆ ---      │
│ str     ┆ str  ┆ str      ┆ str      │
╞═════════╪══════╪══════════╪══════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE │
│ S02     ┆ null ┆ NERVOUS  ┆ HEADACHE │
│ S03     ┆ B    ┆ NERVOUS  ┆ HEADACHE │
└─────────┴──────┴──────────┴──────────┘
""")


def test_a_null_arm_on_an_analysis_record_gives_one_warning() -> None:
    """TLG-F01: a record with a null TRTA is in no column, and the log says so."""
    spec = AESocPtSpec(adsl_group_col="TRT01A", pools=[GroupPool(label="Total", arms="*")])

    with pytest.warns(UserWarning, match="TRTA is null for 1 record") as caught:
        ard = _ADAE_F01.tlg.ae.t_soc_pt(adsl=_ADSL_AB, spec=spec)

    assert len(caught) == 1
    assert "1 subject(s)" in str(caught[0].message)
    assert "['S02']" in str(caught[0].message)
    assert _stat(ard, "A", "HEADACHE", "n") == 1
    assert _stat(ard, "Total", "HEADACHE", "n") == 2


def test_a_dataset_filter_that_removes_the_null_arm_records_gives_no_warning() -> None:
    """TLG-F01: the warning looks at the records that count, after the filters."""
    spec = AESocPtSpec(adsl_group_col="TRT01A", dataset_filter='pl.col("TRTA").is_not_null()')

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _ADAE_F01.tlg.ae.t_soc_pt(adsl=_ADSL_AB, spec=spec)


def test_a_null_adsl_arm_is_named_once_on_an_adsl_table() -> None:
    """TLG-F01: a subject with a null ADSL arm gets the population warning only."""
    adsl = pl.from_repr("""
    ┌─────────┬────────┬─────┬─────┐
    │ USUBJID ┆ TRT01A ┆ SEX ┆ AGE │
    │ ---     ┆ ---    ┆ --- ┆ --- │
    │ str     ┆ str    ┆ str ┆ i64 │
    ╞═════════╪════════╪═════╪═════╡
    │ S01     ┆ A      ┆ F   ┆ 34  │
    │ S02     ┆ null   ┆ M   ┆ 51  │
    └─────────┴────────┴─────┴─────┘
    """)

    with pytest.warns(UserWarning) as caught:
        adsl.tlg.dm.t_summary(adsl=adsl)

    null_arm = [str(w.message) for w in caught if "is null for" in str(w.message)]
    assert len(null_arm) == 1
    assert "in the population" in null_arm[0]


def test_the_lab_abnormality_table_warns_on_a_null_arm() -> None:
    """TLG-F01: t_abnormal has its own loop and gives the same warning."""
    adlb = pl.from_repr("""
    ┌─────────┬──────┬─────────┬───────┬─────────┬────────┬────────┐
    │ USUBJID ┆ TRTA ┆ PARAMCD ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
    │ ---     ┆ ---  ┆ ---     ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
    │ str     ┆ str  ┆ str     ┆ str   ┆ str     ┆ str    ┆ str    │
    ╞═════════╪══════╪═════════╪═══════╪═════════╪════════╪════════╡
    │ S01     ┆ A    ┆ ALT     ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
    │ S02     ┆ null ┆ ALT     ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
    │ S03     ┆ B    ┆ ALT     ┆ null  ┆ Y       ┆ NORMAL ┆ NORMAL │
    └─────────┴──────┴─────────┴───────┴─────────┴────────┴────────┘
    """)

    with pytest.warns(UserWarning, match=r"TRTA is null for 1 record.*\['S02'\]"):
        adlb.tlg.lb.t_abnormal(adsl=_ADSL_AB, spec=LBAbnormalSpec(adsl_group_col="TRT01A"))
