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


# ── visit_map ─────────────────────────────────────────────────────────────────

_TV = """
┌──────────┬──────────┬─────────┐
│ VISITNUM ┆ VISIT    ┆ VISITDY │
│ ---      ┆ ---      ┆ ---     │
│ i64      ┆ str      ┆ i64     │
╞══════════╪══════════╪═════════╡
│ 1        ┆ BASELINE ┆ 1       │
│ 2        ┆ WEEK 4   ┆ 29      │
└──────────┴──────────┴─────────┘
"""


@pytest.mark.parametrize("tolerance", [{"before": 3, "afer": 3}, 3, {"before": -1}])
def test_visit_map_refuses_a_wrong_tolerance(tolerance: object) -> None:
    """SDTM-F03: a typo in a tolerance key stops the verb; it is not 'no limit'."""
    sv = pl.from_repr("""
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ SVSTDTC    ┆ RFSTDTC    │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ str        │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-10 ┆ 2024-01-01 │
└─────────┴────────────┴────────────┘
""")
    with pytest.raises(DerivationError, match="tolerance="):
        sv.sdtm.visit_map(
            "VISITNUM",
            "VISIT",
            date_col="SVSTDTC",
            planned_visits=pl.from_repr(_TV),
            ref_date="RFSTDTC",
            tolerance=tolerance,  # type: ignore[arg-type]
        )


def test_visit_map_refuses_two_dm_rows_for_one_subject() -> None:
    """SDTM-F07: two RFSTDTC values for one subject stop visit_map, as they stop study_day."""
    dm = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ RFSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-10 │
│ S1      ┆ 2024-02-01 │
└─────────┴────────────┘
""")
    sv = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ SVSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-10 │
│ S1      ┆ 2024-02-07 │
└─────────┴────────────┘
""")
    with pytest.raises(DerivationError, match="DM has more than one row for 1 value"):
        sv.sdtm.pin("DM", dm).visit_map(
            "VISITNUM",
            "VISIT",
            date_col="SVSTDTC",
            planned_visits=pl.from_repr(_TV),
            ref_date="RFSTDTC",
            tolerance={"before": 3, "after": 3},
        )


# ── export_supp ───────────────────────────────────────────────────────────────


def test_export_supp_of_a_domain_with_no_record_is_an_empty_supp() -> None:
    """SDTM-F09: an AE frame with 0 rows gives an empty SUPPAE, not 'RDOMAIN is unknown'."""
    ae = pl.from_repr("""
┌─────────┬────────┬─────────┬───────┬─────────┐
│ STUDYID ┆ DOMAIN ┆ USUBJID ┆ AESEQ ┆ AETRTEM │
│ ---     ┆ ---    ┆ ---     ┆ ---   ┆ ---     │
│ str     ┆ str    ┆ str     ┆ i64   ┆ str     │
╞═════════╪════════╪═════════╪═══════╪═════════╡
└─────────┴────────┴─────────┴───────┴─────────┘
""")
    ns = ae.sdtm.nsv("AETRTEM", source="AETRTEM", label="Treatment Emergent Flag")
    supp = ns.export_supp(idvar="AESEQ")
    assert supp.height == 0
    assert supp.columns[:3] == ["STUDYID", "RDOMAIN", "USUBJID"]
    with pytest.raises(DerivationError, match="idvar 'AESEQX'"):
        ns.export_supp(idvar="AESEQX")
