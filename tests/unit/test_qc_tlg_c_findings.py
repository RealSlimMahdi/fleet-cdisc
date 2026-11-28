"""TLG filters, row order and display: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F17 to TLG-F21).
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import SchemaError
from fleet.tlg import AESocPtSpec, LBSummarySpec, OverallStat, Statistic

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
