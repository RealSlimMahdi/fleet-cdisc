"""TLG filters, row order and display: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F16 to TLG-F21).
"""

from __future__ import annotations

import re

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import SchemaError
from fleet.tlg import (
    AEOverviewSpec,
    AESocPtSpec,
    Frequency,
    GroupPool,
    LBAbnormalSpec,
    LBSummarySpec,
    OverallStat,
    Row,
    Statistic,
)
from fleet.tlg.render import ard_to_table_model, render_html, render_rtf

_ADSL = pl.from_repr("""
┌─────────┬────────┬───────┐
│ USUBJID ┆ TRT01A ┆ SAFFL │
│ ---     ┆ ---    ┆ ---   │
│ str     ┆ str    ┆ str   │
╞═════════╪════════╪═══════╡
│ S01     ┆ A      ┆ Y     │
└─────────┴────────┴───────┘
""")

_ADAE = pl.from_repr("""
┌─────────┬──────┬──────────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      ┆ ---      │
│ str     ┆ str  ┆ str      ┆ str      │
╞═════════╪══════╪══════════╪══════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE │
└─────────┴──────┴──────────┴──────────┘
""")


# ── TLG-F16 ───────────────────────────────────────────────────────────────────


def test_a_rendered_percentage_below_100_does_not_print_as_100() -> None:
    """TLG-F16: 2999 of 3000 subjects (99.97%) prints >99.9%; 3000 of 3000 prints 100.0%."""
    ids = [f"S{i:04d}" for i in range(3000)]
    adsl = pl.DataFrame({"USUBJID": ids * 2, "TRT01A": ["A"] * 3000 + ["B"] * 3000}).with_columns(
        pl.col("USUBJID") + pl.col("TRT01A")
    )
    adae = adsl.rename({"TRT01A": "TRTA"}).filter(pl.col("USUBJID") != "S2999A")
    spec = AEOverviewSpec(
        adsl_group_col="TRT01A",
        header_rows=[OverallStat(label="Any AE")],
        required_columns=["USUBJID", "TRTA"],
    )
    model = ard_to_table_model(adae.tlg.ae.t_overview(adsl=adsl, spec=spec))
    cells = {col.label: model.rows[0].cells[col.label] for col in model.columns}
    assert cells == {"A": "2999 (>99.9%)", "B": "3000 (100.0%)"}


# ── TLG-F17 ───────────────────────────────────────────────────────────────────

