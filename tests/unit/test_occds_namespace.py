"""Unit tests for the ADaM OCCDS Polars namespace extension (df.adam.occds)."""

import polars as pl
import pytest

import fleet  # noqa: F401 — triggers namespace registration
from fleet.core.exceptions import DerivationError


@pytest.fixture
def ae_frame():
    """Minimal AE SDTM-like event frame."""
    return pl.from_repr("""\
┌─────────┬───────────┬──────────┬──────────┬────────────┬────────────┬────────────┬────────────┐
│ USUBJID ┆ AETERM    ┆ AEBODSYS ┆ AESEV    ┆ AESTDTC    ┆ AEENDTC    ┆ TRTSDT     ┆ TRTEDT     │
│ ---     ┆ ---       ┆ ---      ┆ ---      ┆ ---        ┆ ---        ┆ ---        ┆ ---        │
│ str     ┆ str       ┆ str      ┆ str      ┆ str        ┆ str        ┆ str        ┆ str        │
╞═════════╪═══════════╪══════════╪══════════╪════════════╪════════════╪════════════╪════════════╡
│ 01-001  ┆ Headache  ┆ Nervous  ┆ MILD     ┆ 2024-01-15 ┆ 2024-01-17 ┆ 2024-01-10 ┆ 2024-03-10 │
│ 01-001  ┆ Nausea    ┆ GI       ┆ SEVERE   ┆ 2024-01-20 ┆ null       ┆ 2024-01-10 ┆ 2024-03-10 │
│ 01-001  ┆ Fatigue   ┆ General  ┆ MODERATE ┆ 2024-01-25 ┆ 2024-01-26 ┆ 2024-01-10 ┆ 2024-03-10 │
│ 01-002  ┆ Dizziness ┆ Nervous  ┆ MILD     ┆ 2024-01-16 ┆ 2024-01-18 ┆ 2024-01-11 ┆ 2024-03-11 │
└─────────┴───────────┴──────────┴──────────┴────────────┴────────────┴────────────┴────────────┘
""")


class TestBaseVerbs:
    def test_source(self, ae_frame):
        result = ae_frame.adam.occds.source("USUBJID").to_frame()
        assert "USUBJID" in result.columns

    def test_assigned(self, ae_frame):
        result = ae_frame.adam.occds.assign("STUDYID", value="TEST01").to_frame()
        assert result["STUDYID"].to_list() == ["TEST01"] * 4

    def test_derivation(self, ae_frame):
        result = ae_frame.adam.occds.derivation(
            "AETERM2", expression='pl.col("AETERM").str.to_uppercase()'
        ).to_frame()
        assert result["AETERM2"][0] == "HEADACHE"

    def test_whereclauses(self, ae_frame):
        result = ae_frame.adam.occds.whereclauses(where='pl.col("AESEV") == "MILD"').to_frame()
        assert result.height == 2

    def test_recode(self, ae_frame):
        result = ae_frame.adam.occds.recode(
            "AESEVN",
            source="AESEV",
            recode_map={"MILD": "1", "MODERATE": "2", "SEVERE": "3"},
        ).to_frame()
        assert result["AESEVN"][0] == "1"  # Headache=MILD
        assert result["AESEVN"][1] == "3"  # Nausea=SEVERE

    def test_rename(self, ae_frame):
        result = ae_frame.adam.occds.assign("AEDECOD", source="AETERM").to_frame()
        assert result["AEDECOD"].to_list() == ae_frame["AETERM"].to_list()

    def test_condderivation(self, ae_frame):
        result = ae_frame.adam.occds.case_when(
            "SEVGR",
            when=[
                {"condition": 'pl.col("AESEV") == "SEVERE"', "value": "HIGH"},
            ],
            else_="LOW",
        ).to_frame()
        # Only Nausea is SEVERE
        assert result["SEVGR"][1] == "HIGH"
        assert result["SEVGR"][0] == "LOW"


class TestSeq:
    def test_seq_starts_at_one(self, ae_frame):
        result = ae_frame.adam.occds.seq("ASEQ", by=["USUBJID"]).to_frame()
        rows_001 = result.filter(pl.col("USUBJID") == "01-001")
        assert sorted(rows_001["ASEQ"].to_list()) == [1, 2, 3]

    def test_seq_resets_per_subject(self, ae_frame):
        result = ae_frame.adam.occds.seq("ASEQ", by=["USUBJID"]).to_frame()
        rows_002 = result.filter(pl.col("USUBJID") == "01-002")
        assert rows_002["ASEQ"].to_list() == [1]


