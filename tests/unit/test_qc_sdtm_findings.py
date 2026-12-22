"""SDTM verbs: findings of the QC report of 9 November 2026 (SDTM-F03 to SDTM-F18).

Each test names its finding ID. Source: ``QC-FINDINGS.md``, part 2. The file is deleted;
the git history keeps it.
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


def test_baseline_flag_takes_the_pinned_reference_before_the_frame_column() -> None:
    """SDTM-F13: baseline_flag reads RFXSTDTC from the pinned DM first, as study_day does."""
    vs = pl.from_repr("""
┌─────────┬──────────┬────────────┬─────────┬────────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES ┆ RFXSTDTC   │
│ ---     ┆ ---      ┆ ---        ┆ ---     ┆ ---        │
│ str     ┆ str      ┆ str        ┆ str     ┆ str        │
╞═════════╪══════════╪════════════╪═════════╪════════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     ┆ 2024-04-01 │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     ┆ 2024-04-01 │
└─────────┴──────────┴────────────┴─────────┴────────────┘
""")
    with pytest.warns(UserWarning, match="pinned DM"):
        out = (
            vs.sdtm.pin("DM", pl.from_repr(_DM))
            .study_day("VSDY", date_col="VSDTC", ref_col="RFXSTDTC")
            .baseline_flag("VSLOBXFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
            .to_frame()
        )
    assert out["VSDY"].to_list() == [-14, 6]
    assert out["VSLOBXFL"].to_list() == ["Y", None]
    assert out["RFXSTDTC"].to_list() == ["2024-04-01", "2024-04-01"]


def test_baseline_flag_invents_no_midnight_for_a_date_or_an_hour_only() -> None:
    """SDTM-F04: a date-only record ties with a timed one; an hour-only time is ordered."""
    vs = pl.from_repr("""
