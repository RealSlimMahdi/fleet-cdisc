"""Fleet's own ADaMIG and PMDA rules (ADR 0084)."""

from datetime import date
from pathlib import Path

import polars as pl
import pytest
import yaml

from fleet.core.exceptions import ValidationSetupError
from fleet.validation import ValidationService, rule_pack
from fleet.validation.engine import discover_engine
from fleet.validation.official import OfficialCDISCValidator
from fleet.validation.run_setup import build_run_setup

needs_engine = pytest.mark.skipif(discover_engine() is None, reason="CORE is not installed")

_REGISTER = yaml.safe_load((rule_pack.RULES_DIR / "register.yaml").read_text(encoding="utf-8"))
_ALL_RULES = [r for folder in ("adamig", "occds", "pmda", "fda") for r in rule_pack._load(folder)]


def _resolve(rule_id: str, name: str, frame: pl.DataFrame) -> list[dict]:
    rule = next(r for r in _ALL_RULES if r["Core"]["Id"] == rule_id)
    return list(rule_pack.resolve_rules([rule], {name: frame}).values())


class TestRegister:
    def test_each_rule_file_and_each_implemented_row_name_each_other(self) -> None:
        named = {r for rows in _REGISTER.values() for row in rows for r in row.get("rule", [])}

        assert named == {rule["Core"]["Id"] for rule in _ALL_RULES}

    def test_a_row_without_a_rule_says_why(self) -> None:
        sheets = [*_REGISTER["fda_sdtm_1_6"], *_REGISTER["pmda_sdtm_6_0"]]
        assert all(row["core"] for row in sheets if row["status"] == "in_core")
        silent = [
            row["id"]
            for rows in _REGISTER.values()
            for row in rows
            if row["status"] not in ("implemented", "in_core", "in_fleet") and not row.get("reason")
        ]

        assert silent == []


