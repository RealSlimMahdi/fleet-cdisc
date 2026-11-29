"""Tables and listings: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F09 to TLG-F15).
"""

from __future__ import annotations

import logging
import warnings

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import SchemaError
from fleet.tlg import (
    AEOverviewSpec,
    AESeveritySpec,
    AESocPtSpec,
    GroupPool,
    LBShiftSpec,
    OverallStat,
)
from fleet.tlg.render import ard_to_table_model


def _row_labels(ard: pl.DataFrame) -> list[str]:
    """Return the row labels of the rendered table, top to bottom."""
    return [row.label for row in ard_to_table_model(ard).rows]


# ── TLG-F09 ───────────────────────────────────────────────────────────────────

_ADSL_F09 = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
│ S04     ┆ A      │
└─────────┴────────┘
""")

_ADAE_F09 = pl.from_repr("""
┌─────────┬──────┬──────────┬──────────────────┬────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AESEV            ┆ SEVKEY │
│ ---     ┆ ---  ┆ ---      ┆ ---              ┆ ---    │
│ str     ┆ str  ┆ str      ┆ str              ┆ i64    │
╞═════════╪══════╪══════════╪══════════════════╪════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ Mild             ┆ 4      │
│ S02     ┆ A    ┆ NERVOUS  ┆ Moderate         ┆ 3      │
│ S03     ┆ A    ┆ NERVOUS  ┆ Severe           ┆ 2      │
│ S04     ┆ A    ┆ NERVOUS  ┆ Life-threatening ┆ 1      │
│ S04     ┆ A    ┆ NERVOUS  ┆ Mild             ┆ 4      │
└─────────┴──────┴──────────┴──────────────────┴────────┘
""")

_ORDER_F09 = ["Mild", "Moderate", "Severe", "Life-threatening"]


def test_worst_case_rows_print_in_the_order_of_the_spec() -> None:
    """TLG-F09: the intensity rows follow severity_order, not the text order."""
    spec = AESeveritySpec(adsl_group_col="TRT01A", severity_order=_ORDER_F09)

    ard = _ADAE_F09.tlg.ae.t_severity(adsl=_ADSL_F09, spec=spec)

    assert _row_labels(ard) == ["NERVOUS", *_ORDER_F09]
    counts = ard.filter((pl.col("variable") == "AESEV") & (pl.col("stat_name") == "n"))
    assert counts["stat"].to_list() == [1, 1, 1, 1]


def test_worst_case_rows_keep_an_explicit_order_column() -> None:
    """TLG-F09: Row.order_by on the ranked field still gives the row order."""
    spec = AESeveritySpec(adsl_group_col="TRT01A", severity_order=_ORDER_F09)
    spec.rows[-1].order_by = "SEVKEY"

    ard = _ADAE_F09.tlg.ae.t_severity(adsl=_ADSL_F09, spec=spec)

    assert _row_labels(ard) == ["NERVOUS", *reversed(_ORDER_F09)]


# ── TLG-F10 ───────────────────────────────────────────────────────────────────

_ADSL_F10 = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
└─────────┴────────┘
""")

_ADLB_F10 = pl.from_repr("""
┌─────────┬──────┬─────────┬──────────┬───────┬─────────┬────────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT   ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---      ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str      ┆ str   ┆ str     ┆ str    ┆ str    │
╞═════════╪══════╪═════════╪══════════╪═══════╪═════════╪════════╪════════╡
│ S01     ┆ A    ┆ GLUC    ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S01     ┆ A    ┆ GLUC    ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ LOW    │
│ S01     ┆ A    ┆ GLUC    ┆ Week 4   ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
│ S02     ┆ A    ┆ GLUC    ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S02     ┆ A    ┆ GLUC    ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ LOW    │
└─────────┴──────┴─────────┴──────────┴───────┴─────────┴────────┴────────┘
""")