_ADSL_2_ARMS = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
│ S04     ┆ A      │
│ S05     ┆ B      │
│ S06     ┆ B      │
└─────────┴────────┘
""")

_ADAE_2_ARMS = pl.from_repr("""
┌─────────┬──────┬──────────┬──────────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD      │
│ ---     ┆ ---  ┆ ---      ┆ ---          │
│ str     ┆ str  ┆ str      ┆ str          │
╞═════════╪══════╪══════════╪══════════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE     │
│ S02     ┆ A    ┆ NERVOUS  ┆ HEADACHE     │
│ S03     ┆ A    ┆ NERVOUS  ┆ HEADACHE     │
│ S03     ┆ A    ┆ NERVOUS  ┆ DIZZINESS    │
│ S04     ┆ A    ┆ CARDIAC  ┆ PALPITATIONS │
│ S05     ┆ B    ┆ CARDIAC  ┆ ANGINA       │
│ S06     ┆ B    ┆ CARDIAC  ┆ ANGINA       │
│ S06     ┆ B    ┆ GASTRO   ┆ NAUSEA       │
└─────────┴──────┴──────────┴──────────────┘
""")


def _row_labels(ard: pl.DataFrame) -> list[str]:
    return [("  " * r.indent) + r.label for r in ard_to_table_model(ard).rows]


def test_soc_and_pt_rows_sort_by_descending_frequency_on_request() -> None:
    """TLG-F17: order_by="frequency" sorts SOC and PT by subject count over all arms."""
    spec = AESocPtSpec(
        adsl_group_col="TRT01A",
        rows=[
            Row(field="AEBODSYS", order_by="frequency"),
            Row(field="AEDECOD", order_by="frequency"),
        ],
    )
    ard = _ADAE_2_ARMS.tlg.ae.t_soc_pt(adsl=_ADSL_2_ARMS, spec=spec)
    # CARDIAC and NERVOUS have 3 subjects each (a tie, by name); GASTRO has 1.
    assert _row_labels(ard) == [
        "CARDIAC",
        "  ANGINA",
        "  PALPITATIONS",
        "NERVOUS",
        "  HEADACHE",
        "  DIZZINESS",
        "GASTRO",
        "  NAUSEA",
    ]
    assert AESocPtSpec.from_yaml(spec.to_yaml()).rows[0].order_by == "frequency"


def test_soc_and_pt_rows_sort_by_name_by_default() -> None:
    """TLG-F17: with no order_by the rows stay in name order (ADR-0049)."""
    ard = _ADAE_2_ARMS.tlg.ae.t_soc_pt(adsl=_ADSL_2_ARMS, spec=AESocPtSpec(adsl_group_col="TRT01A"))
    assert _row_labels(ard) == [
        "CARDIAC",
        "  ANGINA",
        "  PALPITATIONS",
        "GASTRO",
        "  NAUSEA",
        "NERVOUS",
        "  DIZZINESS",
        "  HEADACHE",
    ]


# ── #219: the frequency order on one column ───────────────────────────────────


def test_frequency_on_one_arm_sorts_soc_and_pt_and_breaks_ties_on_all_columns() -> None:
    """#219: SOC and PT sort on arm B; PT takes the SOC order; a tie sorts on all columns.

    Arm B: CARDIAC 2, GASTRO 1, NERVOUS 0.  In NERVOUS, HEADACHE and DIZZINESS
    both have 0 subjects in B; in all columns HEADACHE has 3 and DIZZINESS 1.
    """
    inline = AESocPtSpec(
        adsl_group_col="TRT01A",
        rows=[Row(field="AEBODSYS", order_by=Frequency(column="B")), Row(field="AEDECOD")],
    )
    from_yaml = AESocPtSpec.from_yaml(
        "adsl_group_col: TRT01A\n"
        "rows:\n"
        "  - {field: AEBODSYS, order_by: {frequency: B}}\n"
        "  - {field: AEDECOD}\n"
    )
    assert from_yaml.rows[0].order_by == Frequency(column="B")
    assert "order_by:\n    frequency: B" in inline.to_yaml()
    for spec in (inline, from_yaml):
        ard = _ADAE_2_ARMS.tlg.ae.t_soc_pt(adsl=_ADSL_2_ARMS, spec=spec)
        assert _row_labels(ard) == [
            "CARDIAC",
            "  ANGINA",
            "  PALPITATIONS",
            "GASTRO",
            "  NAUSEA",
            "NERVOUS",
            "  HEADACHE",
            "  DIZZINESS",
        ]


def test_frequency_on_a_pool_label_sorts_on_the_pool() -> None:
    """#219: Frequency(column="Total") counts the subjects of the pool named Total.

    Total: CARDIAC 3, NERVOUS 3 (a tie in all columns too, so by name), GASTRO 1.
    """
    spec = AESocPtSpec(
        adsl_group_col="TRT01A",
        rows=[Row(field="AEBODSYS", order_by=Frequency(column="Total")), Row(field="AEDECOD")],
        pools=[GroupPool(label="Total", arms="*")],
    )
    ard = _ADAE_2_ARMS.tlg.ae.t_soc_pt(adsl=_ADSL_2_ARMS, spec=spec)
    assert _row_labels(ard) == [
        "CARDIAC",
        "  ANGINA",
        "  PALPITATIONS",
        "NERVOUS",
        "  HEADACHE",
        "  DIZZINESS",
        "GASTRO",
        "  NAUSEA",
    ]


def test_frequency_on_a_label_that_is_not_a_column_raises() -> None:
    """#219: "Total" with no pool of that label is not a column of the table."""
    spec = AESocPtSpec(
        adsl_group_col="TRT01A",
        rows=[Row(field="AEBODSYS", order_by=Frequency(column="Total"))],
    )
    with pytest.raises(SchemaError, match=r"\['Total'\] are not columns of the table"):
        _ADAE_2_ARMS.tlg.ae.t_soc_pt(adsl=_ADSL_2_ARMS, spec=spec)


