"""Unit tests for the Trial Design Domain (TDD) workflow.

Covers:
- Pydantic field validation (reject bad types, boundary values)
- Collection-level validation (duplicate keys, ordering, FK)
- Cross-domain FK validation (with and without upstream injection)
- Sequence enforcement (wrong order → ValueError)
- fetch_structure (mocked API, cache-first, reconciliation warnings)
- Protocol-reference pipelines (TE, TA, TV, TS, TI)
- Subject-level pipelines (SV, SE) — visit_map, element_boundaries,
  epoch_assign, study_day
- Mermaid parser (parse_trial_design)
"""

from __future__ import annotations

from unittest.mock import patch

import polars as pl
import pytest

import fleet  # noqa: F401 — triggers namespace registration
from fleet.sdtm.tdd import (
    Epoch,
    TrialArm,
    TrialArms,
    TrialCriteria,
    TrialCriterion,
    TrialElement,
    TrialElements,
    TrialParameter,
    TrialParameters,
    TrialVisit,
    TrialVisits,
    parse_trial_design,
)

# ================================================================== #
# Helpers / fixtures                                                   #
# ================================================================== #


@pytest.fixture
def te_rows() -> TrialElements:
    return TrialElements(
        elements=[
            TrialElement(etcd="SCRN", element="Screening", tedur="P14D", epoch=Epoch.SCREENING),
            TrialElement(etcd="TRT", element="Treatment", tedur="P84D", epoch=Epoch.TREATMENT),
            TrialElement(etcd="FU", element="Follow-up", tedur="P28D", epoch=Epoch.FOLLOW_UP),
        ]
    )


@pytest.fixture
def ta_rows() -> TrialArms:
    return TrialArms(
        arms=[
            TrialArm(
                armcd="PBO",
                arm="Placebo",
                taetord=1,
                etcd="SCRN",
                element="Screening",
                epoch=Epoch.SCREENING,
            ),
            TrialArm(
                armcd="PBO",
                arm="Placebo",
                taetord=2,
                etcd="TRT",
                element="Treatment",
                epoch=Epoch.TREATMENT,
            ),
            TrialArm(
                armcd="PBO",
                arm="Placebo",
                taetord=3,
                etcd="FU",
                element="Follow-up",
                epoch=Epoch.FOLLOW_UP,
            ),
        ]
    )


@pytest.fixture
def tv_rows() -> TrialVisits:
    return TrialVisits(
        visits=[
            TrialVisit(visitnum=1, visit="Screening", visitdy=1),
            TrialVisit(visitnum=2, visit="Baseline", visitdy=14),
            TrialVisit(visitnum=3, visit="Week 4", visitdy=42),
            TrialVisit(visitnum=4, visit="Week 12", visitdy=98),
        ]
    )


@pytest.fixture
def ts_rows() -> TrialParameters:
    return TrialParameters(
        parameters=[
            TrialParameter(tsparmcd="ADDON", tsparm="Added on to Existing Treatments", tsval="N"),
            TrialParameter(tsparmcd="AGEMAX", tsparm="Planned Maximum Age of Subjects", tsval="80"),
            TrialParameter(tsparmcd="AGEMIN", tsparm="Planned Minimum Age of Subjects", tsval="18"),
        ]
    )


@pytest.fixture
def ti_rows() -> TrialCriteria:
    return TrialCriteria(
        criteria=[
            TrialCriterion(ietestcd="INCL01", ietest="Age >= 18 years", iecat="INCLUSION"),
            TrialCriterion(ietestcd="EXCL01", ietest="Pregnancy", iecat="EXCLUSION"),
        ]
    )


# Fake IG metadata for mocking fetch_structure
MOCK_TE_META = {
    "domain": "TE",
    "label": "Trial Elements",
    "ig_version": "3-4",
    "variables": [
        {
            "name": "STUDYID",
            "label": "Study Identifier",
            "type": "Char",
            "core": "Req",
            "role": "Identifier",
        },
        {
            "name": "DOMAIN",
            "label": "Domain Abbreviation",
            "type": "Char",
            "core": "Req",
            "role": "Identifier",
        },
        {"name": "ETCD", "label": "Element Code", "type": "Char", "core": "Req", "role": "Topic"},
        {
            "name": "ELEMENT",
            "label": "Description of Element",
            "type": "Char",
            "core": "Req",
            "role": "",
        },
        {
            "name": "TESTRL",
            "label": "Rule for Start of Element",
            "type": "Char",
            "core": "Perm",
            "role": "",
        },
        {
            "name": "TEENRL",
            "label": "Rule for End of Element",
            "type": "Char",
            "core": "Perm",
            "role": "",
        },
        {"name": "TEDUR", "label": "Planned Duration", "type": "Char", "core": "Perm", "role": ""},
    ],
}


