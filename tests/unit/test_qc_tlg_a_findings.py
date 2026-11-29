"""Tables and listings: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F01 to TLG-F08).
"""

from __future__ import annotations

import warnings

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import SchemaError
from fleet.tlg import (
    AEListingSpec,
    AEOverviewSpec,
    AESocPtSpec,
    Column,
    EGSummarySpec,
    GroupPool,
    LBAbnormalSpec,
    LBShiftSpec,
    OverallStat,
    Statistic,
    VSSummarySpec,
    apply_fmt_fn,
)
from fleet.tlg.render import ard_to_table_model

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


# ── TLG-F02 ───────────────────────────────────────────────────────────────────

_ADSL_F02 = pl.from_repr("""
┌─────────┬────────┬───────┬─────────────────────┐
│ USUBJID ┆ TRT01A ┆ DTHFL ┆ DTHCAT              │
│ ---     ┆ ---    ┆ ---   ┆ ---                 │
│ str     ┆ str    ┆ str   ┆ str                 │
╞═════════╪════════╪═══════╪═════════════════════╡
│ S01     ┆ A      ┆ Y     ┆ ADVERSE EVENT       │
│ S02     ┆ A      ┆ null  ┆ null                │
│ S03     ┆ A      ┆ null  ┆ null                │
│ S04     ┆ A      ┆ null  ┆ null                │
│ S05     ┆ B      ┆ Y     ┆ ADVERSE EVENT       │
│ S06     ┆ B      ┆ Y     ┆ PROGRESSIVE DISEASE │
│ S07     ┆ B      ┆ null  ┆ null                │
│ S08     ┆ B      ┆ null  ┆ null                │
└─────────┴────────┴───────┴─────────────────────┘
""")


def test_the_cause_of_death_cells_show_the_deaths_denominator() -> None:
    """TLG-F02: a cause cell prints n/N (%), with N the deaths of the arm."""
    ard = _ADSL_F02.tlg.ds.t_deaths()

    assert _stat(ard, "A", "ADVERSE EVENT", "N") == 1
    assert _stat(ard, "B", "ADVERSE EVENT", "N") == 2
    assert _stat(ard, "B", "PROGRESSIVE DISEASE", "N") == 2
    # The headline row keeps the population N of the column header.
    assert ard.filter(
        (pl.col("variable_level") == "Total Number of Deaths") & (pl.col("stat_name") == "N")
    ).is_empty()

    model = ard_to_table_model(ard)
    cells = {row.label: row.cells for row in model.rows}
    assert cells["Total Number of Deaths"] == {"A": "1 (25.0%)", "B": "2 (50.0%)"}
    assert cells["ADVERSE EVENT"] == {"A": "1/1 (100.0%)", "B": "1/2 (50.0%)"}
    assert cells["PROGRESSIVE DISEASE"] == {"A": "0/1", "B": "1/2 (50.0%)"}


# ── TLG-F03 ───────────────────────────────────────────────────────────────────

_ADSL_F03 = pl.from_repr("""
┌─────────┬────────┬─────┬─────┬──────────────┬───────────────┐
│ USUBJID ┆ TRT01A ┆ SEX ┆ AGE ┆ EOSSTT       ┆ DCSREAS       │
│ ---     ┆ ---    ┆ --- ┆ --- ┆ ---          ┆ ---           │
│ str     ┆ str    ┆ str ┆ i64 ┆ str          ┆ str           │
╞═════════╪════════╪═════╪═════╪══════════════╪═══════════════╡
│ S01     ┆ A      ┆ F   ┆ 34  ┆ COMPLETED    ┆ null          │
│ S02     ┆ A      ┆ M   ┆ 51  ┆ DISCONTINUED ┆ ADVERSE EVENT │
│ S03     ┆ B      ┆ F   ┆ 47  ┆ COMPLETED    ┆ null          │
└─────────┴────────┴─────┴─────┴──────────────┴───────────────┘
""")


