"""SQL rules: one ``.sql`` file per rule, run by Fleet on Polars SQL (ADR-0078).

A SQL rule is one SELECT that returns the records that break the rule.  The
tests read rule files, run them on small SDTM frames, and drive the CLI with a
fake CORE engine: the SQL rules need no engine, but they join its report.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import polars as pl
import pytest

from fleet import cli
from fleet.validation.official import OfficialCDISCValidator
from fleet.validation.rule_scaffolder import check_rule, scaffold_rule, scaffold_sql_rule
from fleet.validation.sql_rules import read_sql_rule, run_sql_rules

# S1-001: serious, AESEV null.  S1-002: not serious.  S1-003: serious, AESEV
# blank, and the subject is not in DM.  S1-004: serious, AESEV filled.
_AE = pl.from_repr("""\
┌─────────┬───────┬──────────┬───────┬──────────┬────────────┐
│ USUBJID ┆ AESEQ ┆ AETERM   ┆ AESER ┆ AESEV    ┆ AESTDTC    │
│ ---     ┆ ---   ┆ ---      ┆ ---   ┆ ---      ┆ ---        │
│ str     ┆ i64   ┆ str      ┆ str   ┆ str      ┆ str        │
╞═════════╪═══════╪══════════╪═══════╪══════════╪════════════╡
│ S1-001  ┆ 1     ┆ HEADACHE ┆ Y     ┆ null     ┆ 2024-01-02 │
│ S1-002  ┆ 1     ┆ NAUSEA   ┆ N     ┆ MILD     ┆ 2024-01-03 │
│ S1-003  ┆ 1     ┆ RASH     ┆ Y     ┆          ┆ 2024-01-04 │
│ S1-004  ┆ 1     ┆ FEVER    ┆ Y     ┆ SEVERE   ┆ 2024-01-05 │
└─────────┴───────┴──────────┴───────┴──────────┴────────────┘
""")

_DM = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ SEX │
│ ---     ┆ --- │
│ str     ┆ str │
╞═════════╪═════╡
│ S1-001  ┆ M   │
│ S1-002  ┆ F   │
│ S1-004  ┆ F   │
└─────────┴─────┘
""")

_SEVERITY = """\
-- id: ACME-AE-001
-- message: AESEV is missing for a serious AE
-- datasets: AE

SELECT USUBJID, AESEQ, AESER, AESEV
FROM ae
WHERE AESER = 'Y' AND AESEV IS NULL
"""

_NOT_IN_DM = """\
-- id: ACME-AE-002
-- message: The subject of an AE record is not in DM
-- datasets: AE, DM

SELECT ae.USUBJID, ae.AESEQ, ae.AETERM
FROM ae
LEFT JOIN dm ON ae.USUBJID = dm.USUBJID
WHERE dm.USUBJID IS NULL
"""


def _rule(directory: Path, text: str, name: str | None = None) -> Path:
    """Write a rule file, named by the ``id`` of its header unless *name* is given."""
    directory.mkdir(parents=True, exist_ok=True)
    rule_id = text.split("id:", 1)[1].split()[0]
    path = directory / (name or f"{rule_id}.sql")
    path.write_text(text, encoding="utf-8")
    return path


# ── Reading a rule file ───────────────────────────────────────────────


