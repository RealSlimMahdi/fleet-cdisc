"""Defects that the review of the QC fixes found (TA and DATE findings, part A).

Each test names the finding ID of the fix that it repairs.
"""

from __future__ import annotations

import polars as pl

import fleet  # noqa: F401  (registers the namespaces)

# ── TA-F04 ────────────────────────────────────────────────────────────────────

_IS_F04 = pl.from_repr("""
┌─────────┬──────────┬────────┐
│ ISORRES ┆ ISSTRESN ┆ ISLLOQ │
│ ---     ┆ ---      ┆ ---    │
│ str     ┆ f64      ┆ f64    │
╞═════════╪══════════╪════════╡
│ >1:1280 ┆ null     ┆ 10.0   │
│ >1,280  ┆ null     ┆ 10.0   │
│ >1.28E3 ┆ null     ┆ 10.0   │
│ > 1280  ┆ null     ┆ 10.0   │
│ >=1280  ┆ null     ┆ 10.0   │
│ 1:<10   ┆ null     ┆ 10.0   │
└─────────┴──────────┴────────┘
""")


def test_ta_f04_aval_adis_reads_all_the_text_after_the_sign():
    """TA-F04: with no ULOQ column, the text after ``>`` must be one number.

    As admiralvaccine ``as.numeric(gsub("^.*?>", "", ISORRES))``: a titre
    ``>1:1280`` or ``>1,280`` is not a number and gives null, not AVAL 1.
    """
    out = _IS_F04.adam.vaccine.aval_adis("AVAL", uloq_col=None).to_frame()
    assert out["AVAL"].to_list() == [None, None, 1280.0, 1280.0, None, 5.0]