# ================================================================== #
# Phase 1 — Pydantic Field Validation                                 #
# ================================================================== #


class TestTrialElementValidation:
    def test_valid_element(self):
        e = TrialElement(etcd="SCRN", element="Screening", tedur="P14D", epoch=Epoch.SCREENING)
        assert e.etcd == "SCRN"
        assert e.epoch == Epoch.SCREENING

    def test_reject_numeric_etcd(self):
        with pytest.raises(Exception):
            TrialElement(etcd=123, element="Screening", epoch=Epoch.SCREENING)

    def test_reject_too_long_etcd(self):
        with pytest.raises(Exception):
            TrialElement(etcd="TOOLONGCODE", element="Screening", epoch=Epoch.SCREENING)

    def test_lowercase_and_hyphen_etcd_accepted(self):
        # c1-252: SDTMIG 3.4 ETCD has no special character restrictions.
        assert TrialElement(etcd="scrn", element="Screening", epoch=Epoch.SCREENING).etcd == "scrn"
        assert TrialElement(etcd="TRT-1", element="Treatment", epoch=Epoch.TREATMENT)

    def test_reject_empty_element(self):
        with pytest.raises(Exception):
            TrialElement(etcd="SCRN", element="", epoch=Epoch.SCREENING)

    def test_reject_bad_iso_duration(self):
        with pytest.raises(Exception):
            TrialElement(etcd="SCRN", element="Screening", tedur="14 days", epoch=Epoch.SCREENING)

    def test_valid_iso_durations(self):
        e1 = TrialElement(etcd="A", element="Test", tedur="P14D", epoch=Epoch.SCREENING)
        assert e1.tedur == "P14D"
        e2 = TrialElement(etcd="B", element="Test", tedur="P1Y2M3DT4H5M6S", epoch=Epoch.SCREENING)
        assert e2.tedur == "P1Y2M3DT4H5M6S"

    def test_empty_tedur_allowed(self):
        e = TrialElement(etcd="SCRN", element="Screening", tedur="", epoch=Epoch.SCREENING)
        assert e.tedur == ""

    def test_default_empty_rules(self):
        e = TrialElement(etcd="SCRN", element="Screening", epoch=Epoch.SCREENING)
        assert e.testrl == ""
        assert e.teenrl == ""


class TestTrialArmValidation:
    def test_valid_arm(self):
        a = TrialArm(
            armcd="PBO",
            arm="Placebo",
            taetord=1,
            etcd="SCRN",
            element="Screening",
            epoch=Epoch.SCREENING,
        )
        assert a.armcd == "PBO"
        assert a.taetord == 1

    def test_reject_taetord_zero(self):
        with pytest.raises(Exception):
            TrialArm(
                armcd="PBO",
                arm="Placebo",
                taetord=0,
                etcd="SCRN",
                element="Screening",
                epoch=Epoch.SCREENING,
            )

    def test_reject_taetord_negative(self):
        with pytest.raises(Exception):
            TrialArm(
                armcd="PBO",
                arm="Placebo",
                taetord=-1,
                etcd="SCRN",
                element="Screening",
                epoch=Epoch.SCREENING,
            )


class TestTrialVisitValidation:
    def test_valid_visit(self):
        v = TrialVisit(visitnum=1, visit="Screening")
        assert v.visitnum == 1
        assert v.visitdy is None

    def test_visitnum_zero_and_decimal_accepted(self):
        # c1-252: TV.VISITNUM is Num with no range.
        assert TrialVisit(visitnum=0, visit="Screening").visitnum == 0
        assert TrialVisit(visitnum=1.5, visit="Week 1").visitnum == 1.5

    def test_optional_armcd(self):
        v = TrialVisit(visitnum=1, visit="Screening", armcd="")
        assert v.armcd == ""


class TestTrialParameterValidation:
    def test_valid_param(self):
        p = TrialParameter(tsparmcd="ADDON", tsparm="Added on to Existing Treatments", tsval="N")
        assert p.tsparmcd == "ADDON"

    def test_reject_lowercase_tsparmcd(self):
        with pytest.raises(Exception):
            TrialParameter(tsparmcd="addon", tsparm="Test")

    def test_reject_empty_tsparmcd(self):
        with pytest.raises(Exception):
            TrialParameter(tsparmcd="", tsparm="Test")


