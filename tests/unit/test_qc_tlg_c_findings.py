"""TLG filters, row order and display: findings of the QC report of 9 November 2026.

Each test names its finding ID (TLG-F17 to TLG-F21).
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import SchemaError
from fleet.tlg import AESocPtSpec, OverallStat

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
def test_a_filter_on_an_absent_column_names_the_spec_field(
    spec_kwargs: dict, message: str
) -> None:
    """TLG-F19: a SchemaError names the filter field, not a raw Polars error."""
    spec = AESocPtSpec(adsl_group_col="TRT01A", **spec_kwargs)
    with pytest.raises(SchemaError, match=message):
        _ADAE.tlg.ae.t_soc_pt(adsl=_ADSL, spec=spec)