def test_rtf_and_html_count_cells_of_a_column_have_one_width() -> None:
    """TLG-F18: 113 (94.2%), 8 (6.7%) and 105 (87.5%) are padded so the numbers align."""
    ids = [f"S{i:03d}" for i in range(120)]
    adsl = pl.DataFrame({"USUBJID": ids, "TRT01A": ["A"] * 120})
    adae = pl.DataFrame(
        {
            "USUBJID": ids[:113],
            "TRTA": ["A"] * 113,
            "AEBODSYS": ["NERVOUS"] * 113,
            "AEDECOD": ["HEADACHE"] * 105 + ["DIZZINESS"] * 8,
        }
    )
    ard = adae.tlg.ae.t_soc_pt(adsl=adsl, spec=AESocPtSpec(adsl_group_col="TRT01A"))
    model = ard_to_table_model(ard)
    expected = ["113 (94.2%)", "\u00a0\u00a08 (\u00a06.7%)", "105 (87.5%)"]

    html = render_html(model)
    html_cells = re.findall(r'<td class="stat-cell">(.*?)</td>', html)
    assert [c.replace("&#160;", "\u00a0") for c in html_cells] == expected

    rtf = render_rtf(model).replace("\\u160?", "\u00a0")
    rtf_cells = re.findall(r"\\qc (?:\\b )?([^\\]*\([^\\]*\))(?:\\b0)?\\cell", rtf)
    assert rtf_cells == expected

    # The padding is in the rendered text only.
    assert [r.cells["A"] for r in model.rows] == ["113 (94.2%)", "8 (6.7%)", "105 (87.5%)"]


# ── TLG-F19 ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("spec_kwargs", "message"),
    [
        ({"dataset_filter": 'pl.col("TRTEMFL") == "Y"'}, r"dataset_filter .*'TRTEMFL'"),
        ({"adsl_filter": 'pl.col("ITTFL") == "Y"'}, r"adsl_filter .*'ITTFL'.*ADSL"),
        (
            {"header_rows": [OverallStat(label="Any SAE", filter='pl.col("AESER") == "Y"')]},
            r"header row 'Any SAE'.*'AESER'",
        ),
    ],
)
def test_a_filter_on_an_absent_column_names_the_spec_field(spec_kwargs: dict, message: str) -> None:
    """TLG-F19: a SchemaError names the filter field, not a raw Polars error."""
    spec = AESocPtSpec(adsl_group_col="TRT01A", **spec_kwargs)
    with pytest.raises(SchemaError, match=message):
        _ADAE.tlg.ae.t_soc_pt(adsl=_ADSL, spec=spec)


# ── TLG-F20 ───────────────────────────────────────────────────────────────────

_ADLB_TEXT_AVISITN = pl.from_repr("""
┌─────────┬──────┬─────────┬──────────┬─────────┬──────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT   ┆ AVISITN ┆ AVAL │
│ ---     ┆ ---  ┆ ---     ┆ ---      ┆ ---     ┆ ---  │
│ str     ┆ str  ┆ str     ┆ str      ┆ str     ┆ f64  │
╞═════════╪══════╪═════════╪══════════╪═════════╪══════╡
│ S01     ┆ A    ┆ ALT     ┆ Baseline ┆ 0       ┆ 20.0 │
│ S01     ┆ A    ┆ ALT     ┆ Week 2   ┆ 2       ┆ 22.0 │
│ S01     ┆ A    ┆ ALT     ┆ Week 12  ┆ 12      ┆ 25.0 │
└─────────┴──────┴─────────┴──────────┴─────────┴──────┘
""")