@pytest.mark.parametrize(
    ("namespace", "template_id", "owner"),
    [("ds", "dmt01", "dm.t_summary"), ("ae", "mht01", "mh.t_summary")],
)
def test_a_template_id_of_another_namespace_raises(
    namespace: str, template_id: str, owner: str
) -> None:
    """TLG-F03: a shared method name (t_summary) does not make the id valid."""
    builder = getattr(_ADSL_F03.tlg, namespace)

    with pytest.raises(SchemaError, match=rf"{template_id}.*{owner}.*does\s+not belong"):
        builder.template(template_id)


def test_a_template_id_of_the_same_namespace_is_accepted() -> None:
    """TLG-F03: the id of the namespace still gives its table."""
    ard = _ADSL_F03.tlg.ds.template("dst01").to_ard()

    assert ard["context"].unique().to_list() == ["t_ds_disposition"]


# ── TLG-F04 ───────────────────────────────────────────────────────────────────

_ADVS_F04 = pl.from_repr("""
┌─────────┬──────┬─────────┬───────────────────────┬────────┬───────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ PARAM                 ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---  ┆ ---     ┆ ---                   ┆ ---    ┆ ---   │
│ str     ┆ str  ┆ str     ┆ str                   ┆ str    ┆ f64   │
╞═════════╪══════╪═════════╪═══════════════════════╪════════╪═══════╡
│ S01     ┆ A    ┆ DIABP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 80.0  │
│ S02     ┆ A    ┆ DIABP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 90.0  │
│ S01     ┆ A    ┆ SYSBP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 120.0 │
│ S02     ┆ A    ┆ SYSBP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 140.0 │
└─────────┴──────┴─────────┴───────────────────────┴────────┴───────┘
""")


def test_a_label_of_two_parameter_codes_raises() -> None:
    """TLG-F04: two PARAMCD with one PARAM must not merge into one block."""
    spec = VSSummarySpec(
        adsl_group_col="TRT01A",
        label_col="PARAM",
        statistics=[Statistic.N_SUBJECTS, Statistic.MEAN],
    )

    with pytest.raises(SchemaError, match="is the label of 2 PARAMCD values") as err:
        _ADVS_F04.tlg.vs.t_summary(adsl=_ADSL_AB, spec=spec)

    assert "'Blood Pressure (mmHg)'" in str(err.value)
    assert "['DIABP', 'SYSBP']" in str(err.value)


def test_one_label_for_each_parameter_code_is_accepted() -> None:
    """TLG-F04: a label for each code still replaces the code in the stub."""
    advs = _ADVS_F04.with_columns(
        PARAM=pl.when(pl.col("PARAMCD") == "DIABP")
        .then(pl.lit("Diastolic BP (mmHg)"))
        .otherwise(pl.lit("Systolic BP (mmHg)"))
    )
    spec = VSSummarySpec(
        adsl_group_col="TRT01A",
        label_col="PARAM",
        statistics=[Statistic.N_SUBJECTS, Statistic.MEAN],
    )

    ard = advs.tlg.vs.t_summary(adsl=_ADSL_AB, spec=spec)

    means = ard.filter((pl.col("stat_name") == "mean") & (pl.col("group1_level") == "A"))
    assert dict(zip(means["group2_level"], means["stat"])) == {
        "Diastolic BP (mmHg)": 85.0,
        "Systolic BP (mmHg)": 130.0,
    }


# ── TLG-F05 ───────────────────────────────────────────────────────────────────

_ADEG_F05 = pl.from_repr("""
┌─────────┬──────┬─────────┬────────┬───────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---  ┆ ---     ┆ ---    ┆ ---   │
│ str     ┆ str  ┆ str     ┆ str    ┆ f64   │
╞═════════╪══════╪═════════╪════════╪═══════╡
│ S01     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 410.0 │
│ S01     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 414.0 │
│ S01     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 418.0 │
│ S02     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 430.0 │
│ S02     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 434.0 │
└─────────┴──────┴─────────┴────────┴───────┘
""")


