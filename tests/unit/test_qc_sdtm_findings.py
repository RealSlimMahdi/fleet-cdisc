"""SDTM verbs: findings of the QC report of 9 November 2026 (SDTM-F03 to SDTM-F18).

Each test names its finding ID. Source: ``QC-FINDINGS.md``, part 2.
"""

from __future__ import annotations

import warnings

import polars as pl
import pytest

import fleet  # noqa: F401  (registers the namespaces)
from fleet.core.exceptions import DerivationError

_DM = """
┌─────────┬────────────┐
│ USUBJID ┆ RFXSTDTC   │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-03-15 │
└─────────┴────────────┘
"""


# ── baseline_flag ─────────────────────────────────────────────────────────────


def test_baseline_flag_gives_no_polars_deprecation_warning() -> None:
    """SDTM-F14: a correct call gives no DeprecationWarning from Polars."""
    vs = pl.from_repr("""
┌─────────┬──────────┬────────────┬─────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES │
│ ---     ┆ ---      ┆ ---        ┆ ---     │
│ str     ┆ str      ┆ str        ┆ str     │
╞═════════╪══════════╪════════════╪═════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     │
└─────────┴──────────┴────────────┴─────────┘
""")
    # Polars sends this warning from Rust, which does not raise it as an error: record it.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        out = (
            vs.sdtm.pin("DM", pl.from_repr(_DM))
            .baseline_flag("VSLOBXFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
            .to_frame()
        )
    assert out["VSLOBXFL"].to_list() == ["Y", None]
    assert not [w for w in caught if issubclass(w.category, DeprecationWarning)]


# ── --DTC reader ──────────────────────────────────────────────────────────────


def test_study_day_reads_a_dtc_value_with_trailing_blanks() -> None:
    """SDTM-F11: SAS ignores trailing blanks, so '2024-03-15 ' is study day 1."""
    # pl.from_repr cannot hold a trailing blank.
    ae = pl.DataFrame(
        {
            "USUBJID": ["S1", "S1"],
            "AESTDTC": ["2024-03-15 ", "2024-03-16T08:00 "],
            "RFSTDTC": ["2024-03-15", "2024-03-15"],
        }
    )
    out = ae.sdtm.study_day("AESTDY", date_col="AESTDTC").to_frame()
    assert out["AESTDY"].to_list() == [1, 2]
    assert out["AESTDTC"].to_list() == ["2024-03-15 ", "2024-03-16T08:00 "]
