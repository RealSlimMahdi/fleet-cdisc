"""Tables and listings: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F09 to TLG-F15).
"""

from __future__ import annotations

import polars as pl

import fleet  # noqa: F401  (registers the namespaces)
from fleet.tlg import AESeveritySpec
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