def test_n_pct_with_a_continuous_statistic_raises() -> None:
    """TLG-F05: 5 values of 2 subjects in an arm of 2 must not print 250.0%."""
    spec = EGSummarySpec(
        adsl_group_col="TRT01A",
        statistics=[Statistic.N_SUBJECTS, Statistic.N_PCT, Statistic.MEAN],
    )

    with pytest.raises(SchemaError, match="n_pct does not apply to rows with continuous"):
        _ADEG_F05.tlg.eg.t_summary(adsl=_ADSL_AB, spec=spec)


def test_n_pct_with_a_continuous_statistic_raises_on_a_header_row() -> None:
    """TLG-F05: a header row with its own statistics gets the same check."""
    spec = EGSummarySpec(
        adsl_group_col="TRT01A",
        statistics=[Statistic.N_SUBJECTS, Statistic.MEAN],
        header_rows=[OverallStat(label="Any value", statistics=[Statistic.N_PCT, Statistic.MEAN])],
    )

    with pytest.raises(SchemaError, match="n_pct does not apply to rows with continuous"):
        _ADEG_F05.tlg.eg.t_summary(adsl=_ADSL_AB, spec=spec)


def test_a_count_header_row_on_a_continuous_table_is_accepted() -> None:
    """TLG-F05: a header row of subject counts keeps its percentage of N."""
    spec = EGSummarySpec(
        adsl_group_col="TRT01A",
        statistics=[Statistic.N_SUBJECTS, Statistic.MEAN],
        header_rows=[
            OverallStat(label="Any value", statistics=[Statistic.N_SUBJECTS, Statistic.N_PCT])
        ],
    )

    ard = _ADEG_F05.tlg.eg.t_summary(adsl=_ADSL_AB, spec=spec)

    assert _stat(ard, "A", "Any value", "n") == 2
    assert _stat(ard, "A", "Any value", "pct") == 100.0
    assert _stat(ard, "A", "Week 2", "n") == 5
    assert _stat(ard, "A", "Week 2", "mean") == pytest.approx(421.2)


# ── TLG-F06 ───────────────────────────────────────────────────────────────────