┌─────────┬──────────┬───────┬──────────────────┬─────────┐
│ USUBJID ┆ VSTESTCD ┆ VSSEQ ┆ VSDTC            ┆ VSORRES │
│ ---     ┆ ---      ┆ ---   ┆ ---              ┆ ---     │
│ str     ┆ str      ┆ i64   ┆ str              ┆ str     │
╞═════════╪══════════╪═══════╪══════════════════╪═════════╡
│ S1      ┆ SYSBP    ┆ 1     ┆ 2024-03-14T06:00 ┆ 120     │
│ S1      ┆ SYSBP    ┆ 2     ┆ 2024-03-14       ┆ 122     │
│ S1      ┆ PULSE    ┆ 1     ┆ 2024-03-14T09:00 ┆ 60      │
│ S1      ┆ PULSE    ┆ 2     ┆ 2024-03-14T10    ┆ 64      │
│ S1      ┆ DIABP    ┆ 1     ┆ 2024-03-14T10    ┆ 80      │
│ S1      ┆ DIABP    ┆ 2     ┆ 2024-03-14T08:30 ┆ 82      │
└─────────┴──────────┴───────┴──────────────────┴─────────┘
""")
    with pytest.warns(UserWarning) as caught:
        out = (
            vs.sdtm.pin("DM", pl.from_repr(_DM))
            .baseline_flag("VSLOBXFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
            .to_frame()
        )
    messages = [str(w.message) for w in caught]
    assert any("1 group" in m for m in messages)
    # Decision of 29 November 2026: T10 is read as 10:00, and a warning gives the count.
    assert any(
        "2 record(s) before the reference have an hour-only time in VSDTC" in m for m in messages
    )
    assert out["VSLOBXFL"].to_list() == [None, "Y", None, "Y", "Y", None]
    assert out.columns == [*vs.columns, "VSLOBXFL"]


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


_AE_SUPP = """
┌─────────┬────────┬─────────┬───────┬─────────┬──────┐
│ STUDYID ┆ DOMAIN ┆ USUBJID ┆ AESEQ ┆ AETOXGR ┆ AESI │
│ ---     ┆ ---    ┆ ---     ┆ ---   ┆ ---     ┆ ---  │
│ str     ┆ str    ┆ str     ┆ i64   ┆ str     ┆ str  │
╞═════════╪════════╪═════════╪═══════╪═════════╪══════╡
│ X       ┆ AE     ┆ S1      ┆ 1     ┆ 2       ┆ Y    │
│ X       ┆ AE     ┆ S1      ┆ 2     ┆ 3       ┆ N    │
│ X       ┆ AE     ┆ S2      ┆ 1     ┆ 1       ┆ Y    │
└─────────┴────────┴─────────┴───────┴─────────┴──────┘
"""
_QUALS = {"AETOXGR": {"label": "Toxicity Grade"}, "AESI": {"label": "AE of Special Interest"}}


def test_export_supp_refuses_a_qualifier_with_no_idvarval() -> None:
    """SDTM-F10: a record with a qualifier and a null AESEQ cannot be merged back."""
    ae = pl.from_repr(_AE_SUPP).with_columns(
        pl.when(pl.col("USUBJID") == "S2").then(None).otherwise(pl.col("AESEQ")).alias("AESEQ")
    )
    with pytest.raises(DerivationError, match="2 SUPP record.*no AESEQ"):
        ae.sdtm.export_supp(qualifiers=_QUALS, idvar="AESEQ")


def test_export_supp_refuses_a_repeated_suppqual_key() -> None:
    """SDTM-F10: two parent records with one USUBJID and AESEQ give a repeated SUPP key."""
    ae = pl.from_repr(_AE_SUPP).with_columns(pl.lit(1, dtype=pl.Int64).alias("AESEQ"))
    with pytest.raises(DerivationError, match="more than one record"):
        ae.sdtm.export_supp(qualifiers=_QUALS, idvar="AESEQ")


def test_export_supp_refuses_a_boolean_qualifier() -> None:
    """SDTM-F10: a Boolean qualifier is not written as 'true'; SAS has no Boolean."""
    ae = pl.from_repr(_AE_SUPP).with_columns(pl.col("AESI") == "Y")
    with pytest.raises(DerivationError, match="Boolean"):
        ae.sdtm.export_supp(qualifiers=_QUALS, idvar="AESEQ")


def test_export_supp_keeps_the_values_as_text() -> None:
    """SDTM-F10: a fraction of a second is kept; a large or small Float has no e-notation."""
    ae = pl.from_repr("""
