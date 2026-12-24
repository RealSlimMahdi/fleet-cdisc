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
_ALL_RULES = [*rule_pack._load("adamig"), *rule_pack._load("pmda")]


def _resolve(rule_id: str, name: str, frame: pl.DataFrame) -> list[dict]:
    rule = next(r for r in _ALL_RULES if r["Core"]["Id"] == rule_id)
    return list(rule_pack.resolve_rules([rule], {name: frame}).values())


class TestRegister:
    def test_each_rule_file_and_each_implemented_row_name_each_other(self) -> None:
        named = {r for rows in _REGISTER.values() for row in rows for r in row.get("rule", [])}

        assert named == {rule["Core"]["Id"] for rule in _ALL_RULES}

    def test_a_row_without_a_rule_says_why(self) -> None:
        silent = [
            row["id"]
            for rows in _REGISTER.values()
            for row in rows
            if row["status"] != "implemented" and not row.get("reason")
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

    def test_a_date_column_is_compared_as_a_date(self) -> None:
        adae = pl.DataFrame(
            {"AETERM": ["RASH"], "ASTDT": [date(2024, 1, 2)], "AENDT": [date(2024, 1, 1)]}
        )

        (dates,) = _resolve("PMDA-AD0361", "ADAE", adae)
        (numbers,) = _resolve("PMDA-AD0361", "ADAE", adae.with_columns(pl.col("^A.*DT$").cast(int)))

        assert dates["Check"]["all"][-1]["operator"] == "date_greater_than"
        assert numbers["Check"]["all"][-1]["operator"] == "greater_than"

    def test_the_pmda_rules_need_the_authority_and_sdtm_has_none(self) -> None:
        def ids(authority: str | None) -> set[str]:
            return {r["Core"]["Id"] for r in rule_pack.select_rules("adam", "1.3", authority)}

        assert "PMDA-AD0163" not in ids(None)
        assert ids("pmda") > ids(None)
        assert "PMDA-AD0163" in ids("pmda")
        assert rule_pack.select_rules("sdtm", "3.4", "pmda") == []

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

    def test_the_header_says_that_sdtm_has_no_pmda_rule(self, tmp_path: Path) -> None:
        setup = build_run_setup(name="DM", start=tmp_path, authority="pmda")

        assert "no PMDA rule for SDTM yet" in "\n".join(setup.header_lines())


# ── Against the engine ────────────────────────────────────────────────── #

_INDEX = {"xx": "01", "zz": "01", "y": "1", "w": "1", "*": "QQ"}


def _name(template: str) -> str:
    return rule_pack._INDEX_NAME.sub(lambda m: _INDEX[m[0]], template)


def _break(check: dict, columns: dict[str, list]) -> None:
    """Fill *columns* with two records that break *check*."""
    if "any" in check:
        _break(check["any"][0], columns)
        return
    if "all" in check:
        for part in check["all"]:
            _break(part, columns)
        return
    name, operator, value = _name(check["name"]), check["operator"], check.get("value")
    match operator:
        case "not_exists":
            columns.pop(name, None)
        case "exists" | "non_empty":
            columns.setdefault(name, ["A", "A"])
        case "empty":
            columns[name] = [None, None]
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
        case "is_not_unique_relationship":
            columns |= {name: ["A", "B"], _name(value): ["C", "C"]}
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
    for number, rule in enumerate(rule_pack.select_rules("adam", version, "pmda")):
        columns: dict[str, list] = {"STUDYID": ["X", "X"], "FILLER": ["1", "2"]}
        for condition in rule_pack._conditions(rule["Check"]):
            if condition["operator"] not in rule_pack._PRESENCE:
                columns.setdefault(_name(condition["name"]), ["A", "A"])
        _break(rule["Check"], columns)
        frame = pl.DataFrame(columns)
        structure = rule["Scope"]["Data Structures"]["Include"][0]
        monkeypatch.setattr(rule_pack, "data_structure", lambda *_, s=structure: s)
        dataset = f"AD{number:04d}"
        resolved = rule_pack.resolve_rules([rule], {dataset: frame})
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
    wrong = adlb.with_columns(
        PARAM=pl.Series(["Alanine (U/L)", None, "ALT (U/L)"]),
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
        "ADAMIG-BDS-PARAM-TEXT",
        "ADAMIG-BDS-PARAMCD-ONE_TO_ONE-PARAM",
        "ADAMIG-BDS-AVISITN-TEXT",
        "ADAMIG-BDS-ABLFL-REQUIRED_IF_PRESENT-BASE",
    } <= found(wrong)
