"""QC report of 9 November 2026, part 3: ADaM BDS verbs (BDS-F01 to BDS-F16, SDTM-F05)."""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401


@pytest.mark.parametrize("n_rows", [0, 2])
def test_atoxgr_with_no_term_to_grade_gives_null(n_rows: int) -> None:
    """BDS-F01: no row has a term with criteria: every row gets a null grade, no error."""
    adlb = pl.from_repr("""\
┌─────────┬─────────┬───────┬───────┬───────┬──────────┐
│ USUBJID ┆ PARAMCD ┆ AVAL  ┆ AVALU ┆ ANRLO ┆ ATOXDSCL │
│ ---     ┆ ---     ┆ ---   ┆ ---   ┆ ---   ┆ ---      │
│ str     ┆ str     ┆ f64   ┆ str   ┆ f64   ┆ str      │
╞═════════╪═════════╪═══════╪═══════╪═══════╪══════════╡
│ 1001    ┆ ALT     ┆ 30.0  ┆ U/L   ┆ 10.0  ┆ null     │
│ 1002    ┆ ALT     ┆ 500.0 ┆ U/L   ┆ 10.0  ┆ null     │
└─────────┴─────────┴───────┴───────┴───────┴──────────┘
""").head(n_rows)

    out = adlb.adam.atoxgr(
        "ATOXGRL", system="ctcae_v5", direction="L", term_var="ATOXDSCL", unit_var="AVALU"
    ).to_frame()

    assert out.height == n_rows
    assert out.schema["ATOXGRL"] == pl.String
    assert out["ATOXGRL"].null_count() == n_rows