class TestTrialCriterionValidation:
    def test_valid_criterion(self):
        c = TrialCriterion(ietestcd="INCL01", ietest="Age >= 18", iecat="INCLUSION")
        assert c.iecat == "INCLUSION"

    def test_reject_bad_iecat(self):
        with pytest.raises(Exception):
            TrialCriterion(ietestcd="INCL01", ietest="Age >= 18", iecat="MAYBE")


# ================================================================== #
# Phase 2 — Collection-Level Validation                                #
# ================================================================== #


class TestTrialElementsCollection:
    def test_valid_collection(self, te_rows):
        assert len(te_rows.elements) == 3

    def test_duplicate_etcd_rejected(self):
        with pytest.raises(ValueError, match="Duplicate ETCD"):
            TrialElements(
                elements=[
                    TrialElement(etcd="SCRN", element="Screening", epoch=Epoch.SCREENING),
                    TrialElement(etcd="SCRN", element="Screening 2", epoch=Epoch.SCREENING),
                ]
            )

    def test_to_polars(self, te_rows):
        df = te_rows.to_polars()
        assert "ETCD" in df.columns
        assert "ELEMENT" in df.columns
        # epoch is design-time only: SDTMIG 3.4 has no EPOCH variable in TE
        assert "EPOCH" not in df.columns
        assert df.shape[0] == 3
        assert df["ETCD"].to_list() == ["SCRN", "TRT", "FU"]


class TestTrialArmsCollection:
    def test_valid_collection(self, ta_rows):
        assert len(ta_rows.arms) == 3

    def test_taetord_gap_accepted_and_repeat_rejected(self):
        # c1-252: PHUSE DS22, TAETORD need not be sequential, only in order.
        def arm(order: int, etcd: str) -> TrialArm:
            return TrialArm(
                armcd="PBO",
                arm="Placebo",
                taetord=order,
                etcd=etcd,
                element=etcd,
                epoch=Epoch.TREATMENT,
            )

        assert len(TrialArms(arms=[arm(1, "SCRN"), arm(3, "TRT")]).arms) == 2
        with pytest.raises(ValueError, match="TAETORD.*unique"):
            TrialArms(arms=[arm(1, "SCRN"), arm(1, "TRT")])

    def test_to_polars(self, ta_rows):
        df = ta_rows.to_polars()
        assert "ARMCD" in df.columns
        assert "TAETORD" in df.columns
        assert df.shape[0] == 3


class TestTrialVisitsCollection:
    def test_valid_collection(self, tv_rows):
        assert len(tv_rows.visits) == 4

    def test_duplicate_visitnum_rejected(self):
        with pytest.raises(ValueError, match="Duplicate VISITNUM"):
            TrialVisits(
                visits=[
                    TrialVisit(visitnum=1, visit="V1", visitdy=1),
                    TrialVisit(visitnum=1, visit="V1b", visitdy=2),
                ]
            )

    def test_visitdy_out_of_visitnum_order_accepted(self):
        # c2-958: the CDISC pilot TV has RETRIEVAL 201 with VISITDY 168.
        tv = TrialVisits(
            visits=[
                TrialVisit(visitnum=13, visit="WEEK 26", visitdy=182),
                TrialVisit(visitnum=201, visit="RETRIEVAL", visitdy=168),
            ]
        )
        assert tv.to_polars()["VISITDY"].to_list() == [182, 168]

    def test_to_polars(self, tv_rows):
        df = tv_rows.to_polars()
        assert "VISITNUM" in df.columns
        assert "VISIT" in df.columns
        assert df.shape[0] == 4


class TestTrialParametersCollection:
    def test_valid_collection(self, ts_rows):
        assert len(ts_rows.parameters) == 3

    def test_duplicate_tsparmcd_rejected(self):
        with pytest.raises(ValueError, match=r"Duplicate \(TSPARMCD, TSSEQ\)"):
            TrialParameters(
                parameters=[
                    TrialParameter(tsparmcd="ADDON", tsparm="Test 1", tsval="N"),
                    TrialParameter(tsparmcd="ADDON", tsparm="Test 2", tsval="Y"),
                ]
            )

    def test_to_polars(self, ts_rows):
        df = ts_rows.to_polars()
        assert "TSPARMCD" in df.columns