┌─────────┬────────┬─────────┬───────┬─────────────────────────┬────────┐
│ STUDYID ┆ DOMAIN ┆ USUBJID ┆ AESEQ ┆ AEDTM                   ┆ AENUM  │
│ ---     ┆ ---    ┆ ---     ┆ ---   ┆ ---                     ┆ ---    │
│ str     ┆ str    ┆ str     ┆ i64   ┆ datetime[μs]            ┆ f64    │
╞═════════╪════════╪═════════╪═══════╪═════════════════════════╪════════╡
│ X       ┆ AE     ┆ S1      ┆ 1     ┆ 2024-01-01 10:30:15.500 ┆ 1e16   │
│ X       ┆ AE     ┆ S1      ┆ 2     ┆ 2024-01-01 10:30:15     ┆ 1e-7   │
│ X       ┆ AE     ┆ S1      ┆ 3     ┆ null                    ┆ -2.5e-8│
│ X       ┆ AE     ┆ S1      ┆ 4     ┆ null                    ┆ 0.3    │
└─────────┴────────┴─────────┴───────┴─────────────────────────┴────────┘
""")
    supp = ae.sdtm.export_supp(
        qualifiers={"AEDTM": {"label": "Date time"}, "AENUM": {"label": "Number"}}, idvar="AESEQ"
    )
    assert supp["QVAL"].to_list() == [
        "2024-01-01T10:30:15.5",
        "2024-01-01T10:30:15",
        "10000000000000000",
        "0.0000001",
        "-0.000000025",
        "0.3",
    ]


# ── epoch_assign ──────────────────────────────────────────────────────────────

_AE_EPOCH = """
┌─────────┬────────────┐
│ USUBJID ┆ AESTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-02-01 │
│ S1      ┆ 2024-02-20 │
└─────────┴────────────┘
"""


@pytest.mark.parametrize(
    ("bad_range", "message"),
    [
        ({"start": "2024-01", "end": "2024-03-31", "epoch": "TREATMENT"}, "start '2024-01'"),
        ({"start": "2024-01-01", "end": "2024-02-30", "epoch": "TREATMENT"}, "end '2024-02-30'"),
        ({"start": "2024-01-01", "epoch": "TREATMENT"}, "no 'end'"),
    ],
)
def test_epoch_assign_refuses_a_range_that_cannot_match(bad_range: dict, message: str) -> None:
    """SDTM-F17: a partial bound or an absent key stops the verb; it is not a null EPOCH."""
    with pytest.raises(DerivationError, match=message):
        pl.from_repr(_AE_EPOCH).sdtm.epoch_assign(
            "EPOCH", date_col="AESTDTC", epoch_ranges=[bad_range]
        )


def test_epoch_assign_with_complete_bounds_assigns_the_epoch() -> None:
    """SDTM-F17: complete bounds give the epoch on each row in the range."""
    out = (
        pl.from_repr(_AE_EPOCH)
        .sdtm.epoch_assign(
            "EPOCH",
            date_col="AESTDTC",
            epoch_ranges=[{"start": "2024-01-01", "end": "2024-03-31", "epoch": "TREATMENT"}],
        )
        .to_frame()
    )
    assert out["EPOCH"].to_list() == ["TREATMENT", "TREATMENT"]


# ── duration ──────────────────────────────────────────────────────────────────


def test_duration_keeps_the_fraction_of_a_second() -> None:
    """SDTM-F15: 1.5 seconds is 1.5 and PT1.5S, as SAS gives for two datetime values."""
    pc = pl.from_repr("""