class TestResolve:
    def test_an_index_name_becomes_each_index_in_the_data(self) -> None:
        adlb = pl.from_repr("""
        ┌─────────┬─────────┬─────────┬────────┐
        │ PARAMCD ┆ TRTPG1N ┆ TRTPG2N ┆ TRTPG2 │
        │ ---     ┆ ---     ┆ ---     ┆ ---    │
        │ str     ┆ i64     ┆ i64     ┆ str    │
        ╞═════════╪═════════╪═════════╪════════╡
        │ ALT     ┆ 1       ┆ 1       ┆ A      │
        └─────────┴─────────┴─────────┴────────┘
        """)

        rules = _resolve("ADAMIG-BDS-TRTPGYN-NEEDS-TRTPGY", "ADLB", adlb)

        assert [r["Outcome"]["Message"] for r in rules] == [
            "TRTPG1N is present, but TRTPG1 is not",
            "TRTPG2N is present, but TRTPG2 is not",
        ]

    def test_a_bds_rule_leaves_adsl_and_adae_out(self) -> None:
        rules = rule_pack.select_rules("adam", "1.3")
        frames = {
            "ADSL": pl.DataFrame({"USUBJID": ["1"]}),
            "ADAE": pl.DataFrame({"AETERM": ["RASH"]}),
            "ADLB": pl.DataFrame({"PARAMCD": ["ALT"]}),
        }

        resolved = rule_pack.resolve_rules(rules, frames)

        scopes = {
            r["Scope"]["Domains"]["Include"][0]
            for i, r in resolved.items()
            if i.startswith("ADAMIG-BDS")
        }
        assert scopes == {"ADLB"}

    def test_the_adae_rules_leave_other_occurrence_datasets_out(self) -> None:
        rules = [r for r in _ALL_RULES if r["Core"]["Id"] == "OCCDS-ADAE-AESEQ-REQUIRED"]
        frames = {
            "ADAE": pl.DataFrame({"USUBJID": ["1"]}),
            "ADAESI": pl.DataFrame({"AETERM": ["RASH"]}),
            "ADCM": pl.DataFrame({"CMTRT": ["ASPIRIN"]}),
        }

        resolved = rule_pack.resolve_rules(rules, frames)

        assert {i.partition("@")[2] for i in resolved} == {"ADAE", "ADAESI"}

    def test_a_date_column_is_compared_as_a_date(self) -> None:
        adae = pl.DataFrame(
            {"AETERM": ["RASH"], "ASTDT": [date(2024, 1, 2)], "AENDT": [date(2024, 1, 1)]}
        )

        (dates,) = _resolve("PMDA-AD0361", "ADAE", adae)
        (numbers,) = _resolve("PMDA-AD0361", "ADAE", adae.with_columns(pl.col("^A.*DT$").cast(int)))

        assert dates["Check"]["all"][-1]["operator"] == "date_greater_than"
        assert numbers["Check"]["all"][-1]["operator"] == "greater_than"

    def test_a_lookup_rule_needs_the_other_dataset_in_the_run(self) -> None:
        adlb = pl.DataFrame({"USUBJID": ["1"], "PARAMCD": ["ALT"]})
        rules = [r for r in _ALL_RULES if r["Core"]["Id"] == "PMDA-AD0256"]

        alone = rule_pack.resolve_rules(rules, {"ADLB": adlb})
        with_adsl = rule_pack.resolve_rules(rules, {"ADLB": adlb, "ADSL": adlb})

        assert alone == {}
        assert list(with_adsl) == ["PMDA-AD0256@ADLB"]

    def test_only_a_character_date_is_a_wrong_type(self) -> None:
        text = pl.DataFrame({"PARAMCD": ["ALT"], "ADT": ["2024-01-01"]})

        assert [r["Core"]["Id"] for r in _resolve("PMDA-AD0058", "ADLB", text)] == [
            "PMDA-AD0058@ADLB.A"
        ]
        assert _resolve("PMDA-AD0058", "ADLB", text.with_columns(pl.col("ADT").str.to_date())) == []

    def test_each_authority_adds_rules_to_its_own_standard_only(self) -> None:
        def ids(authority: str | None) -> set[str]:
            return {r["Core"]["Id"] for r in rule_pack.select_rules("adam", "1.3", authority)}

        assert "PMDA-AD0163" not in ids(None)
        assert ids("pmda") > ids(None)
        assert "PMDA-AD0163" in ids("pmda")
        assert ids("fda") == ids(None)
        sdtm = {agency: rule_pack.select_rules("sdtm", "3.4", agency) for agency in ("pmda", "fda")}
        for agency, rules in sdtm.items():
            assert {r["Core"]["Id"].split("-")[0].lower() for r in rules} == {agency}
        assert rule_pack.select_rules("sdtm", "3.4") == []

    def test_a_stopped_index_keeps_the_findings_of_the_others(self) -> None:
        report = {
            "Rules_Report": [
                {"core_id": "R@ADLB.1", "status": "ISSUE REPORTED"},
                {"core_id": "R@ADLB.2", "status": "SUCCESS"},
                {"core_id": "R@ADVS.1", "status": "EXECUTION ERROR"},
            ],
            "Issue_Details": [{"core_id": "R@ADLB.1"}, {"core_id": "R@ADVS.1"}],
        }

        merged = rule_pack.merge_report(report)

        assert {r["core_id"]: r["status"] for r in merged["Rules_Report"]} == {
            "R": "ISSUE_REPORTED",
            "R@ADVS.1": "EXECUTION ERROR",
        }
        assert [i["core_id"] for i in merged["Issue_Details"]] == ["R", "R@ADVS.1"]


class TestAuthority:
    def test_the_study_config_gives_it_and_an_argument_wins(self, tmp_path: Path) -> None:
        config = tmp_path / "study_config.yaml"
        config.write_text("study_id: S01\nvalidation:\n  authority: pmda\n", encoding="utf-8")

        setup = build_run_setup(name="ADLB", config=config)

        assert (setup.authority.value, setup.authority.source) == ("pmda", "study config")

    def test_an_unknown_authority_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValidationSetupError, match="unknown authority 'ema'"):
            build_run_setup(name="ADLB", start=tmp_path, authority="ema")

    def test_the_header_says_that_fda_has_no_rule_for_adam(self, tmp_path: Path) -> None:
        setup = build_run_setup(name="ADSL", start=tmp_path, authority="fda")

        assert "no FDA rule for ADaM yet" in "\n".join(setup.header_lines())