class TestTrialCriteriaCollection:
    def test_valid_collection(self, ti_rows):
        assert len(ti_rows.criteria) == 2

    def test_duplicate_ietestcd_rejected(self):
        with pytest.raises(ValueError, match="Duplicate IETESTCD"):
            TrialCriteria(
                criteria=[
                    TrialCriterion(ietestcd="INCL01", ietest="T1", iecat="INCLUSION"),
                    TrialCriterion(ietestcd="INCL01", ietest="T2", iecat="INCLUSION"),
                ]
            )

    def test_to_polars(self, ti_rows):
        df = ti_rows.to_polars()
        assert "IETESTCD" in df.columns
        assert "IECAT" in df.columns


# ================================================================== #
# Phase 3 — Cross-Domain FK Validation                                #
# ================================================================== #


class TestCrossDomainFK:
    """The TA FK on TE is tested through add_arms in test_ta_pipeline_fk_fails."""

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_add_visits_refuses_an_armcd_that_ta_does_not_hold(self, mock_fetch, ta_rows):
        visits = TrialVisits(visits=[TrialVisit(visitnum=1, visit="Week 1", armcd="GHOST")])

        with pytest.raises(
            ValueError, match="TV.ARMCD 'GHOST' not found in TA. Valid: \\['PBO'\\]"
        ):
            (
                pl.DataFrame()
                .sdtm.fetch_structure("TV")
                .study_header("CDISCPILOT01", "TV")
                .add_visits(visits, ta=ta_rows)
            )

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_add_visits_accepts_a_known_or_blank_armcd(self, mock_fetch, ta_rows):
        visits = TrialVisits(
            visits=[
                TrialVisit(visitnum=1, visit="Screening", armcd=""),
                TrialVisit(visitnum=2, visit="Week 1", armcd="PBO"),
            ]
        )

        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TV")
            .study_header("CDISCPILOT01", "TV")
            .add_visits(visits, ta=ta_rows)
            .to_frame()
        )

        assert result["VISITNUM"].to_list() == [1, 2]


# ================================================================== #
# Phase 4 — Sequence Enforcement                                      #
# ================================================================== #


class TestSequenceEnforcement:
    def _make_ns(self):
        """Create a bare namespace with TDD stage tracking."""
        return pl.DataFrame().sdtm

    def test_add_elements_before_fetch_raises(self, te_rows):
        ns = self._make_ns()
        with pytest.raises(ValueError, match="fetch_structure"):
            ns.add_elements(te_rows)

    def test_study_header_before_fetch_raises(self):
        ns = self._make_ns()
        with pytest.raises(ValueError, match="fetch_structure"):
            ns.study_header("STUDY01", "TE")

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_add_elements_before_header_raises(self, mock_fetch, te_rows):
        ns = self._make_ns()
        ns2 = ns.fetch_structure("TE")
        with pytest.raises(ValueError, match="study_header"):
            ns2.add_elements(te_rows)

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_correct_sequence_succeeds(self, mock_fetch, te_rows):
        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TE")
            .study_header("CDISCPILOT01", "TE")
            .add_elements(te_rows)
            .to_frame()
        )
        assert "STUDYID" in result.columns
        assert "DOMAIN" in result.columns
        assert "ETCD" in result.columns
        assert result.shape[0] == 3


# ================================================================== #
# Phase 5 — fetch_structure (mocked)                                   #
# ================================================================== #


class TestFetchStructure:
    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_fetch_sets_domain_meta(self, mock_fetch):
        """IG 3.4 TDD structures are packaged — no API call needed."""
        ns = pl.DataFrame().sdtm.fetch_structure("TE")
        assert hasattr(ns, "_domain_meta")
        assert ns._domain_meta["domain"] == "TE"
        mock_fetch.assert_not_called()

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_fetch_falls_back_to_api_for_other_ig_versions(self, mock_fetch):
        ns = pl.DataFrame().sdtm.fetch_structure("TE", ig_version="3-3")
        assert ns._domain_meta["domain"] == "TE"
        mock_fetch.assert_called_once_with("TE", "3-3")

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_fetch_saves_yaml(self, mock_fetch, tmp_path):
        cache_file = tmp_path / "te_structure.yaml"
        ns = pl.DataFrame().sdtm.fetch_structure("TE", save_to=cache_file)
        assert cache_file.exists()
        assert ns._domain_meta["domain"] == "TE"

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain")
    def test_fetch_cache_first(self, mock_fetch, tmp_path):
        """Pre-existing YAML file → no API call."""
        cache_file = tmp_path / "te_structure.yaml"
        import yaml

        cache_file.write_text(yaml.dump(MOCK_TE_META))

        ns = pl.DataFrame().sdtm.fetch_structure("TE", save_to=cache_file)
        mock_fetch.assert_not_called()
        assert ns._domain_meta["domain"] == "TE"

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain")
    def test_reconciliation_warns_on_missing_required(self, mock_fetch):
        """IG with extra required variable → UserWarning."""
        meta_with_extra = {
            **MOCK_TE_META,
            "variables": MOCK_TE_META["variables"]
            + [
                {
                    "name": "TESEQ",
                    "label": "Sequence Number",
                    "type": "Integer",
                    "core": "Req",
                    "role": "",
                },
            ],
        }
        mock_fetch.return_value = meta_with_extra
        with pytest.warns(UserWarning, match="TESEQ"):
            # 3-3 bypasses the packaged 3-4 structures so the mock is reached
            pl.DataFrame().sdtm.fetch_structure("TE", ig_version="3-3")