class TestFlagMax:
    def test_max_per_body_system(self, ae_frame):
        # Encode severity as numeric to use flag(criteria="max")
        sev_map = {"MILD": 1, "MODERATE": 2, "SEVERE": 3}
        df = ae_frame.with_columns(
            pl.col("AESEV").replace_strict(sev_map, default=0).alias("AESEVN")
        )
        result = df.adam.occds.flag(
            "ANL01FL",
            criteria="max",
            value_col="AESEVN",
            by=["USUBJID", "AEBODSYS"],
        ).to_frame()
        assert "ANL01FL" in result.columns
        # For 01-001 / Nervous system: only MILD (AESEVN=1) → flagged (it's the max for that group)
        nervous_001 = result.filter(
            (pl.col("USUBJID") == "01-001") & (pl.col("AEBODSYS") == "Nervous")
        )
        assert nervous_001["ANL01FL"][0] == "Y"

    def test_flag_max_non_worst_is_null(self, ae_frame):
        sev_map = {"MILD": 1, "MODERATE": 2, "SEVERE": 3}
        df = ae_frame.with_columns(
            pl.col("AESEV").replace_strict(sev_map, default=0).alias("AESEVN")
        )
        result = df.adam.occds.flag(
            "ANL01FL",
            criteria="max",
            value_col="AESEVN",
            by=["USUBJID"],
        ).to_frame()
        # SEVERE (AESEVN=3) is worst for 01-001; MILD rows should be null
        mild_001 = result.filter((pl.col("USUBJID") == "01-001") & (pl.col("AESEV") == "MILD"))
        assert mild_001["ANL01FL"][0] is None


class TestTreatmentEmergent:
    def test_on_treatment_flagged(self, ae_frame):
        result = ae_frame.adam.occds.treatment_emergent(
            "TRTEMFL",
            start_date="AESTDTC",
            end_date="AEENDTC",
            trtsdt="TRTSDT",
            trtedt="TRTEDT",
            end_window=0,
        ).to_frame()
        # All events start after TRTSDT and before TRTEDT
        assert all(f == "Y" for f in result["TRTEMFL"].to_list())

    def test_pre_treatment_not_flagged(self):
        df = pl.from_repr("""\
┌────────────┬────────────┬────────────┐
│ AESTDTC    ┆ TRTSDT     ┆ TRTEDT     │
│ ---        ┆ ---        ┆ ---        │
│ str        ┆ str        ┆ str        │
╞════════════╪════════════╪════════════╡
│ 2024-01-05 ┆ 2024-01-10 ┆ 2024-03-10 │
└────────────┴────────────┴────────────┘
""")
        result = df.adam.occds.treatment_emergent(
            "TRTEMFL",
            start_date="AESTDTC",
            end_date=None,
            trtsdt="TRTSDT",
            trtedt="TRTEDT",
            end_window=0,
        ).to_frame()
        assert result["TRTEMFL"][0] is None


class TestOnsetRecovery:
    """ADR-0082: the outcome decides, not the end date."""

    KEYS = {"start_date": "AESTDTC", "ref_date": "TRTSDT", "outcome_col": "AEOUT"}

    @pytest.mark.parametrize(("sequelae", "flag"), [(True, "Y"), (False, "N")])
    def test_each_outcome(self, sequelae, flag):
        outcomes = {
            "RECOVERED/RESOLVED": "Y",
            "RECOVERED/RESOLVED WITH SEQUELAE": flag,
            "RECOVERING/RESOLVING": "N",
            "NOT RECOVERED/NOT RESOLVED": "N",
            "FATAL": "N",
            "UNKNOWN": None,
            " ": None,
            None: None,
        }
        ae = pl.DataFrame({"AEOUT": list(outcomes)}, schema={"AEOUT": pl.String}).with_columns(
            AESTDTC=pl.lit("2024-01-12"), AEENDTC=pl.lit("2024-01-20"), TRTSDT=pl.lit("2024-01-10")
        )
        out = ae.adam.occds.onset_recovery("RCVRYFL", **self.KEYS, sequelae_recovered=sequelae)
        assert out.to_frame()["RCVRYFL"].to_list() == list(outcomes.values())

    def test_an_onset_that_is_not_on_or_after_the_reference_is_missing(self):
        ae = pl.from_repr("""
        ┌──────────────────┬────────────────────┬────────────┐
        │ AESTDTC          ┆ AEOUT              ┆ TRTSDT     │
        │ ---              ┆ ---                ┆ ---        │
        │ str              ┆ str                ┆ str        │
        ╞══════════════════╪════════════════════╪════════════╡
        │ 2024-01-10       ┆ RECOVERED/RESOLVED ┆ 2024-01-10 │
        │ 2024-01-10T08:00 ┆ FATAL              ┆ 2024-01-10 │
        │ 2024-01-05       ┆ RECOVERED/RESOLVED ┆ 2024-01-10 │
        │ 2024-01          ┆ RECOVERED/RESOLVED ┆ 2024-01-10 │
        │ null             ┆ FATAL              ┆ 2024-01-10 │
        └──────────────────┴────────────────────┴────────────┘
        """)
        out = ae.adam.occds.onset_recovery("RCVRYFL", **self.KEYS, sequelae_recovered=True)
        assert out.to_frame()["RCVRYFL"].to_list() == ["Y", "N", None, None, None]

    def test_a_text_outside_the_codelist_raises(self):
        ae = pl.DataFrame({"AESTDTC": ["2024-01-12"], "TRTSDT": ["2024-01-10"], "AEOUT": ["OK"]})
        with pytest.raises(DerivationError, match=r"\['OK'\], not a term of CDISC CT C66768"):
            ae.adam.occds.onset_recovery("RCVRYFL", **self.KEYS, sequelae_recovered=True)