class TestReadSqlRule:
    def test_a_valid_rule_is_read_with_its_header(self, tmp_path: Path) -> None:
        rule, problems = read_sql_rule(_rule(tmp_path, _NOT_IN_DM))

        assert problems == []
        assert rule is not None
        assert (rule.rule_id, rule.dataset, rule.datasets) == ("ACME-AE-002", "AE", ("AE", "DM"))
        assert rule.message == "The subject of an AE record is not in DM"
        assert rule.sql.startswith("SELECT ae.USUBJID")

    def test_a_typo_in_a_header_key_is_named_with_the_key_it_resembles(
        self, tmp_path: Path
    ) -> None:
        path = _rule(tmp_path, _SEVERITY.replace("-- message:", "-- mesage:"))

        rule, problems = read_sql_rule(path)

        assert rule is None
        assert "line 2: unknown header key 'mesage'. Did you mean 'message'?" in problems[0]
        assert "the header key 'message' is missing or empty" in problems[1]

    def test_a_free_comment_in_the_header_is_not_a_key(self, tmp_path: Path) -> None:
        text = _SEVERITY.replace(
            "-- datasets: AE\n", "-- datasets: AE\n-- Based on: sponsor SOP 12, section 4\n"
        )

        assert read_sql_rule(_rule(tmp_path, text))[1] == []

    def test_the_file_name_must_be_the_rule_id(self, tmp_path: Path) -> None:
        _, problems = read_sql_rule(_rule(tmp_path, _SEVERITY, name="severity.sql"))

        assert problems == [
            "the file name must be the rule ID: rename the file to ACME-AE-001.sql, "
            "or set id to severity"
        ]

    @pytest.mark.parametrize(
        ("query", "problem"),
        [
            ("DELETE FROM ae", "the query starts with 'DELETE'"),
            # Polars 2.2 runs this statement and writes the file.
            ("COPY ae TO 'ae.csv'", "the query starts with 'COPY'"),
            ("SELECT 1 FROM ae; SELECT 2 FROM ae", "a SQL rule is one statement"),
            (
                "SELECT * FROM read_csv('/etc/hosts')",
                "a SQL rule reads only the datasets of the run",
            ),
            ("SELECT USUBJID FROM ae WHERE", "SQL syntax: Expected: an expression, found: EOF"),
            (
                "SELECT ae.USUBJID FROM ae JOIN dm ON ae.USUBJID = dm.USUBJID",
                "the query reads the table 'dm', which is not in the header key datasets (AE)",
            ),
            ("", "the file has no query"),
        ],
    )
    def test_a_query_that_is_not_one_select_on_the_named_datasets_is_refused(
        self, tmp_path: Path, query: str, problem: str
    ) -> None:
        text = _SEVERITY.split("SELECT")[0] + query + "\n"

        rule, problems = read_sql_rule(_rule(tmp_path, text))

        assert rule is None
        assert any(problem in p for p in problems), problems

    def test_a_word_inside_a_text_value_is_data(self, tmp_path: Path) -> None:
        text = _SEVERITY.replace("AESEV IS NULL", "AETERM = 'x; -- read_csv(VARIABLE_NAME'")

        rule, problems = read_sql_rule(_rule(tmp_path, text))

        assert problems == []
        assert rule is not None
        assert "'x; -- read_csv(VARIABLE_NAME'" in rule.sql

    def test_a_column_name_is_not_checked_without_data(self, tmp_path: Path) -> None:
        text = _SEVERITY.replace("AESEV IS NULL", "NO_SUCH_COLUMN IS NULL")

        assert read_sql_rule(_rule(tmp_path, text))[1] == []


# ── Running the rules ─────────────────────────────────────────────────