# ================================================================== #
# Phase 6 — Protocol-Reference Pipelines                               #
# ================================================================== #


class TestProtocolReferencePipelines:
    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_te_pipeline(self, mock_fetch, te_rows):
        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TE")
            .study_header("CDISCPILOT01", "TE")
            .add_elements(te_rows)
            .to_frame()
        )
        assert result.shape[0] == 3
        assert result["STUDYID"][0] == "CDISCPILOT01"
        assert result["DOMAIN"][0] == "TE"
        assert result["ETCD"].to_list() == ["SCRN", "TRT", "FU"]
        assert "EPOCH" not in result.columns  # not an SDTMIG 3.4 TE variable

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_ta_pipeline(self, mock_fetch, ta_rows, te_rows):
        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TA")
            .study_header("CDISCPILOT01", "TA")
            .add_arms(ta_rows, te=te_rows)
            .to_frame()
        )
        assert result.shape[0] == 3
        assert result["STUDYID"][0] == "CDISCPILOT01"
        assert result["ARMCD"].to_list() == ["PBO", "PBO", "PBO"]
        assert result["TAETORD"].to_list() == [1, 2, 3]

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_ta_pipeline_fk_fails(self, mock_fetch, te_rows):
        """TA with bogus ETCD should raise when te= is provided."""
        bad_arms = TrialArms(
            arms=[
                TrialArm(
                    armcd="PBO",
                    arm="Placebo",
                    taetord=1,
                    etcd="NOPE",
                    element="Bad",
                    epoch=Epoch.SCREENING,
                ),
            ]
        )
        with pytest.raises(ValueError, match="not found in TE"):
            (
                pl.DataFrame()
                .sdtm.fetch_structure("TA")
                .study_header("CDISCPILOT01", "TA")
                .add_arms(bad_arms, te=te_rows)
            )

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_tv_pipeline(self, mock_fetch, tv_rows):
        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TV")
            .study_header("CDISCPILOT01", "TV")
            .add_visits(tv_rows)
            .to_frame()
        )
        assert result.shape[0] == 4
        assert result["VISITNUM"].to_list() == [1, 2, 3, 4]

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_ts_pipeline(self, mock_fetch, ts_rows):
        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TS")
            .study_header("CDISCPILOT01", "TS")
            .add_parameters(ts_rows)
            .to_frame()
        )
        assert result.shape[0] == 3
        assert "TSPARMCD" in result.columns

    @patch("fleet.sdtm._tdd_mixin.TrialDesignMixin._fetch_ig_domain", return_value=MOCK_TE_META)
    def test_ti_pipeline(self, mock_fetch, ti_rows):
        result = (
            pl.DataFrame()
            .sdtm.fetch_structure("TI")
            .study_header("CDISCPILOT01", "TI")
            .add_criteria(ti_rows)
            .to_frame()
        )
        assert result.shape[0] == 2
        assert result["IECAT"].to_list() == ["INCLUSION", "EXCLUSION"]


# ================================================================== #
# Phase 7 — Subject-Level Verbs                                        #
# ================================================================== #


