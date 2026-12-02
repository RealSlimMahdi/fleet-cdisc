"""The lineage follows the frame that ``to_frame()`` returns (ADR-0079, LIN-F04, #218)."""

import dataclasses
import gc
import warnings

import polars as pl
import pytest
import yaml

import fleet  # noqa: F401 — triggers namespace registration
from fleet.core.dag import PipelineDAG, PipelineNode
from fleet.core.derivation import derivation
from fleet.core.exceptions import VerbUsageError
from fleet.core.lineage import _FRAMES, NATIVE_VERB, frame_lineage_of, lineage_of

BMIGR1 = "pl.when(pl.col('BMIBL') >= 30).then(pl.lit('Obese')).otherwise(pl.lit('Not obese'))"


@pytest.fixture
def dm() -> pl.DataFrame:
    return pl.from_repr("""\
┌─────────┬─────────┬────────┬────────┐
│ STUDYID ┆ USUBJID ┆ HEIGHT ┆ WEIGHT │
│ ---     ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str     ┆ f64    ┆ f64    │
╞═════════╪═════════╪════════╪════════╡
│ S1      ┆ S1-001  ┆ 170.0  ┆ 70.0   │
│ S1      ┆ S1-002  ┆ 160.0  ┆ 82.0   │
└─────────┴─────────┴────────┴────────┘
""")


@pytest.fixture
def raw_dm() -> pl.DataFrame:
    return pl.from_repr("""\
┌─────────┬─────┐
│ subject ┆ sex │
│ ---     ┆ --- │
│ str     ┆ str │
╞═════════╪═════╡
│ 1       ┆ M   │
└─────────┴─────┘
""")


@pytest.fixture
def ae() -> pl.DataFrame:
    return pl.from_repr("""\
┌─────────┬──────────┬────────────┐
│ USUBJID ┆ AETERM   ┆ AESTDTC    │
│ ---     ┆ ---      ┆ ---        │
│ str     ┆ str      ┆ str        │
╞═════════╪══════════╪════════════╡
│ S1-001  ┆ HEADACHE ┆ 2024-01-12 │
│ S1-001  ┆ NAUSEA   ┆ 2024-01-10 │
│ S1-002  ┆ RASH     ┆ 2024-02-03 │
└─────────┴──────────┴────────────┘
""")


@pytest.fixture
def base(dm):
    """The first chain: BMIBL from HEIGHT and WEIGHT."""
    return dm.adam.bmi("BMIBL", weight="WEIGHT", height="HEIGHT")


def _entries(text: str) -> dict:
    return {v["name"]: v for v in yaml.safe_load(text)["datasets"][0]["variables"]}