# ── Against the engine ────────────────────────────────────────────────── #

_INDEX = {"xx": "01", "zz": "01", "y": "1", "w": "1", "*": "QQ"}


def _name(template: str) -> str:
    return rule_pack._INDEX_NAME.sub(lambda m: _INDEX[m[0]], template)


def _break(check: dict, columns: dict[str, list]) -> None:
    """Fill *columns* with two records that break *check*."""
    if "any" in check:
        # Break a variable that no other part of the check uses.
        free = [p for p in check["any"] if _name(p.get("name", "")) not in columns]
        _break((free or check["any"])[0], columns)
        return
    if "all" in check:
        for part in check["all"]:
            _break(part, columns)
        return
    name, operator, value = _name(check["name"]), check["operator"], check.get("value")
    if name.startswith("$") or name == "variable_data_type" or str(value).startswith("$"):
        return
    if name == "variable_name":
        columns[_name(value)] = ["A", "A"]
        return
    match operator:
        case "not_exists":
            columns.pop(name, None)
        case "exists" | "non_empty":
            columns.setdefault(name, ["A", "A"])
        case "empty":
            columns[name] = [1 if name == "PARAMN" else "A", None]
        case "equal_to":
            columns[name] = [value, value]
        case "is_not_contained_by":
            columns[name] = [99, 99] if isinstance(value[0], int) else ["ZZ", "ZZ"]
        case "not_equal_to" if isinstance(value, int):
            columns[name] = [99, 99]
        case "not_equal_to" if len(value) == 1:
            columns[name] = ["Q", "Q"]
        case "not_equal_to":
            columns |= {name: ["B", "B"], _name(value): ["C", "C"]}
        case "greater_than":
            columns |= {name: [date(2024, 2, 2)] * 2, _name(value): [date(2024, 1, 1)] * 2}
        case "is_inconsistent_across_dataset":
            columns |= {name: ["A", "B"]} | {_name(v): ["C", "C"] for v in value}
        case "is_not_unique_set":
            columns |= {name: ["A", "A"]} | {_name(v): ["C", "C"] for v in value}
        case "not_matches_regex":
            columns[name] = ["1BAD", "1BAD"]
        case _:
            raise AssertionError(f"no bad data for {operator}")