class TestStudyDay:
    def test_basic_study_day(self):
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ SVSTDTC    ┆ RFSTDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-05 ┆ 2014-01-02 │
│ 2014-01-01 ┆ 2014-01-02 │
│ 2013-12-30 ┆ 2014-01-02 │
└────────────┴────────────┘
""")
        result = raw.sdtm.duration("SVSTDY", start="RFSTDTC", end="SVSTDTC").to_frame()
        assert "SVSTDY" in result.columns
        # 2014-01-05 - 2014-01-02 = 3 days, >= 0 so +1 = 4
        assert result["SVSTDY"][0] == 4
        # 2014-01-01 - 2014-01-02 = -1 day, negative so no +1 = -1
        assert result["SVSTDY"][1] == -1
        # 2013-12-30 - 2014-01-02 = -3 days, negative so no +1 = -3
        assert result["SVSTDY"][2] == -3


class TestStudyDayCDISC:
    """Verify CDISC study day convention: no day 0."""

    def test_ref_date_is_day_1(self):
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ DTC        ┆ REF        │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-02 ┆ 2014-01-02 │
└────────────┴────────────┘
""")
        result = raw.sdtm.duration("DY", start="REF", end="DTC").to_frame()
        # Same day: diff=0, >=0 so +1 → day 1
        assert result["DY"][0] == 1

    def test_day_before_ref_is_minus_1(self):
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ DTC        ┆ REF        │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-01 ┆ 2014-01-02 │
└────────────┴────────────┘
""")
        result = raw.sdtm.duration("DY", start="REF", end="DTC").to_frame()
        # Diff = -1, negative so no +1 → -1
        assert result["DY"][0] == -1


class TestEpochAssign:
    def test_basic_epoch_assignment(self):
        raw = pl.from_repr("""\
┌────────────┐
│ SVSTDTC    │
│ ---        │
│ str        │
╞════════════╡
│ 2014-01-05 │
│ 2014-02-01 │
│ 2014-05-01 │
└────────────┘
""")
        result = raw.sdtm.epoch_assign(
            "EPOCH",
            date_col="SVSTDTC",
            epoch_ranges=[
                {"start": "2014-01-01", "end": "2014-01-15", "epoch": "SCREENING"},
                {"start": "2014-01-16", "end": "2014-04-15", "epoch": "TREATMENT"},
                {"start": "2014-04-16", "end": "2014-12-31", "epoch": "FOLLOW-UP"},
            ],
        ).to_frame()
        assert result["EPOCH"].to_list() == ["SCREENING", "TREATMENT", "FOLLOW-UP"]

    def test_no_match_returns_null(self):
        raw = pl.from_repr("""\
┌────────────┐
│ DTC        │
│ ---        │
│ str        │
╞════════════╡
│ 2020-01-01 │
└────────────┘
""")
        result = raw.sdtm.epoch_assign(
            "EPOCH",
            date_col="DTC",
            epoch_ranges=[
                {"start": "2014-01-01", "end": "2014-12-31", "epoch": "SCREENING"},
            ],
        ).to_frame()
        assert result["EPOCH"][0] is None


class TestElementBoundaries:
    def test_basic_boundaries(self):
        raw = pl.from_repr("""\
┌─────────┬──────┬────────────────┬─────────────────┬─────────────────┐
│ USUBJID ┆ ETCD ┆ screening_date ┆ first_dose_date ┆ last_visit_date │
│ ---     ┆ ---  ┆ ---            ┆ ---             ┆ ---             │
│ str     ┆ str  ┆ str            ┆ str             ┆ str             │
╞═════════╪══════╪════════════════╪═════════════════╪═════════════════╡
│ S01     ┆ SCRN ┆ 2014-01-01     ┆ 2014-01-15      ┆ 2014-05-01      │
│ S01     ┆ TRT  ┆ 2014-01-01     ┆ 2014-01-15      ┆ 2014-05-01      │
│ S01     ┆ FU   ┆ 2014-01-01     ┆ 2014-01-15      ┆ 2014-05-01      │
└─────────┴──────┴────────────────┴─────────────────┴─────────────────┘
""")
        result = raw.sdtm.element_boundaries(
            "SESTDTC",
            "SEENDTC",
            milestones={
                "SCRN": "screening_date",
                "TRT": "first_dose_date",
                "FU": "last_visit_date",
            },
        ).to_frame()
        assert "SESTDTC" in result.columns
        assert "SEENDTC" in result.columns
        # SCRN start = screening_date, SCRN end = next element's start (TRT's first_dose_date)
        assert result["SESTDTC"][0] == "2014-01-01"
        assert result["SEENDTC"][0] == "2014-01-15"


class TestVisitMap:
    def test_basic_visit_mapping(self, tv_rows):
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ SVSTDTC    ┆ RFSTDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-03 ┆ 2014-01-01 │
│ 2014-01-15 ┆ 2014-01-01 │
└────────────┴────────────┘
""")
        result = raw.sdtm.visit_map(
            "VISITNUM", "VISIT", date_col="SVSTDTC", planned_visits=tv_rows, ref_date="RFSTDTC"
        ).to_frame()
        assert "VISITNUM" in result.columns
        assert "VISIT" in result.columns
        # Day 3 should map to Visit 1 (VISITDY=1, diff=2) vs Visit 2 (VISITDY=14, diff=11)
        assert result["VISITNUM"][0] == 1
        # Day 15 should map to Visit 2 (VISITDY=14, diff=1)
        assert result["VISITNUM"][1] == 2

    def test_equidistant_tie_resolves_to_earlier_visitnum(self, tv_rows):
        # tv_rows: VISITDY 1 and 14 → day 8 is equidistant (diff 7 / 7 with
        # the no-day-zero shift: 2014-01-08 is day 8).
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ SVSTDTC    ┆ RFSTDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-08 ┆ 2014-01-01 │
└────────────┴────────────┘
""")
        result = raw.sdtm.visit_map(
            "VISITNUM", "VISIT", date_col="SVSTDTC", planned_visits=tv_rows, ref_date="RFSTDTC"
        ).to_frame()
        # 8 - 1 = 7 vs 14 - 8 = 6 → visit 2 wins outright; shift the date to
        # the true midpoint instead: day 7.5 does not exist, so use VISITDY
        # 1/15 spacing via a custom TV to construct an exact tie.
        assert result["VISITNUM"][0] == 2

        tv = pl.from_repr("""\