def test_a_text_order_column_is_refused() -> None:
    """TLG-F20: a text AVISITN would sort Week 12 before Week 2; the cast gives visit order."""
    spec = LBSummarySpec(adsl_group_col="TRT01A", statistics=[Statistic.N_SUBJECTS])
    with pytest.raises(SchemaError, match=r"order column 'AVISITN' of 'AVISIT' is String"):
        _ADLB_TEXT_AVISITN.tlg.lb.t_summary(adsl=_ADSL, spec=spec)

    adlb = _ADLB_TEXT_AVISITN.with_columns(pl.col("AVISITN").cast(pl.Float64))
    ard = adlb.tlg.lb.t_summary(adsl=_ADSL, spec=spec)
    visits = ard.filter(pl.col("variable") == "AVISIT")["variable_level"].unique(
        maintain_order=True
    )
    assert visits.to_list() == ["Baseline", "Week 2", "Week 12"]


# ── TLG-F21 ───────────────────────────────────────────────────────────────────

_ADSL_3 = pl.from_repr("""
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

_ADLB_TWO_CODINGS = pl.from_repr("""
┌─────────┬──────┬─────────┬────────┬───────┬─────────┬────────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---    ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str    ┆ str   ┆ str     ┆ str    ┆ str    │
╞═════════╪══════╪═════════╪════════╪═══════╪═════════╪════════╪════════╡
│ S01     ┆ A    ┆ ALT     ┆ Week 2 ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
│ S02     ┆ A    ┆ ALT     ┆ Week 2 ┆ null  ┆ Y       ┆ NORMAL ┆ H      │
│ S03     ┆ A    ┆ ALT     ┆ Week 2 ┆ null  ┆ Y       ┆ NORMAL ┆ NORMAL │
└─────────┴──────┴─────────┴────────┴───────┴─────────┴────────┴────────┘
""")


def _high_cell(ard: pl.DataFrame) -> str:
    model = ard_to_table_model(ard)
    return next(r.cells["A"] for r in model.rows if r.label == "High")


def test_an_anrind_code_in_no_list_stops_the_abnormality_table() -> None:
    """TLG-F21: HIGH is in high_values and H is not; the table names H and does not print 1/3."""
    spec = LBAbnormalSpec(adsl_group_col="TRT01A")
    with pytest.raises(SchemaError, match=r"ANRIND has codes \['H'\] that are not in low_values"):
        _ADLB_TWO_CODINGS.tlg.lb.t_abnormal(adsl=_ADSL_3, spec=spec)

    spec = LBAbnormalSpec(adsl_group_col="TRT01A", high_values=["HIGH", "HIGH HIGH", "H"])
    ard = _ADLB_TWO_CODINGS.tlg.lb.t_abnormal(adsl=_ADSL_3, spec=spec)
    assert _high_cell(ard) == "2/3 (66.7%)"


def test_a_bnrind_code_in_no_list_stops_the_abnormality_table() -> None:
    """TLG-F21: a baseline H that is not in high_values would count S02 as a new abnormality."""
    adlb = _ADLB_TWO_CODINGS.with_columns(
        BNRIND=pl.when(pl.col("USUBJID") == "S02").then(pl.lit("H")).otherwise(pl.col("BNRIND")),
        ANRIND=pl.when(pl.col("USUBJID") == "S02").then(pl.lit("HIGH")).otherwise(pl.col("ANRIND")),
    )
    spec = LBAbnormalSpec(adsl_group_col="TRT01A")
    with pytest.raises(SchemaError, match=r"BNRIND has codes \['H'\] that are not in low_values"):
        adlb.tlg.lb.t_abnormal(adsl=_ADSL_3, spec=spec)

    spec = LBAbnormalSpec(adsl_group_col="TRT01A", high_values=["HIGH", "HIGH HIGH", "H"])
    ard = adlb.tlg.lb.t_abnormal(adsl=_ADSL_3, spec=spec)
    # S02 is high at baseline: it leaves the denominator and is not a new abnormality.
    assert _high_cell(ard) == "1/2 (50.0%)"