def test_shift_table_warns_when_a_subject_has_a_low_and_a_high_value() -> None:
    """TLG-F10: one warning counts the subjects whose low value is in no cell."""
    with pytest.warns(UserWarning, match=r"1 subject-parameter pair\(s\) have a low and a high"):
        ard = _ADLB_F10.tlg.lb.t_shift(adsl=_ADSL_F10, spec=LBShiftSpec(adsl_group_col="TRT01A"))

    cells = ard.filter(pl.col("variable") == "SHIFT")
    assert dict(zip(cells["variable_level"], cells["stat"])) == {
        "NORMAL to HIGH": 1,
        "NORMAL to LOW": 1,
    }


def test_shift_table_gives_no_warning_for_one_direction() -> None:
    """TLG-F10: a subject with low values only gives no warning."""
    one_direction = _ADLB_F10.filter(pl.col("ANRIND") != "HIGH")

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        one_direction.tlg.lb.t_shift(adsl=_ADSL_F10, spec=LBShiftSpec(adsl_group_col="TRT01A"))


# ── TLG-F11 ───────────────────────────────────────────────────────────────────

_ADSL_F11 = pl.from_repr("""
┌─────────┬────────┬──────────────┬───────────────────────┐
│ USUBJID ┆ TRT01A ┆ EOSSTT       ┆ DCSREAS               │
│ ---     ┆ ---    ┆ ---          ┆ ---                   │
│ str     ┆ str    ┆ str          ┆ str                   │
╞═════════╪════════╪══════════════╪═══════════════════════╡
│ S01     ┆ A      ┆ COMPLETED    ┆ null                  │
│ S02     ┆ A      ┆ DISCONTINUED ┆ ADVERSE EVENT         │
│ S03     ┆ A      ┆ null         ┆ null                  │
│ S04     ┆ B      ┆ COMPLETED    ┆ null                  │
│ S05     ┆ B      ┆ DISCONTINUED ┆ WITHDRAWAL BY SUBJECT │
│ S06     ┆ B      ┆ DISCONTINUED ┆ ADVERSE EVENT         │
└─────────┴────────┴──────────────┴───────────────────────┘
""")


def test_default_disposition_table_has_a_heading_for_each_block() -> None:
    """TLG-F11: the status rows and the reason rows each have a heading."""
    model = ard_to_table_model(_ADSL_F11.tlg.ds.t_summary())

    assert [(row.indent, row.label) for row in model.rows] == [
        (0, "End of Study Status"),
        (1, "COMPLETED"),
        (1, "DISCONTINUED"),
        (1, "Missing"),
        (0, "Reason for Discontinuation"),
        (1, "ADVERSE EVENT"),
        (1, "WITHDRAWAL BY SUBJECT"),
    ]


# ── TLG-F12 ───────────────────────────────────────────────────────────────────

_ADLB_F12 = pl.from_repr("""
┌─────────┬──────┬─────────┬───────────┬─────────┬─────────┬──────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ PARAM     ┆ AVISIT  ┆ AVISITN ┆ AVAL ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---       ┆ ---     ┆ ---     ┆ ---  ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str       ┆ str     ┆ i64     ┆ f64  ┆ str    │
╞═════════╪══════╪═════════╪═══════════╪═════════╪═════════╪══════╪════════╡
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 24 ┆ 24      ┆ 64.0 ┆ HIGH   │
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 2  ┆ 2       ┆ 61.0 ┆ HIGH   │
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 12 ┆ 12      ┆ 88.0 ┆ HIGH   │
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 4  ┆ 4       ┆ 75.0 ┆ HIGH   │
└─────────┴──────┴─────────┴───────────┴─────────┴─────────┴──────┴────────┘
""")


def test_default_lab_listing_sorts_the_visits_by_avisitn() -> None:
    """TLG-F12: Week 2 is before Week 12 when the dataset has AVISITN."""
    listing = _ADLB_F12.tlg.lb.l_listing()

    assert listing["Analysis Visit"].to_list() == ["Week 2", "Week 4", "Week 12", "Week 24"]
    assert listing["Result"].to_list() == [61.0, 75.0, 88.0, 64.0]