class TestRunSqlRules:
    def test_no_sql_file_gives_no_run(self, tmp_path: Path) -> None:
        (tmp_path / "FLEET-AE-001.yaml").write_text("Core: {Id: FLEET-AE-001}\n")

        assert run_sql_rules(tmp_path, {"AE": _AE}) is None

    def test_each_returned_record_is_a_finding_that_locates_the_record(
        self, tmp_path: Path
    ) -> None:
        _rule(tmp_path, _SEVERITY)

        outcome = run_sql_rules(tmp_path, {"AE": _AE})

        assert outcome is not None
        found, run = outcome
        first = found["AE"][0]
        assert (first.rule_id, first.source, first.severity.value) == (
            "ACME-AE-001",
            "custom",
            "Error",
        )
        assert first.message == "AESEV is missing for a serious AE"
        assert first.variable == "AESER, AESEV"
        assert first.record() == "S1-001 seq 1: Y, (missing)"
        assert run.count_line() == (
            "Rules (SQL run, custom): 1 executed, 0 skipped, 0 could not run, 0 not loaded"
        )

    def test_blank_text_is_missing_as_in_sas(self, tmp_path: Path) -> None:
        """An empty AESEV (S1-001) and an AESEV of spaces (S1-003): IS NULL finds both."""
        _rule(tmp_path, _SEVERITY)
        blank = {"S1-001": "", "S1-003": "   "}
        ae = _AE.with_columns(
            pl.col("USUBJID").replace_strict(blank, default=pl.col("AESEV")).alias("AESEV")
        )
        assert ae["AESEV"].null_count() == 0

        found, _ = run_sql_rules(tmp_path, {"AE": ae})

        assert [i.usubjid for i in found["AE"]] == ["S1-001", "S1-003"]

    def test_a_rule_joins_two_datasets(self, tmp_path: Path) -> None:
        _rule(tmp_path, _NOT_IN_DM)

        found, _ = run_sql_rules(tmp_path, {"DM": _DM, "AE": _AE})

        assert [i.record() for i in found["AE"]] == ["S1-003 seq 1: RASH"]
        assert "DM" not in found, "the findings belong to the first dataset of the header"

    def test_table_names_work_in_lower_and_upper_case(self, tmp_path: Path) -> None:
        _rule(tmp_path, _SEVERITY.replace("FROM ae", "FROM AE"))

        found, run = run_sql_rules(tmp_path, {"ae": _AE.lazy()})

        assert run.executed == 1
        assert len(found["ae"]) == 2

    def test_a_rule_with_no_bad_record_is_executed_and_finds_nothing(self, tmp_path: Path) -> None:
        _rule(tmp_path, _SEVERITY)

        found, run = run_sql_rules(tmp_path, {"AE": _AE.filter(pl.col("AESER") == "N")})

        assert (found, run.executed) == ({}, 1)

    def test_a_rule_for_a_dataset_that_is_not_in_the_run_is_skipped(self, tmp_path: Path) -> None:
        _rule(tmp_path, _SEVERITY)

        found, run = run_sql_rules(tmp_path, {"DM": _DM})

        assert (found, run.executed, run.skipped, run.could_not_run) == ({}, 0, 1, {})

    def test_a_rule_that_needs_an_absent_second_dataset_could_not_run(self, tmp_path: Path) -> None:
        _rule(tmp_path, _NOT_IN_DM)

        found, run = run_sql_rules(tmp_path, {"AE": _AE})

        assert found == {}
        assert run.could_not_run == {"ACME-AE-002": "the dataset DM is not in this run"}

    def test_an_unknown_column_could_not_run_and_names_the_column(self, tmp_path: Path) -> None:
        _rule(tmp_path, _SEVERITY.replace("AESEV IS NULL", "AESERR IS NULL"))

        _, run = run_sql_rules(tmp_path, {"AE": _AE})

        assert run.executed == 0
        assert 'unable to find column "AESERR"' in run.could_not_run["ACME-AE-001"]

    def test_a_bad_rule_file_is_not_loaded_and_the_others_run(self, tmp_path: Path) -> None:
        _rule(tmp_path, _SEVERITY)
        _rule(tmp_path, _NOT_IN_DM.replace("-- message:", "-- mesage:"))

        found, run = run_sql_rules(tmp_path, {"DM": _DM, "AE": _AE})

        assert run.executed == 1
        assert len(run.not_loaded) == 1
        assert run.not_loaded[0].startswith("ACME-AE-002.sql (line 2: unknown header key")
        assert [i.rule_id for i in found["AE"]] == ["ACME-AE-001", "ACME-AE-001"]

    def test_a_rule_cannot_change_the_data_of_the_next_rule(self, tmp_path: Path) -> None:
        """Each rule gets its own tables: a first rule that filters does not hide records."""
        _rule(tmp_path, _SEVERITY.replace("ACME-AE-001", "ACME-AE-000").replace("'Y'", "'N'"))
        _rule(tmp_path, _SEVERITY)

        found, run = run_sql_rules(tmp_path, {"AE": _AE})

        assert run.executed == 2
        assert [i.rule_id for i in found["AE"]] == ["ACME-AE-001", "ACME-AE-001"]