┌──────────┬───────┬─────────┐
│ VISITNUM ┆ VISIT ┆ VISITDY │
│ ---      ┆ ---   ┆ ---     │
│ i64      ┆ str   ┆ i64     │
╞══════════╪═══════╪═════════╡
│ 1        ┆ V1    ┆ 1       │
│ 2        ┆ V2    ┆ 15      │
└──────────┴───────┴─────────┘
""")
        tie = pl.from_repr("""\
┌────────────┬────────────┐
│ SVSTDTC    ┆ RFSTDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-08 ┆ 2014-01-01 │
└────────────┴────────────┘
""")
        result = tie.sdtm.visit_map(
            "VISITNUM", "VISIT", date_col="SVSTDTC", planned_visits=tv, ref_date="RFSTDTC"
        ).to_frame()
        # Day 8 is exactly 7 days from both VISITDY 1 and 15 → earlier VISITNUM wins.
        assert result["VISITNUM"][0] == 1

    def test_tolerance_window_boundaries_inclusive(self, tv_rows):
        tv = pl.from_repr("""\
┌──────────┬──────────┬─────────┐
│ VISITNUM ┆ VISIT    ┆ VISITDY │
│ ---      ┆ ---      ┆ ---     │
│ i64      ┆ str      ┆ i64     │
╞══════════╪══════════╪═════════╡
│ 1        ┆ Baseline ┆ 10      │
└──────────┴──────────┴─────────┘
""")
        # SVSTDTC: days 7, 13, 14 relative to 2014-01-01 (no-day-zero: +1)
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ SVSTDTC    ┆ RFSTDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2014-01-07 ┆ 2014-01-01 │
│ 2014-01-13 ┆ 2014-01-01 │
│ 2014-01-14 ┆ 2014-01-01 │
└────────────┴────────────┘
""")
        result = raw.sdtm.visit_map(
            "VISITNUM",
            "VISIT",
            date_col="SVSTDTC",
            planned_visits=tv,
            ref_date="RFSTDTC",
            tolerance={"before": 3, "after": 3},
        ).to_frame()
        # Day 7 (3 before) and day 13 (3 after) sit ON the boundary → mapped;
        # day 14 (4 after) is outside → unscheduled 1.1 (c2-950), not force-mapped.
        assert result["VISITNUM"].to_list() == [1, 1, 1.1]
        assert result["VISIT"][2] == "UNSCHEDULED 1.1"

    def test_unparsable_date_maps_to_null_not_arbitrary_visit(self, tv_rows):
        raw = pl.from_repr("""\
┌────────────┬────────────┐
│ SVSTDTC    ┆ RFSTDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ NOT-A-DATE ┆ 2014-01-01 │
│ 2014-01-15 ┆ 2014-01-01 │
└────────────┴────────────┘
""")
        result = raw.sdtm.visit_map(
            "VISITNUM", "VISIT", date_col="SVSTDTC", planned_visits=tv_rows, ref_date="RFSTDTC"
        ).to_frame()
        assert result["VISITNUM"][0] is None
        assert result["VISIT"][0] is None
        assert result["VISITNUM"][1] == 2


# ================================================================== #
# Phase 8 — Mermaid Parser                                            #
# ================================================================== #