def test_default_lab_listing_sorts_by_avisit_text_without_avisitn() -> None:
    """TLG-F12: a dataset with no AVISITN keeps the sort by the AVISIT text."""
    listing = _ADLB_F12.drop("AVISITN").tlg.lb.l_listing()

    assert listing["Analysis Visit"].to_list() == ["Week 12", "Week 2", "Week 24", "Week 4"]


# ── TLG-F13 ───────────────────────────────────────────────────────────────────

_ADSL_F13 = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
└─────────┴────────┘
""")

_ADAE_F13 = pl.from_repr("""
┌─────────┬──────┬──────────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      ┆ ---      │
│ str     ┆ str  ┆ str      ┆ str      │
╞═════════╪══════╪══════════╪══════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE │
│ S02     ┆ A    ┆ null     ┆ null     │
└─────────┴──────┴──────────┴──────────┘
""")

_ROWS_F13 = [
    (0, "NERVOUS"),
    (1, "HEADACHE"),
    (0, "No Coding Available"),
    (1, "No Coding Available"),
]


@pytest.mark.parametrize("blank", ["", "   ", None])
def test_blank_coding_term_counts_as_no_coding_available(blank: str | None) -> None:
    """TLG-F13: a blank SOC and PT give the same table as a null SOC and PT."""
    adae = _ADAE_F13.with_columns(
        pl.col("AEBODSYS", "AEDECOD").fill_null(pl.lit(blank, dtype=pl.String))
    )

    ard = adae.tlg.ae.t_soc_pt(adsl=_ADSL_F13, spec=AESocPtSpec(adsl_group_col="TRT01A"))

    model = ard_to_table_model(ard)
    assert [(row.indent, row.label) for row in model.rows] == _ROWS_F13
    uncoded = ard.filter(pl.col("variable_level") == "No Coding Available")
    assert uncoded.filter(pl.col("stat_name") == "n")["stat"].to_list() == [1, 1]


def test_enum_coding_column_keeps_its_order_and_counts_a_null_term() -> None:
    """TLG-F13: an Enum SOC keeps its category order; the uncoded row is last."""
    adae = pl.concat(
        [_ADAE_F13, _ADAE_F13.head(1).with_columns(AEBODSYS=pl.lit("CARDIAC"))]
    ).with_columns(pl.col("AEBODSYS").cast(pl.Enum(["NERVOUS", "CARDIAC"])))

    ard = adae.tlg.ae.t_soc_pt(adsl=_ADSL_F13, spec=AESocPtSpec(adsl_group_col="TRT01A"))

    model = ard_to_table_model(ard)
    assert [row.label for row in model.rows if row.indent == 0] == [
        "NERVOUS",
        "CARDIAC",
        "No Coding Available",
    ]


# ── TLG-F14 ───────────────────────────────────────────────────────────────────

_ADSL_F14 = pl.from_repr("""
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

_ADAE_F14 = pl.from_repr("""
┌─────────┬──────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ str  ┆ str      │
╞═════════╪══════╪══════════╡
│ S01     ┆ A    ┆ HEADACHE │
│ S03     ┆ B    ┆ HEADACHE │
└─────────┴──────┴──────────┘
""")


def _overview_spec(**fields: object) -> AEOverviewSpec:
    """Return an overview spec with one header row and the given fields."""
    return AEOverviewSpec(
        adsl_group_col="TRT01A",
        header_rows=[OverallStat(label="Subjects with at least one adverse event")],
        required_columns=["USUBJID", "TRTA"],
        **fields,
    )


def test_pool_label_equal_to_an_arm_raises() -> None:
    """TLG-F14: a pool named as arm B does not replace the column of arm B."""
    spec = _overview_spec(pools=[GroupPool(label="B", arms=["A", "B"])])

    with pytest.raises(SchemaError, match="Pool label 'B' is also an arm of TRT01A in adsl"):
        _ADAE_F14.tlg.ae.t_overview(adsl=_ADSL_F14, spec=spec)