# ── The validator joins the SQL run with the engine runs ──────────────


_CLEAN_REPORT = {"Issue_Details": [], "Rules_Report": [{"core_id": "X", "status": "SUCCESS"}]}


@pytest.fixture
def engine_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """A fake CORE engine that finds nothing; returns the validate commands it got."""
    calls: list[list[str]] = []

    def run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if "validate" not in cmd:
            return subprocess.CompletedProcess(cmd, 0, "1.0.0\n", "")
        calls.append(cmd)
        out = Path(cmd[cmd.index("-o") + 1]).with_suffix(".json")
        out.write_text(json.dumps(_CLEAN_REPORT), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr("fleet.validation.official.subprocess.run", run)
    monkeypatch.setattr("fleet.validation.official._run_command", run)
    monkeypatch.delenv("FLEET_RULES_ENGINE", raising=False)
    return calls


@pytest.fixture
def validator(tmp_path: Path) -> OfficialCDISCValidator:
    core = tmp_path / "bin" / "core"
    core.parent.mkdir()
    core.touch()
    return OfficialCDISCValidator(core)


class TestValidatorJoinsTheSqlRun:
    def test_sql_findings_join_the_report_of_their_dataset(
        self, tmp_path: Path, validator: OfficialCDISCValidator, engine_calls: list
    ) -> None:
        rules = tmp_path / "rules"
        _rule(rules, _SEVERITY)
        _rule(rules, _NOT_IN_DM)

        results = validator.validate_datasets(
            {"DM": _DM, "AE": _AE}, standard="sdtmig", version="3-4", custom_rules=rules
        )

        ae, dm = results["AE"], results["DM"]
        assert [(i.rule_id, i.source) for i in ae.errors] == [
            ("ACME-AE-001", "custom"),
            ("ACME-AE-001", "custom"),
            ("ACME-AE-002", "custom"),
        ]
        assert (ae.status, dm.status) == ("FAIL", "PASS")
        assert [run.count_line() for run in dm.rule_runs] == [
            "Rules (engine run, official): 1 executed, 0 skipped, 0 could not run",
            "Rules (SQL run, custom): 2 executed, 0 skipped, 0 could not run, 0 not loaded",
        ]

    def test_a_folder_with_sql_rules_only_gets_no_custom_engine_run(
        self, tmp_path: Path, validator: OfficialCDISCValidator, engine_calls: list
    ) -> None:
        """CORE 1.0 stops on a rules folder with no rule file of its own."""
        rules = tmp_path / "rules"
        _rule(rules, _SEVERITY)

        validator.validate_datasets(
            {"AE": _AE}, standard="sdtmig", version="3-4", custom_rules=rules
        )

        assert len(engine_calls) == 1
        assert "-lr" not in engine_calls[0]

    def test_yaml_and_sql_rules_of_one_folder_both_run(
        self, tmp_path: Path, validator: OfficialCDISCValidator, engine_calls: list
    ) -> None:
        rules = tmp_path / "rules"
        _rule(rules, _SEVERITY)
        (rules / "FLEET-AE-001.yaml").write_text("Core: {Id: FLEET-AE-001}\n", encoding="utf-8")

        result = validator.validate_dataset(
            _AE,
            standard="sdtmig",
            version="3-4",
            dataset_name="AE",
            domain="AE",
            custom_rules=rules,
        )

        assert ["-lr" in cmd for cmd in engine_calls] == [False, True]
        assert [(run.source, run.runner) for run in result.rule_runs] == [
            ("official", "engine"),
            ("custom", "engine"),
            ("custom", "sql"),
        ]
        assert [i.usubjid for i in result.errors] == ["S1-001", "S1-003"]

    def test_a_single_dataset_run_names_the_dataset_a_rule_lacks(
        self, tmp_path: Path, validator: OfficialCDISCValidator, engine_calls: list
    ) -> None:
        rules = tmp_path / "rules"
        _rule(rules, _NOT_IN_DM)

        result = validator.validate_dataset(
            _AE,
            standard="sdtmig",
            version="3-4",
            dataset_name="AE",
            domain="AE",
            custom_rules=rules,
        )

        assert result.rule_runs[-1].problem_lines() == [
            "Could not run (custom): ACME-AE-002 (the dataset DM is not in this run)"
        ]
        assert result.is_valid, "a rule problem is not a data finding"


# ── fleet add-rule --sql, fleet check-rule, fleet check ───────────────


def _cli(argv: list[str]) -> int:
    try:
        cli.main(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    return 0


class TestScaffoldAndCheck:
    def test_the_scaffold_is_refused_until_its_placeholder_is_replaced(
        self, tmp_path: Path
    ) -> None:
        out = scaffold_sql_rule(
            domain="ae", description="AESEV is missing for a serious AE", output_dir=tmp_path
        )

        assert out.name == "FLEET-AE-001.sql"
        assert check_rule(out) == ["the query still holds the placeholder VARIABLE_NAME"]

        out.write_text(out.read_text(encoding="utf-8").replace("VARIABLE_NAME", "AESEV"))
        assert check_rule(out) == []

    def test_yaml_and_sql_rules_share_one_id_sequence(self, tmp_path: Path) -> None:
        scaffold_rule(domain="AE", description="d", output_dir=tmp_path)

        out = scaffold_sql_rule(domain="AE", description="d", output_dir=tmp_path)

        assert out.name == "FLEET-AE-002.sql"
        with pytest.raises(FileExistsError, match="already exists"):
            scaffold_rule(domain="AE", description="d", output_dir=tmp_path, rule_id="FLEET-AE-002")

    def test_add_rule_sql_writes_the_file_and_check_rule_reads_it(
        self, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        rules = tmp_path / "rules"
        argv = ["add-rule", "--sql", "--domain", "AE", "--prefix", "ACME", "--description"]

        assert _cli([*argv, "AESEV is missing for a serious AE", "--output", str(rules)]) == 0
        path = rules / "ACME-AE-001.sql"
        assert "Write the SELECT in ACME-AE-001.sql" in capsys.readouterr().out

        assert _cli(["check-rule", str(path)]) == 1
        path.write_text(_SEVERITY, encoding="utf-8")
        assert _cli(["check-rule", str(path)]) == 0
        out = capsys.readouterr().out
        assert "Type:      SQL (run by Fleet)" in out
        assert "Datasets:  AE" in out

    def test_fleet_check_fails_on_a_bad_sql_rule_and_on_an_id_used_twice(
        self, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        rules = tmp_path / "rules"
        _rule(rules, _NOT_IN_DM.replace("-- datasets: AE, DM", "-- datasets: AE"))
        _rule(rules, _SEVERITY)
        yaml_rule = scaffold_rule(
            domain="AE", description="d", output_dir=rules, rule_id="ACME-AE-009"
        )
        text = yaml_rule.read_text(encoding="utf-8").replace("VARIABLE_NAME", "AESEV")
        yaml_rule.write_text(text.replace("ACME-AE-009", "ACME-AE-001"), encoding="utf-8")
        config = tmp_path / "study_config.yaml"
        config.write_text("study_id: S\nvalidation:\n  custom_rules: rules\n", encoding="utf-8")

        assert _cli(["check", "--config", str(config)]) == 1

        out = capsys.readouterr().out
        assert "ACME-AE-002.sql: the query reads the table 'dm'" in out
        assert "duplicate rule ID ACME-AE-001 in ACME-AE-001.sql, ACME-AE-009.yaml" in out