┌─────────────────────┬───────────────────────┐
│ PCSTDTC             ┆ PCENDTC               │
│ ---                 ┆ ---                   │
│ str                 ┆ str                   │
╞═════════════════════╪═══════════════════════╡
│ 2024-01-01T08:00:30 ┆ 2024-01-01T08:00:31.5 │
│ 2024-01-01T08:00:00 ┆ 2024-01-01T09:30:00   │
│ 2024-01-01T08:00:31 ┆ 2024-01-01T08:00:30.75│
└─────────────────────┴───────────────────────┘
""")
    out = (
        pc.sdtm.duration("SEC", start="PCSTDTC", end="PCENDTC", unit="seconds")
        .duration("MIN", start="PCSTDTC", end="PCENDTC", unit="minutes")
        .duration("PCDUR", start="PCSTDTC", end="PCENDTC", unit="seconds", out="iso8601")
        .to_frame()
    )
    assert out.schema["SEC"] == pl.Float64
    assert out["SEC"].to_list() == [1.5, 5400.0, -0.25]
    assert out["MIN"].to_list() == [0.025, 90.0, -0.25 / 60]
    assert out["PCDUR"].to_list() == ["PT1.5S", "PT1H30M", "-PT0.25S"]


# ── column types ──────────────────────────────────────────────────────────────

_DM_TYPES = """
┌─────────┬──────┬─────┬─────────┐
│ USUBJID ┆ ETCD ┆ AGE ┆ RACEOTH │
│ ---     ┆ ---  ┆ --- ┆ ---     │
│ str     ┆ str  ┆ i64 ┆ str     │
╞═════════╪══════╪═════╪═════════╡
│ S1      ┆ SCRN ┆ 45  ┆ x       │
│ S2      ┆ SCRN ┆ 91  ┆ y       │
└─────────┴──────┴─────┴─────────┘
"""


def test_condition_add_refuses_text_on_a_numeric_target() -> None:
    """SDTM-F18: '>89' on a numeric AGE stops; the type of AGE does not change silently."""
    dm = pl.from_repr(_DM_TYPES)
    with pytest.raises(DerivationError, match="AGE is Int64 and then_value is str"):
        dm.sdtm.condition_add("AGE", condition="AGE > 89", then_value=">89")
    out = dm.sdtm.condition_add("AGE", condition="AGE > 89", then_value=None).to_frame()
    assert out.schema["AGE"] == pl.Int64
    assert out["AGE"].to_list() == [45, None]


def test_null_columns_keep_a_type() -> None:
    """SDTM-F18: notsubmitted, element_boundaries and epoch_assign give no column of type Null."""
    dm = pl.from_repr(_DM_TYPES)
    a = dm.sdtm.notsubmitted("RACEOTH", "AGE", "RACEOTH2").to_frame().schema
    assert (a["RACEOTH"], a["AGE"], a["RACEOTH2"]) == (pl.String, pl.Int64, pl.String)
    b = dm.sdtm.element_boundaries("SESTDTC", "SEENDTC", milestones={}).to_frame().schema
    assert (b["SESTDTC"], b["SEENDTC"]) == (pl.String, pl.String)
    c = pl.from_repr(_AE_EPOCH).sdtm.epoch_assign("EPOCH", date_col="AESTDTC", epoch_ranges=[])
    assert c.to_frame().schema["EPOCH"] == pl.String


# ── trial design models ───────────────────────────────────────────────────────


def test_add_arms_refuses_an_element_name_that_is_not_the_te_name() -> None:
    """SDTM-F16: TA.ELEMENT is the TE name of its ETCD (SDTMIG 3.4 section 7.2)."""
    from fleet.sdtm.tdd import TrialArm, TrialArms, TrialElement, TrialElements

    te = TrialElements(elements=[TrialElement(etcd="SCRN", element="Screening", epoch="SCREENING")])
    arms = TrialArms(
        arms=[
            TrialArm(
                armcd="A", arm="Drug A", taetord=1, etcd="SCRN", element="Run-in", epoch="TREATMENT"
            )
        ]
    )
    ns = pl.DataFrame().sdtm.fetch_structure("TA").study_header("ST1", "TA")
    with pytest.raises(ValueError, match="TA.ELEMENT 'Run-in' of ETCD SCRN is not the TE name"):
        ns.add_arms(arms, te=te)


def test_trial_design_models_refuse_values_that_sdtmig_does_not_allow() -> None:
    """SDTM-F16: no Day 0, TSVAL or TSVALNF, and one ARM name for one ARMCD."""
    from pydantic import ValidationError

    from fleet.sdtm.tdd import TrialArm, TrialArms, TrialParameter, TrialVisit

    with pytest.raises(ValidationError, match="VISITDY 0"):
        TrialVisit(visitnum=1, visit="BASELINE", visitdy=0)
    with pytest.raises(ValidationError, match="give tsval=, or tsvalnf="):
        TrialParameter(tsparmcd="AGEMAX", tsparm="Planned Maximum Age of Subjects")
    assert TrialParameter(tsparmcd="AGEMAX", tsparm="Max age", tsvalnf="PINF").tsval == ""
    rows = [
        TrialArm(armcd="A", arm=arm, taetord=n, etcd="SCRN", element="Screening", epoch="SCREENING")
        for n, arm in ((1, "Drug A"), (2, "Drug B"))
    ]
    with pytest.raises(ValidationError, match="ARMCD A has two ARM names"):
        TrialArms(arms=rows)


# ── argument checks ───────────────────────────────────────────────────────────

_AE_ARGS = """
┌─────────┬────────────┬──────────┬────────────┬───────┬──────┐
│ USUBJID ┆ AESTDAT    ┆ AETERM   ┆ RFDT       ┆ AESEQ ┆ ETCD │
│ ---     ┆ ---        ┆ ---      ┆ ---        ┆ ---   ┆ ---  │
│ str     ┆ str        ┆ str      ┆ str        ┆ i64   ┆ str  │
╞═════════╪════════════╪══════════╪════════════╪═══════╪══════╡
│ S1      ┆ 2024-03-20 ┆ HEADACHE ┆ 2024-03-15 ┆ 1     ┆ SCRN │
└─────────┴────────────┴──────────┴────────────┴───────┴──────┘
"""
_DM_ARGS = """
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ RFXSTDTC   ┆ RFSTDTC    │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ str        │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-03-15 ┆ 2024-03-15 │
└─────────┴────────────┴────────────┘
"""


def _ae() -> pl.DataFrame:
    return pl.from_repr(_AE_ARGS)


def _dm() -> pl.DataFrame:
    return pl.from_repr(_DM_ARGS)


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (
            lambda: (
                _ae().sdtm.pin("DM", _dm().drop("RFSTDTC")).study_day("AESTDY", date_col="AESTDAT")
            ),
            r"'RFSTDTC'.* not found in the pinned DM",
        ),
        (
            lambda: _ae().sdtm.pin("DM", _dm()).study_day("AESTDY", date_col="ZZ"),
            r"study_day\('AESTDY'\): column\(s\) 'ZZ'.* not found in the frame",
        ),
        (
            lambda: (
                _ae()
                .with_columns(pl.col("AESTDAT").cast(pl.Categorical))
                .sdtm.pin("DM", _dm())
                .study_day("AESTDY", date_col="AESTDAT")
            ),
            r"study_day: AESTDAT is Categorical",
        ),
        (
            lambda: (
                _ae()
                .with_columns(pl.lit(1).alias("USUBJID"))
                .sdtm.pin("DM", _dm())
                .study_day("AESTDY", date_col="AESTDAT")
            ),
            r"key 'USUBJID' is Int32 in the frame and String in the pinned DM",
        ),
        (
            lambda: _ae().sdtm.baseline_flag(
                "AEBLFL", date_col="AESTDTC_", testcd_col=None, ref_col="RFDT", result_col="AETERM"
            ),
            r"baseline_flag\('AEBLFL'\): column\(s\) 'AESTDTC_'",
        ),
        (
            lambda: _ae().sdtm.baseline_flag(
                "AEBLFL", date_col="AESTDAT", testcd_col="ZZ", ref_col="RFDT", result_col="AETERM"
            ),
            r"baseline_flag\('AEBLFL'\): column\(s\) 'ZZ'",
        ),
        (
            lambda: _ae().sdtm.flag_exists("FL", from_dataset=_dm(), on=["ZZ"]),
            r"'ZZ'.* not found in from_dataset",
        ),
        (
            lambda: _ae().sdtm.element_boundaries("SESTDTC", "SEENDTC", milestones={"SCRN": "zz"}),
            r"element_boundaries\('SESTDTC'\): column\(s\) 'zz'",
        ),
        (
            lambda: _ae().sdtm.visit_map(
                "VISITNUM",
                "VISIT",
                date_col="AESTDAT",
                planned_visits=pl.from_repr(_TV).drop("VISITDY"),
                ref_date="RFDT",
                tolerance={"before": 1, "after": 1},
            ),
            r"planned_visits needs VISITNUM, VISIT and VISITDY",
        ),
        (
            lambda: _ae().sdtm.nodup(
                subset="USUBJID", order_by=["AESEQ", "ETCD"], descending=[True], keep="first"
            ),
            r"descending.*one value for each order_by column",
        ),
        (
            lambda: _ae().sdtm.merge(_dm(), on="USUBJID", how="cross"),
            r"how='cross'",
        ),
        (
            lambda: _ae().sdtm.merge(
                pl.from_repr(_DM_ARGS).select(pl.lit(1.0).alias("AESEQ"), "RFSTDTC"), on="AESEQ"
            ),
            r"key 'AESEQ' is Int64 in the pipeline and Float64",
        ),
    ],
)
def test_a_wrong_argument_gives_a_fleet_error(call, message: str) -> None:
    """SDTM-F12: a wrong argument gives a Fleet error that names the verb and the column."""
    from fleet.core.exceptions import FleetError

    with pytest.raises(FleetError, match=message):
        call().to_frame()