class TestMermaidParser:
    def test_linear_flowchart(self):
        mermaid = """
            flowchart TD
            subgraph SCR[SCREENING]
                SCRN["Screening<br/>P14D"]
            end
            subgraph TRT[TREATMENT]
                TREAT["Treatment<br/>P84D"]
            end
            subgraph FU[FOLLOW-UP]
                FOLL["Follow-up<br/>P28D"]
            end
            SCRN --> TREAT
            TREAT --> FOLL
        """
        te, ta = parse_trial_design(mermaid)
        assert len(te.elements) == 3
        etcds = {e.etcd for e in te.elements}
        assert "SCRN" in etcds
        assert "TREAT" in etcds or "TREAT" in etcds
        assert "FOLL" in etcds

    def test_branching_flowchart(self):
        mermaid = """
            flowchart TD
            subgraph SCR[SCREENING]
                SCRN["Screening<br/>P14D"]
            end
            subgraph TRT[TREATMENT]
                DRUG["Drug<br/>P84D"]
                PBO["Placebo<br/>P84D"]
            end
            SCRN -->|DRUG_ARM| DRUG
            SCRN -->|PBO_ARM| PBO
        """
        te, ta = parse_trial_design(mermaid)
        # Should have at least SCRN + DRUG + PBO elements
        assert len(te.elements) >= 3
        # Should have at least 2 arms
        arm_codes = {a.armcd for a in ta.arms}
        assert len(arm_codes) >= 2

    def test_elements_have_epochs(self):
        mermaid = """
            flowchart TD
            subgraph SCR[SCREENING]
                SCRN["Screening<br/>P14D"]
            end
            subgraph TRT[TREATMENT]
                TREAT["Treatment<br/>P84D"]
            end
            SCRN --> TREAT
        """
        te, ta = parse_trial_design(mermaid)
        for elem in te.elements:
            if elem.etcd == "SCRN":
                assert elem.epoch == Epoch.SCREENING

    def test_durations_extracted(self):
        mermaid = """
            flowchart TD
            subgraph TRT[TREATMENT]
                DRUG["Drug<br/>P84D"]
                PLAC["Placebo<br/>P28D"]
            end
            DRUG --> PLAC
        """
        te, ta = parse_trial_design(mermaid)
        drug = next((e for e in te.elements if e.etcd == "DRUG"), None)
        assert drug is not None
        assert drug.tedur == "P84D"


# ================================================================== #
# Regression — Existing SDTM functionality                             #
# ================================================================== #


class TestSDTMRegression:
    """Ensure TDD mixin doesn't break existing SDTM namespace verbs."""

    def test_assign_no_ct(self):
        raw = pl.from_repr("""\
┌────────────────┐
│ patient_number │
│ ---            │
│ str            │
╞════════════════╡
│ 01-001         │
└────────────────┘
""")
        result = raw.sdtm.assign("USUBJID", source="patient_number").to_frame()
        assert result["USUBJID"][0] == "01-001"

    def test_hardcode_no_ct(self):
        raw = pl.from_repr("""\
┌─────┐
│ x   │
│ --- │
│ i64 │
╞═════╡
│ 1   │
│ 2   │
│ 3   │
└─────┘
""")
        result = raw.sdtm.assign("DOMAIN", value="DM").to_frame()
        assert result["DOMAIN"].to_list() == ["DM", "DM", "DM"]

    def test_chain_multiple_verbs(self):
        raw = pl.from_repr("""\
┌────────────────┬─────────┐
│ patient_number ┆ site_id │
│ ---            ┆ ---     │
│ str            ┆ str     │
╞════════════════╪═════════╡
│ 01-001         ┆ 701     │
│ 01-002         ┆ 702     │
└────────────────┴─────────┘
""")
        result = (
            raw.sdtm.assign("USUBJID", source="patient_number")
            .assign("SITEID", source="site_id")
            .assign("DOMAIN", value="DM")
            .to_frame()
        )
        assert set(result.columns) >= {"USUBJID", "SITEID", "DOMAIN", "patient_number", "site_id"}

    def test_to_frame_produces_dataframe(self):
        raw = pl.from_repr("""\
┌─────┐
│ x   │
│ --- │
│ i64 │
╞═════╡
│ 1   │
└─────┘
""")
        result = raw.sdtm.to_frame()
        assert isinstance(result, pl.DataFrame)


def test_epoch_holds_the_13_c99079_terms_and_not_the_codelist_code():
    """c1-589: the codelist code is metadata, not a 14th epoch term."""
    values = [m.value for m in Epoch]
    assert "C99079" not in values
    assert len(values) == 13
    assert Epoch._concept_id == "C99079"