@needs_engine
@pytest.mark.parametrize("version", ["1.0", "1.1", "1.2", "1.3"])
def test_every_rule_fires_on_data_that_breaks_it(
    version: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A rule the engine skips, refuses or cannot read would look like clean data."""
    engine = OfficialCDISCValidator()
    (tmp_path / "data").mkdir()
    rules: dict[str, dict] = {}
    adsl = pl.DataFrame({"STUDYID": ["X"], "USUBJID": ["ANOTHER SUBJECT"]}).with_columns(
        pl.lit("ANOTHER VALUE").alias(name)
        for name in ("TRT01P", "TRT02P", "TRT01A", "APHASE1", "P01S1")
    )
    engine._write_dataset_json(adsl, tmp_path / "data" / "ADSL.json", domain="ADSL")
    for number, rule in enumerate(rule_pack.select_rules("adam", version, "pmda")):
        columns: dict[str, list] = {"STUDYID": ["X", "X"], "FILLER": ["1", "2"]}
        _break(rule["Check"], columns)
        read, _ = rule_pack._operation_inputs(rule)
        for condition in rule_pack._conditions(rule["Check"]):
            if condition["operator"] not in rule_pack._PRESENCE:
                read.update(map(_name, rule_pack._variables(condition)))
        for name in sorted(read):
            columns.setdefault(name, ["A", "A"])
        frame = pl.DataFrame(columns)
        structure = rule["Scope"]["Data Structures"]["Include"][0]
        monkeypatch.setattr(rule_pack, "data_structure", lambda *_, s=structure: s)
        monkeypatch.setattr(rule_pack, "is_adverse_event", lambda *_: True)
        dataset = f"AD{number:04d}"
        resolved = rule_pack.resolve_rules([rule], {dataset: frame, "ADSL": adsl})
        resolved = {i: r for i, r in resolved.items() if f"@{dataset}" in i}
        assert resolved, rule["Core"]["Id"]
        rules |= resolved
        engine._write_dataset_json(frame, tmp_path / "data" / f"{dataset}.json", domain=dataset)
    rule_pack.write_rules(rules, tmp_path / "rules")

    report = engine._run_engine(
        ["-d", str(tmp_path / "data")],
        "adamig",
        version.replace(".", "-"),
        tmp_path / "rules",
        600,
        tmp_path,
        "fleet",
    )

    assert isinstance(report, dict), report
    fired = {
        row["core_id"]
        for row in report["Rules_Report"]
        if row["status"].replace(" ", "_").upper() == "ISSUE_REPORTED"
    }
    assert sorted(rules.keys() - fired) == []


@needs_engine
def test_correct_adlb_passes_and_each_mistake_is_named() -> None:
    adlb = pl.from_repr("""
    ┌─────────┬─────────┬─────────┬───────────────┬──────┬───────┬──────┬───────┬────────┬─────────┬────────┐
    │ STUDYID ┆ USUBJID ┆ PARAMCD ┆ PARAM         ┆ AVAL ┆ AVALC ┆ BASE ┆ ABLFL ┆ AVISIT ┆ AVISITN ┆ BTOXGR │
    │ ---     ┆ ---     ┆ ---     ┆ ---           ┆ ---  ┆ ---   ┆ ---  ┆ ---   ┆ ---    ┆ ---     ┆ ---    │
    │ str     ┆ str     ┆ str     ┆ str           ┆ f64  ┆ str   ┆ f64  ┆ str   ┆ str    ┆ i64     ┆ str    │
    ╞═════════╪═════════╪═════════╪═══════════════╪══════╪═══════╪══════╪═══════╪════════╪═════════╪════════╡
    │ S1      ┆ S1-001  ┆ ALT     ┆ Alanine (U/L) ┆ 20.0 ┆ 20    ┆ 20.0 ┆ Y     ┆ Day 1  ┆ 1       ┆ 0      │
    │ S1      ┆ S1-001  ┆ ALT     ┆ Alanine (U/L) ┆ 25.0 ┆ null  ┆ 20.0 ┆ null  ┆ Week 4 ┆ null    ┆ 0      │
    │ S1      ┆ S1-002  ┆ ALT     ┆ Alanine (U/L) ┆ 31.0 ┆ 31    ┆ 31.0 ┆ Y     ┆ Day 1  ┆ 1       ┆ 0      │
    └─────────┴─────────┴─────────┴───────────────┴──────┴───────┴──────┴───────┴────────┴─────────┴────────┘
    """)
    adlb = adlb.with_columns(TRTP=pl.lit("Placebo"))
    wrong = adlb.with_columns(
        PARAM=pl.Series(["Alanine (U/L)", "Alanine (U/L)", "ALT (U/L)"]),
        AVISIT=pl.Series(["Day 1", "Week 4", None]),
    ).drop("ABLFL")

    def found(frame: pl.DataFrame, authority: str | None = None) -> set[str]:
        result = ValidationService().validate_adam(frame, "ADLB", "1.3", authority=authority)
        assert result.could_not_run is None
        assert result.rules_executed
        return {issue.rule_id for issue in result.errors}

    assert found(adlb) == set()
    # The ADaMIG allows BTOXGR without ATOXGR; PMDA AD0163 does not.
    assert found(adlb, "pmda") == {"PMDA-AD0163"}
    assert {
        "ADAMIG-BDS-PARAMCD-ONE_TO_ONE-PARAM",
        "ADAMIG-BDS-AVISITN-TEXT",
        "ADAMIG-BDS-ABLFL-REQUIRED_IF_PRESENT-BASE",
    } <= found(wrong)


def _agency_findings(frames: dict[str, pl.DataFrame], authority: str) -> set[str]:
    results = ValidationService().validate_datasets(frames, "sdtm", "3.4", authority=authority)
    assert all(r.could_not_run is None for r in results.values())
    return {i.rule_id for r in results.values() for i in r.errors if i.source == "fleet"}


def _sdtm(domain: str, **columns: list) -> pl.DataFrame:
    rows = len(next(iter(columns.values())))
    return pl.DataFrame(
        {"STUDYID": ["S1"] * rows, "DOMAIN": [domain] * rows, "USUBJID": ["S1-001"] * rows}
        | {f"{domain}SEQ": list(range(1, rows + 1))}
        | columns
    )


def _ts(*records: tuple[str, str | None]) -> pl.DataFrame:
    codes, values = zip(*records, strict=True)
    return pl.DataFrame({"TSPARMCD": codes, "TSVAL": values}).select(
        pl.lit("S1").alias("STUDYID"),
        pl.lit("TS").alias("DOMAIN"),
        pl.int_range(1, pl.len() + 1).alias("TSSEQ"),
        "TSPARMCD",
        "TSVAL",
    )


_SINGLE = ("ADDON", "AGEMAX", "AGEMIN", "LENGTH", "PLANSUB", "RANDOM", "SEXPOP", "NARMS")
_MEDDRA = "LLT LLTCD PTCD HLT HLTCD HLGT HLGTCD BODSYS BDSYCD SOC SOCCD".split()


@needs_engine
@pytest.mark.parametrize("authority", ["pmda", "fda"])
def test_every_sdtm_rule_fires_on_data_that_breaks_it(authority: str) -> None:
    """DS and TS need several studies: a column or a parameter is present in one only."""
    names = "RFSTDTC RFENDTC RFXSTDTC RFXENDTC RFICDTC RFPENDTC DTHDTC BRTHDTC".split()
    bad_dates = pl.DataFrame(
        {"STUDYID": ["S1"], "DOMAIN": ["DM"], "USUBJID": ["S1-003"], "ARMCD": ["A"]}
        | {name: ["05/01/2024"] for name in names}
    )
    study = {
        "AE": _sdtm(
            "AE",
            AETERM=["RASH", "PAIN"],
            AESTDTC=["2024-02-02", "2024-01-01"],
            AEDTC=["2024-02-01", "2024-01-01"],
            TAETORD=[7, 1],
            AESTDY=[5, 1],
            AEENDY=[4, 1],
            AESTRTPT=["BEFORE", ""],
            AESTTPT=["", ""],
            AEENRTPT=["ONGOING", ""],
            AEENTPT=["", ""],
            **{f"AE{part}": [None, None] for part in _MEDDRA},
        ),
        "DM": pl.DataFrame(
            {
                "STUDYID": ["S1"] * 2,
                "DOMAIN": ["DM"] * 2,
                "USUBJID": ["S1-001", "S1-002"],
                "ARMCD": ["NOT IN TA", "NOT IN TA"],
                "ACTARMCD": ["A", "A"],
                "RFSTDTC": [None, "2024-01-01"],
                "RFXSTDTC": [None, "2024-01-01"],
                "RFXENDTC": ["2024-02-01", "2024-02-01"],
            }
        ).pipe(lambda dm: pl.concat([dm, bad_dates], how="diagonal")),
        "LB": _sdtm("LB", LBTESTCD=["ALT"], LBDTC=[None], LBENDTC=["2024-01-01"]),
        "VS": _sdtm("VS", VSDTC=["01JAN2024"], VSSTDTC=["2024-13"], VSENDTC=["2024-02-30"]),
        "RELREC": pl.DataFrame({"STUDYID": ["S1"], "RDOMAIN": ["AE"], "RELTYPE": ["SOME"]}),
        "PP": _sdtm("PP", PPTESTCD=["A", "B"], PPSTINT=["PT0H", None], PPENINT=[None, "PT4H"]),
        "EG": _sdtm("EG", EGTESTCD=["QT"], EGSTINT=["PT0H"]),
        "CV": _sdtm("CV", CVTESTCD=["LVEF"], CVENINT=["PT1H"]),
        "CM": _sdtm("CM", CMTRT=["SALINE"], CMDUR=["5 days"], CMVAMT=[None], CMVAMTU=["mL"]),
        "SV": _sdtm("SV", VISITNUM=[1.1, 9.0], VISITDY=[5, 5], SVUPDES=["FALL", None]),
        "TV": pl.DataFrame({"STUDYID": ["S1"], "DOMAIN": ["TV"], "VISITNUM": [1.0]}),
        "SUPPAE": pl.DataFrame({"STUDYID": ["S1"], "RDOMAIN": ["AE"], "QNAM": ["AEX"]}),
        "TA": pl.DataFrame(
            {"STUDYID": ["S1"], "DOMAIN": ["TA"], "ARMCD": ["Scrnfail"], "TAETORD": [1]}
        ),
        "TE": pl.DataFrame(
            {"STUDYID": ["S1"] * 2, "DOMAIN": ["TE"] * 2, "ETCD": ["A"] * 2, "ELEMENT": ["A"] * 2}
        ),
    }
    wrong = [("RANDQT", "2"), ("ADAPT", "MAYBE"), ("ACTSUB", "many")]
    wrong += [(code, "2024-13-01") for code in ("SSTDTC", "SENDTC", "DCUTDTC")]
    triggers = [("HLTSUBJI", "N"), ("ADDON", "Y"), ("STYPE", "INTERVENTIONAL")]
    summaries = [
        _ts(("X", "x")),
        _ts(*wrong, *((code, "?") for code in _SINGLE * 2)),
        _ts(*triggers),
        _ts(*triggers, ("HLTSUBJI", "Y"), ("TDIGRP", "GOUT"), ("SSTDTC", "2024-01")).vstack(
            _ts(("TDIGRP", None), ("CURTRT", None), ("TRT", None))
        ),
    ]
    dates = [{}, {"DSDTC": [None]}, {"DSSTDY": [None]}, {"DSDTC": [None], "DSSTDY": [None]}]

    found: set[str] = set()
    for number, extra in enumerate(dates):
        ds = _sdtm("DS", DSTERM=["COMPLETED"], DSSTDTC=[None], **extra)
        found |= _agency_findings(study | {"DS": ds, "TS": summaries[number]}, authority)

    # Every rule runs for 3.4; the older versions run a part of them.
    expected = {r["Core"]["Id"] for r in rule_pack.select_rules("sdtm", "3.4", authority)}
    assert sorted(expected - found) == []


@needs_engine
@pytest.mark.parametrize("authority", ["pmda", "fda"])
def test_correct_sdtm_has_no_agency_finding(authority: str) -> None:
    dm = pl.from_repr("""
    ┌─────────┬────────┬─────────┬──────────┬────────────┬────────────┬────────────┐
    │ STUDYID ┆ DOMAIN ┆ USUBJID ┆ ACTARMCD ┆ RFSTDTC    ┆ RFXSTDTC   ┆ RFXENDTC   │
    │ ---     ┆ ---    ┆ ---     ┆ ---      ┆ ---        ┆ ---        ┆ ---        │
    │ str     ┆ str    ┆ str     ┆ str      ┆ str        ┆ str        ┆ str        │
    ╞═════════╪════════╪═════════╪══════════╪════════════╪════════════╪════════════╡
    │ S1      ┆ DM     ┆ S1-001  ┆ A        ┆ 2024-01-05 ┆ 2024-01-05 ┆ null       │
    │ S1      ┆ DM     ┆ S1-002  ┆ Scrnfail ┆ null       ┆ null       ┆ null       │
    │ S1      ┆ DM     ┆ S1-003  ┆ null     ┆ null       ┆ null       ┆ null       │
    └─────────┴────────┴─────────┴──────────┴────────────┴────────────┴────────────┘
    """)
    # A partial date that can be the same day, and an ongoing event with no end day.
    ae = _sdtm(
        "AE",
        AETERM=["RASH", "PAIN"],
        AESTDTC=["2024-01", "2024-01-05T10:00"],
        AEDTC=["2024-01-05", "2024-01-05"],
        AESTDY=[None, 1],
        AEENDY=[1, None],
    )
    # ISO 8601 allows a missing month, and SDTM an interval as a duration.
    cm = _sdtm(
        "CM",
        CMTRT=["A", "B"],
        CMSTDTC=["2024---05", "2024"],
        CMDUR=["P5D", "2024-01-05/2024-01-09"],
    )

    assert _agency_findings({"DM": dm, "AE": ae, "CM": cm}, authority) == set()


@needs_engine
def test_correct_adae_passes_and_each_mistake_is_named() -> None:
    adae = pl.from_repr("""
    ┌─────────┬─────────┬───────┬────────┬──────────┬──────────┬───────┬────────┬─────────┬────────┐
    │ STUDYID ┆ USUBJID ┆ AESEQ ┆ AETERM ┆ AEDECOD  ┆ AEBODSYS ┆ AESER ┆ AESEVN ┆ TRTEMFL ┆ AOCCFL │
    │ ---     ┆ ---     ┆ ---   ┆ ---    ┆ ---      ┆ ---      ┆ ---   ┆ ---    ┆ ---     ┆ ---    │
    │ str     ┆ str     ┆ i64   ┆ str    ┆ str      ┆ str      ┆ str   ┆ i64    ┆ str     ┆ str    │
    ╞═════════╪═════════╪═══════╪════════╪══════════╪══════════╪═══════╪════════╪═════════╪════════╡
    │ S1      ┆ S1-001  ┆ 1     ┆ RASH   ┆ Rash     ┆ Skin     ┆ N     ┆ 1      ┆ Y       ┆ Y      │
    │ S1      ┆ S1-001  ┆ 2     ┆ HEAD   ┆ Headache ┆ Nervous  ┆ Y     ┆ null   ┆ N       ┆ null   │
    └─────────┴─────────┴───────┴────────┴──────────┴──────────┴───────┴────────┴─────────┴────────┘
    """)
    wrong = adae.drop("AESEQ").with_columns(AESEVN=pl.lit(4), TRTEMFL=pl.lit("YES"))

    def found(frame: pl.DataFrame, authority: str | None = None) -> set[str]:
        result = ValidationService().validate_adam(frame, "ADAE", "1.3", authority=authority)
        assert result.could_not_run is None
        assert result.rules_executed
        return {issue.rule_id for issue in result.errors}

    # OCCDS lets a sponsor use N; PMDA AD0269 does not.
    assert found(adae) == set()
    assert found(adae, "pmda") == {"PMDA-AD0269-1"}
    assert found(wrong) == {
        "OCCDS-ADAE-AESEQ-REQUIRED",
        "OCCDS-AESEVN-VALUES",
        "OCCDS-TRTEMFL-VALUES",
    }


@needs_engine
def test_a_null_is_not_a_second_value() -> None:
    """CORE counts a null as a value, and one null date stops its min() on every column."""
    adlb = pl.from_repr("""
    ┌─────────┬─────────┬─────────┬───────────────┬────────┬─────────┬──────┬───────┬────────────┐
    │ STUDYID ┆ USUBJID ┆ PARAMCD ┆ PARAM         ┆ AVISIT ┆ AVISITN ┆ AVAL ┆ AVALC ┆ ADT        │
    │ ---     ┆ ---     ┆ ---     ┆ ---           ┆ ---    ┆ ---     ┆ ---  ┆ ---   ┆ ---        │
    │ str     ┆ str     ┆ str     ┆ str           ┆ str    ┆ f64     ┆ f64  ┆ str   ┆ date       │
    ╞═════════╪═════════╪═════════╪═══════════════╪════════╪═════════╪══════╪═══════╪════════════╡
    │ S1      ┆ S1-001  ┆ ALT     ┆ Alanine (U/L) ┆ Day 1  ┆ 1.0     ┆ 20.0 ┆ 20    ┆ 2024-01-01 │
    │ S1      ┆ S1-002  ┆ ALT     ┆ Alanine (U/L) ┆ Day 1  ┆ null    ┆ 20.0 ┆ null  ┆ null       │
    │ S1      ┆ S1-003  ┆ ALT     ┆ Alanine (U/L) ┆ Week 4 ┆ 4.0     ┆ null ┆ ND    ┆ 2024-02-01 │
    │ S1      ┆ S1-004  ┆ ALT     ┆ Alanine (U/L) ┆ Week 4 ┆ 4.0     ┆ 31.0 ┆ 31    ┆ 2024-02-01 │
    └─────────┴─────────┴─────────┴───────────────┴────────┴─────────┴──────┴───────┴────────────┘
    """)

    def found(frame: pl.DataFrame) -> set[str]:
        result = ValidationService().validate_adam(frame, "ADLB", "1.3")
        assert not any(run.could_not_run for run in result.rule_runs)
        return {issue.rule_id for issue in result.errors}

    assert found(adlb) == set()
    # A numeric variable is judged with a null in its group.
    numeric = adlb.with_columns(AVISITN=pl.Series([1.0, None, 4.0, 5.0]))
    assert found(numeric) == {"ADAMIG-BDS-AVISITN-ONE_TO_ONE-AVISIT-BY_PARAMCD"}
    # A text variable is judged when its group has no blank.
    text = adlb.with_columns(AVISIT=pl.Series(["Day 1", "Day 1", "Week 4", "Month 1"]))
    assert found(text) == {"ADAMIG-BDS-AVISITN-ONE_TO_ONE-AVISIT-BY_PARAMCD"}


@needs_engine
def test_a_bds_dataset_is_compared_with_adsl_and_with_its_own_parameters() -> None:
    adsl = pl.from_repr("""
    ┌─────────┬─────────┬─────────┬─────────┐
    │ STUDYID ┆ USUBJID ┆ TRT01P  ┆ TRT02P  │
    │ ---     ┆ ---     ┆ ---     ┆ ---     │
    │ str     ┆ str     ┆ str     ┆ str     │
    ╞═════════╪═════════╪═════════╪═════════╡
    │ S1      ┆ S1-001  ┆ Placebo ┆ Drug A  │
    └─────────┴─────────┴─────────┴─────────┘
    """)
    # HGB does not use BASETYPE or PARAMN, and the last ALT record has no baseline.
    adlb = pl.from_repr("""
    ┌─────────┬─────────┬─────────┬───────┬────────┬─────────┬──────┬──────┬──────────┐
    │ STUDYID ┆ USUBJID ┆ PARAMCD ┆ PARAM ┆ PARAMN ┆ TRTP    ┆ AVAL ┆ BASE ┆ BASETYPE │
    │ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---    ┆ ---     ┆ ---  ┆ ---  ┆ ---      │
    │ str     ┆ str     ┆ str     ┆ str   ┆ i64    ┆ str     ┆ f64  ┆ f64  ┆ str      │
    ╞═════════╪═════════╪═════════╪═══════╪════════╪═════════╪══════╪══════╪══════════╡
    │ S1      ┆ S1-001  ┆ ALT     ┆ ALT   ┆ 1      ┆ Placebo ┆ 20.0 ┆ 20.0 ┆ PERIOD 1 │
    │ S1      ┆ S1-001  ┆ ALT     ┆ ALT   ┆ 1      ┆ Drug A  ┆ 25.0 ┆ null ┆ null     │
    │ S1      ┆ S1-001  ┆ HGB     ┆ HGB   ┆ null   ┆ null    ┆ 12.0 ┆ 12.0 ┆ null     │
    └─────────┴─────────┴─────────┴───────┴────────┴─────────┴──────┴──────┴──────────┘
    """)
    wrong = adlb.with_columns(
        TRTP=pl.Series(["Placebo", "Drug B", None]),
        PARAMN=pl.Series([1, None, None]),
        BASE=pl.Series([20.0, 20.0, 12.0]),
    )
    checked = {
        "ADAMIG-BDS-TRTP-TEXT": 1,
        "ADAMIG-BDS-PARAMN-TEXT": 1,
        "ADAMIG-BDS-BASETYPE-TEXT-1": 1,
    }

    def found(frame: pl.DataFrame) -> dict[str, int]:
        frames = {"ADSL": adsl, "ADLB": frame}
        issues = ValidationService().validate_datasets(frames, "adam", "1.3")["ADLB"].errors
        ids = [issue.rule_id for issue in issues]
        return {rule_id: ids.count(rule_id) for rule_id in checked if rule_id in ids}

    assert found(adlb) == {}
    assert found(wrong) == checked
