"""TLG filters, row order and display: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F16 to TLG-F21).
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import SchemaError
from fleet.tlg import (
    AEOverviewSpec,
    AESocPtSpec,
    LBAbnormalSpec,
    LBSummarySpec,
    OverallStat,
    Statistic,
)
from fleet.tlg.render import ard_to_table_model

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