_ADLB_F06 = pl.from_repr("""
┌─────────┬──────┬─────────┬──────────┬───────┬─────────┬────────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT   ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---      ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str      ┆ str   ┆ str     ┆ str    ┆ str    │
╞═════════╪══════╪═════════╪══════════╪═══════╪═════════╪════════╪════════╡
│ S01     ┆ A    ┆ ALT     ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S01     ┆ A    ┆ ALT     ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
│ S02     ┆ A    ┆ ALT     ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S02     ┆ A    ┆ ALT     ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ NORMAL │
│ S03     ┆ A    ┆ ALT     ┆ Week 2   ┆ null  ┆ Y       ┆ null   ┆ HIGH   │
└─────────┴──────┴─────────┴──────────┴───────┴─────────┴────────┴────────┘
""")
_ADSL_F06 = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
└─────────┴────────┘
""")


@pytest.mark.parametrize("no_baseline", [None, ""])
def test_a_subject_with_no_baseline_indicator_counts_in_a_missing_shift(
    no_baseline: str | None,
) -> None:
    """TLG-F06: a null or blank BNRIND gives a 'Missing to HIGH' cell."""
    adlb = _ADLB_F06.with_columns(
        BNRIND=pl.col("BNRIND").fill_null(pl.lit(no_baseline, dtype=pl.Utf8))
    )

    ard = adlb.tlg.lb.t_shift(adsl=_ADSL_F06, spec=LBShiftSpec(adsl_group_col="TRT01A"))

    cells = ard.filter(pl.col("variable") == "SHIFT")
    assert dict(zip(cells["variable_level"], cells["stat"])) == {
        "Missing to HIGH": 1,
        "NORMAL to HIGH": 1,
        "NORMAL to NORMAL": 1,
    }
    assert _stat(ard, "A", "ALT", "n") == 3


# ── TLG-F07 ───────────────────────────────────────────────────────────────────

_ADAE_F07 = pl.from_repr("""
┌─────────┬──────┬─────────┬────────┐
│ USUBJID ┆ TRTA ┆ AEDECOD ┆ AVAL   │
│ ---     ┆ ---  ┆ ---     ┆ ---    │
│ str     ┆ str  ┆ str     ┆ f64    │
╞═════════╪══════╪═════════╪════════╡
│ S01     ┆ A    ┆ X       ┆ 0.125  │
│ S02     ┆ A    ┆ X       ┆ 2.675  │
│ S03     ┆ A    ┆ X       ┆ 2.5    │
│ S04     ┆ A    ┆ X       ┆ -0.125 │
│ S05     ┆ A    ┆ X       ┆ null   │
└─────────┴──────┴─────────┴────────┘
""")


def test_a_listing_number_rounds_a_tie_half_away_from_zero() -> None:
    """TLG-F07: a listing prints 0.125 as 0.13, the value that a table prints."""
    spec = AEListingSpec(
        columns=[Column(field="USUBJID"), Column(field="AVAL", format="{:.2f}")],
        sort_by=["USUBJID"],
    )

    listing = _ADAE_F07.tlg.ae.l_listing(spec=spec)

    assert listing["AVAL"].to_list() == ["0.13", "2.68", "2.50", "-0.13", None]
    assert listing["AVAL"].to_list()[:4] == [
        apply_fmt_fn(v, "xx.xx") for v in _ADAE_F07["AVAL"].head(4)
    ]


# ── TLG-F08 ───────────────────────────────────────────────────────────────────

_ADAE_F08 = pl.from_repr("""
┌─────────┬──────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ str  ┆ str      │
╞═════════╪══════╪══════════╡
│ S01     ┆ A    ┆ HEADACHE │
│ S02     ┆ A    ┆ HEADACHE │
│ S03     ┆ A    ┆ HEADACHE │
└─────────┴──────┴──────────┘
""")
_SPEC_F08 = AEOverviewSpec(
    adsl_group_col="TRT01A",
    header_rows=[OverallStat(label="Subjects with at least one adverse event")],
    required_columns=["USUBJID", "TRTA"],
)


def test_a_subject_in_an_arm_that_is_not_its_adsl_arm_gives_one_warning() -> None:
    """TLG-F08: S03 is in arm B on ADSL and in arm A on ADAE; the table says so."""
    with pytest.warns(UserWarning, match="arm that is not their ADSL arm") as caught:
        ard = _ADAE_F08.tlg.ae.t_overview(adsl=_ADSL_AB, spec=_SPEC_F08)

    assert len(caught) == 1
    message = str(caught[0].message)
    assert message.startswith("1 subject(s) count in a TRTA arm")
    assert "['S03']" in message
    # Decision of 29 November 2026: the message says that the numbers are in doubt.
    assert "the counts and the percentages of these arms are probably wrong" in message
    # The table does not stop and the cells do not change: n = 3, N = 2.
    assert _stat(ard, "A", "Subjects with at least one adverse event", "n") == 3
    assert _stat(ard, "A", "Subjects with at least one adverse event", "pct") == 150.0


def test_matching_arms_give_no_warning() -> None:
    """TLG-F08: a subject in its ADSL arm gives a clean log."""
    adae = _ADAE_F08.with_columns(
        TRTA=pl.when(pl.col("USUBJID") == "S03").then(pl.lit("B")).otherwise(pl.col("TRTA"))
    )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        adae.tlg.ae.t_overview(adsl=_ADSL_AB, spec=_SPEC_F08)