def test_pool_label_used_by_two_pools_raises() -> None:
    """TLG-F14: two pools with one label raise."""
    spec = _overview_spec(
        pools=[GroupPool(label="Total", arms="*"), GroupPool(label="Total", arms=["A"])]
    )

    with pytest.raises(SchemaError, match="Pool label 'Total' is used by two pools"):
        _ADAE_F14.tlg.ae.t_overview(adsl=_ADSL_F14, spec=spec)


def test_pool_with_its_own_label_gets_its_own_column() -> None:
    """TLG-F14: a pool named Total keeps the two arm columns and adds one."""
    spec = _overview_spec(pools=[GroupPool(label="Total", arms=["A", "B"])])

    ard = _ADAE_F14.tlg.ae.t_overview(adsl=_ADSL_F14, spec=spec)

    big_n = ard.filter(pl.col("stat_name") == "N")
    assert dict(zip(big_n["group1_level"], big_n["stat"])) == {"A": 2, "B": 2, "Total": 4}


# ── TLG-F15 ───────────────────────────────────────────────────────────────────

_ADSL_F15 = pl.from_repr("""
┌─────────┬────────────────┬───────┐
│ USUBJID ┆ TRT01A         ┆ SAFFL │
│ ---     ┆ ---            ┆ ---   │
│ str     ┆ str            ┆ str   │
╞═════════╪════════════════╪═══════╡
│ S01     ┆ A              ┆ Y     │
│ S02     ┆ A              ┆ Y     │
│ S03     ┆ B              ┆ Y     │
│ S04     ┆ B              ┆ Y     │
│ S05     ┆ Screen Failure ┆ N     │
│ S06     ┆ Screen Failure ┆ N     │
└─────────┴────────────────┴───────┘
""")

_SAFETY_F15 = 'pl.col("SAFFL") == "Y"'


def _big_n(ard: pl.DataFrame) -> dict[str, int]:
    """Return the big N of each column, in column order."""
    rows = ard.filter(pl.col("stat_name") == "N")
    return dict(zip(rows["group1_level"], rows["stat"]))


def test_arm_emptied_by_the_population_filter_has_no_column(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """TLG-F15: the screen-failure arm is not a column of a safety table."""
    spec = _overview_spec(adsl_filter=_SAFETY_F15)

    with caplog.at_level(logging.INFO, logger="fleet"):
        ard = _ADAE_F14.tlg.ae.t_overview(adsl=_ADSL_F15, spec=spec)

    assert _big_n(ard) == {"A": 2, "B": 2}
    assert ard["group1_level"].unique().sort().to_list() == ["A", "B"]
    assert "['Screen Failure'] of TRT01A have no subject in the population" in caplog.text


def test_arm_emptied_by_the_population_filter_stays_when_column_order_names_it() -> None:
    """TLG-F15: column_order asks for the empty arm, so it keeps N=0."""
    spec = _overview_spec(adsl_filter=_SAFETY_F15, column_order=["A", "B", "Screen Failure"])

    ard = _ADAE_F14.tlg.ae.t_overview(adsl=_ADSL_F15, spec=spec)

    assert _big_n(ard) == {"A": 2, "B": 2, "Screen Failure": 0}


def test_enum_arm_emptied_by_the_population_filter_keeps_its_column() -> None:
    """TLG-F15: an Enum category with no subject keeps its column (ADR-0049)."""
    arm = pl.Enum(["A", "B", "Screen Failure"])
    adsl = _ADSL_F15.with_columns(pl.col("TRT01A").cast(arm))

    ard = _ADAE_F14.tlg.ae.t_overview(adsl=adsl, spec=_overview_spec(adsl_filter=_SAFETY_F15))

    assert _big_n(ard) == {"A": 2, "B": 2, "Screen Failure": 0}