def _spec(ns, **kwargs) -> str:
    """The define.yaml of *ns*; the stub warning is not the subject of these tests."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return ns.to_spec_yaml(**kwargs)


def _names(obj) -> list[str]:
    return [node.name for node in lineage_of(obj)]


class TestANewChainContinuesTheLineage:
    def test_the_frame_of_to_frame_carries_the_lineage(self, base):
        adsl = base.to_frame()
        assert _names(adsl) == ["BMIBL"]
        assert frame_lineage_of(adsl).standard == "adam"

    def test_a_new_chain_on_that_frame_starts_with_its_records(self, base):
        adsl = base.to_frame()
        chain = adsl.adam.derivation("BMIGR1", expression=BMIGR1)
        assert _names(chain) == ["BMIBL", "BMIGR1"]
        assert _names(chain.to_frame()) == ["BMIBL", "BMIGR1"]

    def test_two_chains_write_the_define_of_one_chain(self, dm, base):
        one = base.derivation("BMIGR1", expression=BMIGR1)
        two = base.to_frame().adam.derivation("BMIGR1", expression=BMIGR1)
        kwargs = {"dataset": "ADSL", "predecessor": ("DM", dm)}
        assert _spec(two, **kwargs) == _spec(one, **kwargs)

    def test_the_define_keeps_the_method_of_the_first_chain(self, dm, base):
        chain = base.to_frame().adam.derivation("BMIGR1", expression=BMIGR1)
        entries = _entries(chain.to_spec_yaml(dataset="ADSL", predecessor=("DM", dm)))
        assert entries["BMIBL"]["derivation"] == {
            "algorithm": "bmi",
            "weight": "WEIGHT",
            "height": "HEIGHT",
        }
        assert entries["HEIGHT"]["predecessor"] == "DM.HEIGHT"

    def test_the_define_of_two_chains_replays_on_the_first_frame(self, dm, base, tmp_path):
        built = base.to_frame().adam.derivation("BMIGR1", expression=BMIGR1)
        path = tmp_path / "define.yaml"
        built.to_spec_yaml(dataset="ADSL", path=path)
        replayed = dm.adam.from_spec(path, dataset="ADSL")
        assert replayed.to_frame().equals(built.to_frame())
        assert replayed.to_spec_yaml(dataset="ADSL") == built.to_spec_yaml(dataset="ADSL")

    def test_a_row_step_of_the_first_chain_keeps_its_place(self, base):
        first = base.whereclauses(where="HEIGHT > 165")
        one = first.derivation("BMIGR1", expression=BMIGR1)
        two = first.to_frame().adam.derivation("BMIGR1", expression=BMIGR1)
        assert "row_steps" in _spec(two, dataset="ADSL")
        assert _spec(two, dataset="ADSL") == _spec(one, dataset="ADSL")

    def test_three_chains_keep_every_record(self, base):
        second = base.to_frame().adam.derivation("BMIGR1", expression=BMIGR1).to_frame()
        third = second.adam.assign("SAFFL", value="Y")
        assert _names(third) == ["BMIBL", "BMIGR1", "SAFFL"]

    def test_the_trail_gives_the_chain_of_each_record(self, base, capsys):
        base.to_frame().adam.derivation("BMIGR1", expression=BMIGR1).trail()
        out = capsys.readouterr().out
        assert "Chain" in out
        rows = [line for line in out.splitlines() if "BMI" in line]
        assert rows[0].split("┆")[-1].strip(" │") == "1"
        assert rows[1].split("┆")[-1].strip(" │") == "2"

    def test_the_trail_of_one_chain_has_no_chain_column(self, base, capsys):
        base.trail()
        assert "Chain" not in capsys.readouterr().out

    def test_write_parquet_returns_a_frame_with_the_lineage(self, base, tmp_path):
        adsl = base.write_parquet(tmp_path / "adsl.parquet")
        assert _names(adsl) == ["BMIBL"]

    def test_a_chain_with_no_records_gets_no_chain_number(self, base, capsys):
        empty = base.to_frame().adam.to_frame()  # the second chain records nothing
        empty.adam.derivation("BMIGR1", expression=BMIGR1).trail()
        rows = [line for line in capsys.readouterr().out.splitlines() if "BMI" in line]
        assert [row.split("┆")[-1].strip(" │") for row in rows] == ["1", "2"]

    def test_an_sdtm_chain_continues_an_sdtm_frame(self, raw_dm):
        dm = raw_dm.sdtm.assign("DOMAIN", value="DM").assign("USUBJID", source="subject").to_frame()
        chain = dm.sdtm.assign("SEX", source="sex")
        assert _names(chain) == ["DOMAIN", "USUBJID", "SEX"]
        # The chain has no name of its own: it continues the dataset of the first chain.
        assert yaml.safe_load(_spec(chain))["datasets"][0]["name"] == "DM"


class TestARecordOfAnEarlierChainDoesNotChange:
    def test_a_variable_derived_again_has_two_records_in_order(self, base):
        adsl = base.to_frame()
        again = adsl.adam.derivation("BMIBL", expression="pl.col('BMIBL').round(1)")
        first, second = lineage_of(again)
        assert (first.verb, second.verb) == ("bmi", "derivation")
        assert first is lineage_of(adsl)[0]

    def test_a_new_chain_does_not_change_the_lineage_of_its_frame(self, base):
        adsl = base.to_frame()
        adsl.adam.derivation("BMIGR1", expression=BMIGR1).to_frame()
        assert _names(adsl) == ["BMIBL"]

    def test_two_chains_on_one_frame_share_no_later_record(self, base):
        adsl = base.to_frame()
        left = adsl.adam.assign("SAFFL", value="Y")
        right = adsl.adam.assign("ITTFL", value="Y")
        assert _names(left) == ["BMIBL", "SAFFL"]
        assert _names(right) == ["BMIBL", "ITTFL"]

    def test_a_record_is_frozen(self, base):
        node = lineage_of(base)[0]
        with pytest.raises(dataclasses.FrozenInstanceError):
            node.verb = "assign"

    def test_a_pin_read_goes_to_its_own_row_not_to_an_earlier_record(self, dm, base, capsys):
        adsl_ref = dm.with_columns(BMIBL=pl.lit(22.0))
        frame = base.to_frame().drop("BMIBL")
        chain = frame.adam.resume(base).pin("ADSL", adsl_ref).join_adsl("BMIBL")
        first = lineage_of(chain)[0]
        assert first is lineage_of(base)[0]
        assert first.pin_sources == []
        chain.trail()
        out = capsys.readouterr().out
        assert "ADSL.BMIBL [carry_forward]" in out
        assert "WEIGHT, HEIGHT" in out


class TestAPolarsStepAndResume:
    @pytest.mark.parametrize(
        "step",
        [
            lambda df: df.filter(pl.col("HEIGHT") > 165),
            lambda df: df.sort("WEIGHT"),
            lambda df: df.with_columns(CUSTFL=pl.lit("Y")),
            lambda df: df.select("USUBJID", "BMIBL"),
            lambda df: df.join(df.select("USUBJID"), on="USUBJID"),
            lambda df: df.rename({"BMIBL": "BMI"}),
            lambda df: df.head(1),
            lambda df: df.clone(),
        ],
        ids=["filter", "sort", "with_columns", "select", "join", "rename", "head", "clone"],
    )
    def test_a_polars_step_returns_a_frame_with_no_lineage(self, base, step):
        assert frame_lineage_of(step(base.to_frame())) is None

    def test_resume_gives_the_lineage_back(self, dm, base):
        frame = base.to_frame().filter(pl.col("HEIGHT") > 165).sort("USUBJID")
        assert _names(frame.adam.derivation("BMIGR1", expression=BMIGR1)) == ["BMIGR1"]
        chain = frame.adam.resume(base).derivation("BMIGR1", expression=BMIGR1)
        assert _names(chain) == ["BMIBL", "BMIGR1"]
        entries = _entries(_spec(chain, dataset="ADSL", predecessor=("DM", dm)))
        assert entries["BMIBL"]["derivation"]["algorithm"] == "bmi"

    def test_resume_reads_the_frame_of_to_frame(self, base):
        adsl = base.to_frame()
        chain = adsl.filter(pl.col("HEIGHT") > 165).adam.resume(adsl)
        assert _names(chain) == ["BMIBL"]

    def test_resume_on_the_frame_of_to_frame_changes_nothing(self, base):
        chain = base.to_frame().adam
        assert chain.resume(base) is chain

    def test_a_column_added_in_polars_is_a_stub_with_its_own_text(self, dm, base):
        frame = base.to_frame().with_columns(CUSTFL=pl.lit("Y"))
        chain = frame.adam.resume(base)
        custfl = lineage_of(chain)[-1]
        assert (custfl.name, custfl.verb, custfl.sources_declared) == ("CUSTFL", NATIVE_VERB, False)
        with pytest.warns(UserWarning, match=r"TODO stubs \(CUSTFL\)"):
            text = chain.to_spec_yaml(dataset="ADSL", predecessor=("DM", dm))
        entries = _entries(text)
        assert entries["CUSTFL"]["derivation"]["callable"] == "TODO_CUSTFL"
        assert entries["BMIBL"]["derivation"]["algorithm"] == "bmi"
        assert "# TODO: column CUSTFL was added or changed in native Polars" in text

    def test_a_column_with_another_type_loses_its_method(self, dm, base):
        frame = base.to_frame().with_columns(pl.col("BMIBL").round(0).cast(pl.Int64))
        chain = frame.adam.resume(base)
        assert [(n.name, n.verb) for n in lineage_of(chain)] == [
            ("BMIBL", "bmi"),
            ("BMIBL", NATIVE_VERB),
        ]
        entries = _entries(_spec(chain, dataset="ADSL", predecessor=("DM", dm)))
        assert entries["BMIBL"]["derivation"]["callable"] == "TODO_BMIBL"

    def test_a_frame_changed_in_place_gets_a_polars_record(self, base):
        adsl = base.to_frame()
        adsl.insert_column(0, pl.Series("CUSTFL", ["Y", "Y"]))
        assert [(n.name, n.verb) for n in lineage_of(adsl.adam)] == [
            ("BMIBL", "bmi"),
            ("CUSTFL", NATIVE_VERB),
        ]

    def test_with_no_resume_the_stub_names_resume(self, dm, base):
        frame = base.to_frame().with_columns(CUSTFL=pl.lit("Y"))
        text = _spec(frame.adam.adsl, dataset="ADSL", predecessor=("DM", dm))
        assert "# TODO: BMIBL is not a column of DM." in text
        assert "start this chain with .resume(" in text

    def test_resume_works_on_a_sub_namespace(self, base):
        frame = base.to_frame().sort("USUBJID")
        chain = frame.adam.adsl.resume(base).assign("SAFFL", value="Y")
        assert _names(chain) == ["BMIBL", "SAFFL"]

    def test_resume_is_the_first_verb(self, base):
        frame = base.to_frame().sort("USUBJID")
        with pytest.raises(VerbUsageError, match="first verb of a chain"):
            frame.adam.assign("SAFFL", value="Y").resume(base)

    def test_resume_after_a_pin_is_the_first_verb(self, dm, base):
        frame = base.to_frame().sort("USUBJID")
        assert _names(frame.adam.pin("DM", dm).resume(base)) == ["BMIBL"]

    def test_resume_refuses_a_frame_with_no_lineage(self, base):
        frame = base.to_frame().sort("USUBJID")
        with pytest.raises(VerbUsageError, match="carries no lineage"):
            frame.adam.resume(frame)

    def test_resume_refuses_the_other_standard(self, dm, base):
        with pytest.raises(VerbUsageError, match="earlier chain is ADaM and this chain is SDTM"):
            dm.sdtm.resume(base)

    def test_resume_refuses_another_object(self, dm):
        with pytest.raises(VerbUsageError, match="not str"):
            dm.adam.resume("ADSL")

    def test_resume_refuses_to_replace_the_lineage_of_the_frame(self, dm, base):
        other = dm.adam.assign("SAFFL", value="Y")
        with pytest.raises(VerbUsageError, match="Another lineage cannot replace it"):
            base.to_frame().adam.resume(other)

    def test_a_second_resume_with_another_chain_is_refused(self, dm, base):
        other = dm.adam.assign("SAFFL", value="Y")
        frame = base.to_frame().sort("USUBJID")
        with pytest.raises(VerbUsageError, match="from an earlier resume"):
            frame.adam.resume(base).resume(other)


ASTDT = "pl.col('AESTDTC').str.to_date()"


class TestADatasetBuiltOnAnotherDataset:
    """ADTTE on the frame of ADAE: the records of ADAE are not the method of ADTTE."""

    @pytest.fixture
    def adae(self, ae) -> pl.DataFrame:
        """An ADAE frame from a chain with no dataset name."""
        return ae.adam.derivation("ASTDT", expression=ASTDT).to_frame()

    @pytest.fixture
    def named_adae(self, ae) -> pl.DataFrame:
        """An ADAE frame from a chain that names its dataset."""
        return ae.adam("ADAE").derivation("ASTDT", expression=ASTDT).to_frame()

    def test_an_adam_chain_on_an_sdtm_frame_starts_a_new_dataset(self, raw_dm):
        dm = raw_dm.sdtm.assign("USUBJID", source="subject").to_frame()
        assert _names(dm) == ["USUBJID"]
        assert _names(dm.adam) == []

    def test_the_predecessor_frame_keeps_its_own_records(self, adae):
        chain = adae.adam.assign("CNSR", value=0)
        assert _names(chain) == ["ASTDT", "CNSR"]
        entries = _entries(chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", adae)))
        assert entries["ASTDT"] == {
            "name": "ASTDT",
            "label": "ASTDT",
            "type": "date",
            "origin": "Predecessor",
            "predecessor": "ADAE.ASTDT",
        }
        assert entries["CNSR"]["derivation"] == {"algorithm": "assign", "value": 0}

    def test_the_pinned_predecessor_keeps_its_own_records(self, adae):
        chain = adae.adam.pin("ADAE", adae).assign("CNSR", value=0)
        entries = _entries(chain.to_spec_yaml(dataset="ADTTE", predecessor="ADAE"))
        assert entries["ASTDT"]["predecessor"] == "ADAE.ASTDT"

    def test_a_chain_between_the_predecessor_and_the_define_is_kept(self, adae):
        middle = adae.adam.assign("CNSR", value=0).to_frame()
        chain = middle.adam.assign("EVNTDESC", value="AE")
        entries = _entries(chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", adae)))
        assert entries["ASTDT"]["predecessor"] == "ADAE.ASTDT"
        assert entries["CNSR"]["derivation"]["algorithm"] == "assign"
        assert entries["EVNTDESC"]["derivation"]["algorithm"] == "assign"

    def test_a_predecessor_with_a_row_step_and_no_record_keeps_its_row_step(self, ae):
        adae = ae.adam.whereclauses(where="AETERM != 'RASH'").to_frame()
        chain = adae.adam.assign("CNSR", value=0)
        text = chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", adae))
        assert "row_steps" not in yaml.safe_load(text)["datasets"][0]

    def test_a_column_the_predecessor_joined_from_adsl_is_its_column(self, ae):
        adsl = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ TRTSDT     │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1-001  ┆ 2024-01-09 │
│ S1-002  ┆ 2024-02-01 │
└─────────┴────────────┘
""")
        adae = ae.adam.pin("ADSL", adsl).join_adsl("TRTSDT").to_frame()
        chain = adae.adam.assign("CNSR", value=0)
        entries = _entries(chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", adae)))
        assert entries["TRTSDT"]["predecessor"] == "ADAE.TRTSDT"

    def test_a_row_step_of_this_chain_is_kept_when_the_predecessor_is_not_its_start(self, ae):
        base = ae.adam.derivation("ASTDT", expression=ASTDT)
        adae = base.whereclauses(where="AETERM != 'RASH'").to_frame()
        chain = adae.sort("USUBJID").adam.resume(base).whereclauses(where="AETERM != 'NAUSEA'")
        with pytest.warns(UserWarning, match="ASTDT got the method of an earlier chain"):
            text = chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", adae))
        steps = yaml.safe_load(text)["datasets"][0]["row_steps"]
        assert [step["where"] for step in steps] == ["AETERM != 'NAUSEA'"]

    @pytest.mark.parametrize("predecessor", ["name", "frame"])
    def test_a_first_row_step_has_no_anchor_in_the_other_dataset(self, ae, tmp_path, predecessor):
        adae = (
            ae.adam("ADAE")
            .seq("ASEQ", order_by=["AESTDTC"])
            .derivation("ASTDT", expression=ASTDT)
            .to_frame()
        )
        chain = (
            adae.adam.whereclauses(where="AETERM != 'NAUSEA'")
            .seq("ASEQ", order_by=["AESTDTC"])
            .assign("CNSR", value=0)
        )
        path = tmp_path / "adtte.yaml"
        kwargs = {"predecessor": ("ADAE", adae)} if predecessor == "frame" else {}
        text = _spec(chain, dataset="ADTTE", path=path, **kwargs)
        (step,) = yaml.safe_load(text)["datasets"][0]["row_steps"]
        assert step["after"] is None
        replayed = adae.clone().adam.from_spec(path, dataset="ADTTE", overwrite=True)
        assert replayed.to_frame().equals(chain.to_frame())

    def test_a_chain_with_no_name_after_a_named_dataset_is_of_the_new_dataset(self, named_adae):
        middle = named_adae.adam.assign("CNSR", value=0).to_frame()
        chain = middle.adam.assign("EVNTDESC", value="AE")
        assert _names(chain) == ["ASTDT", "CNSR", "EVNTDESC"]
        assert lineage_of(chain)[1].domain is None  # CNSR is not labelled ADAE
        entries = _entries(chain.to_spec_yaml(dataset="ADTTE"))
        assert "derivation" not in entries["ASTDT"]
        assert entries["CNSR"]["derivation"] == {"algorithm": "assign", "value": 0}
        with_frame = _entries(chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", named_adae)))
        assert with_frame["CNSR"]["derivation"] == {"algorithm": "assign", "value": 0}
        assert with_frame["ASTDT"]["predecessor"] == "ADAE.ASTDT"

    def test_the_boundary_is_the_last_chain_with_another_name(self, named_adae):
        middle = named_adae.adam("ADTTE").assign("CNSR", value=0).to_frame()
        entries = _entries(middle.adam.assign("EVNTDESC", value="AE").to_spec_yaml())
        assert "derivation" not in entries["ASTDT"]
        assert entries["CNSR"]["derivation"]["algorithm"] == "assign"
        assert entries["EVNTDESC"]["derivation"]["algorithm"] == "assign"

    def test_a_copy_of_the_predecessor_gives_a_warning(self, adae):
        chain = adae.adam.assign("CNSR", value=0)
        with pytest.warns(UserWarning, match="ASTDT got the method of an earlier chain"):
            text = chain.to_spec_yaml(dataset="ADTTE", predecessor=("ADAE", adae.clone()))
        assert "derivation" in _entries(text)["ASTDT"]

    def test_a_predecessor_column_copied_by_an_earlier_chain_gives_no_warning(self, dm):
        adsl = dm.adam.source("USUBJID").to_frame()
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            text = adsl.adam.assign("SAFFL", value="Y").to_spec_yaml(
                dataset="ADSL", predecessor=("DM", dm)
            )
        assert _entries(text)["USUBJID"]["predecessor"] == "DM.USUBJID"

    @pytest.mark.parametrize("fixture", ["adae", "named_adae"])
    def test_from_spec_of_another_dataset_starts_a_new_dataset(self, fixture, request, tmp_path):
        built = request.getfixturevalue(fixture)
        path = tmp_path / "adtte.yaml"
        built.adam.assign("CNSR", value=0).to_spec_yaml(
            dataset="ADTTE", predecessor=("ADAE", built), path=path
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # select(spec=) names no computed column of ADAE
            adtte = built.adam.from_spec(path, dataset="ADTTE").select(spec=path, dataset="ADTTE")
        assert _names(adtte) == ["CNSR"]
        assert _names(adtte.to_frame()) == ["CNSR"]

    def test_the_dag_gets_the_records_of_its_dataset_only(self, named_adae):
        chain = named_adae.adam.tte.assign("CNSR", value=0)  # .tte names ADTTE
        assert _names(chain) == ["ASTDT", "CNSR"]
        dag = PipelineDAG(
            nodes={"ADTTE": PipelineNode(name="ADTTE", node_type="adam", path=None, inputs=[])}
        )
        dag.inject_lineage(chain, "ADTTE")
        assert list(dag.nodes["ADTTE"].variables) == ["CNSR"]

    def test_from_spec_of_the_same_dataset_continues(self, ae, tmp_path):
        path = tmp_path / "adae.yaml"
        ae.adam.derivation("ASTDT", expression=ASTDT).to_spec_yaml(dataset="ADAE", path=path)
        built = ae.adam.from_spec(path, dataset="ADAE").to_frame()
        assert {node.domain for node in lineage_of(built)} == {"ADAE"}
        second = tmp_path / "adae2.yaml"
        ae.with_columns(ASTDT=pl.lit(None, dtype=pl.Date)).adam.assign(
            "AOCCFL", value="Y"
        ).to_spec_yaml(dataset="ADAE", path=second)
        assert _names(built.adam.from_spec(second, dataset="ADAE")) == ["ASTDT", "AOCCFL"]


class TestTheRegistry:
    def test_the_lineage_goes_when_the_frame_goes(self, base):
        gc.collect()
        before = len(_FRAMES._held)
        adsl = base.to_frame()
        assert len(_FRAMES._held) == before + 1
        del adsl
        gc.collect()
        assert len(_FRAMES._held) == before

    def test_a_frame_collected_inside_a_verb_carries_no_lineage(self, base):
        seen: list[object] = []

        @derivation(targets=["SAFFL"], sources=["BMIBL"])
        def saffl(df: pl.DataFrame) -> pl.DataFrame:
            seen.append(frame_lineage_of(df))
            return df.with_columns(SAFFL=pl.lit("Y"))

        assert _names(base.derivation(saffl)) == ["BMIBL", "SAFFL"]
        assert seen == [None]
