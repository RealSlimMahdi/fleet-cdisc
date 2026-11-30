"""SQL rules: custom rules written as one ``SELECT``, run by Fleet on Polars SQL.

A SQL rule is one ``.sql`` file in the custom rules directory.  Its comment
header names the rule, and its ``SELECT`` returns the records that break
the rule::

    -- id: ACME-AE-001
    -- message: AESEV is missing for a serious AE
    -- datasets: AE

    SELECT USUBJID, AESEQ, AESER, AESEV
    FROM ae
    WHERE AESER = 'Y' AND AESEV IS NULL

CORE has no SQL rule type (ADR-0078), so Fleet runs these rules itself,
in process, next to the two engine runs.  The findings join the same
report with the source ``custom``.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import polars as pl

from fleet.validation.models import RuleRun, Severity, ValidationIssue

if TYPE_CHECKING:
    from collections.abc import Mapping

#: The header keys of a SQL rule file; the first three are required.
HEADER_KEYS: tuple[str, ...] = ("id", "message", "datasets", "description")
_REQUIRED_KEYS = HEADER_KEYS[:3]

#: A header line: ``-- key: value``, with a one-word key.
_KEY_LINE = re.compile(r"^--\s*([A-Za-z_]+)\s*:\s*(.*)$")
_ID = re.compile(r"[A-Za-z0-9_-]+")
_DATASET = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
#: Polars SQL table functions that read a file (``read_csv('/path')``).
_FILE_FUNCTION = re.compile(r"\bread_[a-z_]+\s*\(", re.IGNORECASE)
#: The placeholder that ``fleet add-rule --sql`` writes.
PLACEHOLDER = "VARIABLE_NAME"
#: What a null value reads as in the record line of a finding.
MISSING = "(missing)"


@dataclass(frozen=True)
class SqlRule:
    """One SQL rule, read from its ``.sql`` file.

    Attributes:
        rule_id: The rule ID (``"ACME-AE-001"``), also the file stem.
        message: The message of each finding.
        datasets: The datasets the query reads, upper case.  The first
            one owns the findings.
        sql: The query, without its comments.
        path: The rule file.
    """

    rule_id: str
    message: str
    datasets: tuple[str, ...]
    sql: str
    path: Path

    @property
    def dataset(self) -> str:
        """The dataset the findings belong to: the first of ``datasets``."""
        return self.datasets[0]


def sql_rule_files(directory: Path) -> list[Path]:
    """The ``.sql`` rule files of *directory*, sorted by name."""
    return sorted(directory.glob("*.sql")) if directory.is_dir() else []


def _strip_comments(sql: str) -> tuple[str, str]:
    """Return *sql* without comments, and the same text without string literals too.

    A ``--`` or ``/*`` inside a quoted string is data, not a comment.  The
    second text is for keyword checks: a word inside a string is not SQL.
    """
    code: list[str] = []
    bare: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if sql.startswith("--", i):
            end = sql.find("\n", i)
            i = n if end == -1 else end
        elif sql.startswith("/*", i):
            end = sql.find("*/", i + 2)
            i = n if end == -1 else end + 2
            code.append(" ")
            bare.append(" ")
        elif ch in ("'", '"'):
            end = i + 1
            while end < n:
                if sql[end] == ch:
                    if sql.startswith(ch * 2, end):  # a doubled quote is an escaped quote
                        end += 2
                        continue
                    break
                end += 1
            literal = sql[i : end + 1]
            code.append(literal)
            # A double-quoted name is an identifier: keep it for the keyword checks.
            bare.append(literal if ch == '"' else "''")
            i = end + 1
        else:
            code.append(ch)
            bare.append(ch)
            i += 1
    return "".join(code).strip(), "".join(bare).strip()


def _split_header(text: str) -> tuple[dict[str, str], list[str], str]:
    """Split a rule file into its header keys, the header problems and the query text."""
    keys: dict[str, str] = {}
    problems: list[str] = []
    lines = text.splitlines()
    body_start = len(lines)
    for number, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("--"):
            body_start = number
            break
        match = _KEY_LINE.match(stripped)
        if match is None:
            continue  # a free comment
        key, value = match[1].lower(), match[2].strip()
        if key not in HEADER_KEYS:
            close = difflib.get_close_matches(key, HEADER_KEYS, n=1)
            hint = f" Did you mean '{close[0]}'?" if close else ""
            problems.append(
                f"line {number + 1}: unknown header key '{match[1]}'.{hint} "
                f"The keys are: {', '.join(HEADER_KEYS)}."
            )
        elif key in keys:
            problems.append(f"line {number + 1}: the header key '{key}' is given twice")
        else:
            keys[key] = value
    return keys, problems, "\n".join(lines[body_start:])


def read_sql_rule(path: Path) -> tuple[SqlRule | None, list[str]]:
    """Read one SQL rule file and check it without data.

    The checks: the header keys, the rule ID against the file name, one
    ``SELECT`` statement only, no file-reading function, no placeholder,
    the SQL syntax, and that every table is named in ``datasets``.  A
    column name is not checked: it needs the data.

    Args:
        path: The ``.sql`` rule file.

    Returns:
        tuple[SqlRule | None, list[str]]: The rule and ``[]`` when the
        file is valid, else ``None`` and the problems.

    Examples:
        ``rule, problems = read_sql_rule(Path("metadata/custom_rules/ACME-AE-001.sql"))``
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return None, [f"cannot read the file: {exc}"]

    keys, problems, body = _split_header(text)
    for key in _REQUIRED_KEYS:
        if not keys.get(key):
            problems.append(f"the header key '{key}' is missing or empty (-- {key}: ...)")

    rule_id = keys.get("id", "")
    if rule_id and not _ID.fullmatch(rule_id):
        problems.append(f"invalid id {rule_id!r}: use only letters, digits, '_' and '-'")
    elif rule_id and path.stem != rule_id:
        problems.append(
            f"the file name must be the rule ID: rename the file to {rule_id}.sql, "
            f"or set id to {path.stem}"
        )

    datasets = tuple(d.strip().upper() for d in keys.get("datasets", "").split(",") if d.strip())
    for name in datasets:
        if not _DATASET.fullmatch(name):
            problems.append(f"invalid dataset name {name!r} in datasets")

    sql, bare = _strip_comments(body)
    sql, bare = sql.rstrip("; \n\t"), bare.rstrip("; \n\t")
    if not sql:
        problems.append("the file has no query: write one SELECT after the header")
    else:
        first = (re.match(r"[A-Za-z]+", bare) or [""])[0].upper()
        if first not in ("SELECT", "WITH"):
            problems.append(
                "a SQL rule is one SELECT that returns the bad records: "
                f"the query starts with {first or bare[:10]!r}"
            )
        if ";" in bare:
            problems.append("a SQL rule is one statement: remove the ';' inside the query")
        if _FILE_FUNCTION.search(bare):
            problems.append(
                "a SQL rule reads only the datasets of the run: remove the read_...() function"
            )
        if PLACEHOLDER in bare:
            problems.append(f"the query still holds the placeholder {PLACEHOLDER}")

    if not problems:
        problems.extend(_parse_problems(sql, datasets))
    if problems:
        return None, problems
    return SqlRule(rule_id, keys["message"], datasets, sql, path), []


def _tables(frames: Mapping[str, pl.LazyFrame]) -> pl.SQLContext:
    """A SQL context with each dataset as a table, under its lower and upper case name."""
    named: dict[str, pl.LazyFrame] = {}
    for name, frame in frames.items():
        named[name.lower()] = frame
        named[name.upper()] = frame
    return pl.SQLContext(frames=named)


def _parse_problems(sql: str, datasets: tuple[str, ...]) -> list[str]:
    """The syntax and table-name problems of *sql*, found on tables with no column.

    The schema of the query is resolved, not only the query built: Polars 2
    names an unknown table only then.
    """
    try:
        _tables({name: pl.LazyFrame() for name in datasets}).execute(sql).collect_schema()
    except pl.exceptions.PolarsError as exc:
        reason = _reason(exc, datasets)
        # A table with no column cannot resolve a column name: that is not a rule problem.
        return [reason] if reason.startswith(("SQL syntax", "the query reads")) else []
    return []


def _reason(exc: Exception, datasets: tuple[str, ...]) -> str:
    """One line that says why a query could not run."""
    line = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
    table = re.search(r"relation '([^']+)' was not found", line)
    if table:
        return (
            f"the query reads the table '{table[1]}', which is not in the header key "
            f"datasets ({', '.join(datasets)})"
        )
    if "sql parser error" in line:
        return "SQL syntax: " + line.split("sql parser error:", 1)[-1].strip()
    if "only one) statement" in line:
        return "SQL syntax: a SQL rule is one statement"
    return line[:300]


def _blank_is_missing(frame: pl.LazyFrame) -> pl.LazyFrame:
    """Read blank text as NULL, as SAS and the CORE ``empty`` operator do."""
    text = pl.col(pl.String)
    return frame.with_columns(
        pl.when(text.str.strip_chars() == "").then(None).otherwise(text).name.keep()
    )


def _whole_number(value: object) -> int | None:
    """*value* as an int when it is a whole number (a ``--SEQ`` value), else ``None``."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return int(value) if value == int(value) else None
    except (ValueError, OverflowError):  # NaN or infinity
        return None


def _issues(rule: SqlRule, found: pl.DataFrame) -> list[ValidationIssue]:
    """One finding per returned record.

    ``USUBJID`` and the ``--SEQ`` column of the rule's dataset locate the
    record; every other returned column is a checked variable.
    """
    seq_column = f"{rule.dataset}SEQ"
    checked = [c for c in found.columns if c not in ("USUBJID", seq_column)]
    issues = []
    for record in found.iter_rows(named=True):
        seq = record.get(seq_column)
        usubjid = record.get("USUBJID")
        issues.append(
            ValidationIssue(
                severity=Severity.ERROR,
                rule_id=rule.rule_id,
                message=rule.message,
                variable=", ".join(checked) or None,
                source="custom",
                usubjid=str(usubjid) if usubjid is not None else None,
                seq=_whole_number(seq),
                values=[MISSING if record[c] is None else str(record[c]) for c in checked] or None,
            )
        )
    return issues


def run_sql_rules(
    rules_dir: Path,
    datasets: Mapping[str, pl.DataFrame | pl.LazyFrame],
) -> tuple[dict[str, list[ValidationIssue]], RuleRun] | None:
    """Run every SQL rule of *rules_dir* on *datasets*.

    Each rule runs in its own SQL context, on the datasets its header
    names.  Blank text reads as NULL.  A rule whose first dataset is not
    in the run is skipped; a rule that needs another dataset that is not
    in the run could not run, and the reason names the dataset.

    Args:
        rules_dir: The custom rules directory.
        datasets: Dataset name (``"AE"``) to its frame: the datasets of
            this validation run.

    Returns:
        ``None`` when the directory holds no ``.sql`` file.  Else the
        findings per dataset name, and the counts of the SQL run.

    Examples:
        Run the SQL rules of a study on DM and AE::

            found, run = run_sql_rules(Path("metadata/custom_rules"), {"DM": dm, "AE": ae})
            found["AE"][0].rule_id  # "ACME-AE-001"
            run.count_line()  # "Rules (SQL run, custom): 1 executed, ..."
    """
    files = sql_rule_files(rules_dir)
    if not files:
        return None

    by_upper = {name.upper(): name for name in datasets}
    frames = {
        name.upper(): _blank_is_missing(frame.lazy() if isinstance(frame, pl.DataFrame) else frame)
        for name, frame in datasets.items()
    }
    found: dict[str, list[ValidationIssue]] = {}
    run = RuleRun(source="custom", runner="sql")
    for path in files:
        rule, problems = read_sql_rule(path)
        if rule is None:
            run.not_loaded.append(f"{path.name} ({problems[0]})")
            continue
        if rule.dataset not in frames:
            run.skipped += 1
            continue
        absent = [name for name in rule.datasets if name not in frames]
        if absent:
            run.could_not_run[rule.rule_id] = f"the dataset {', '.join(absent)} is not in this run"
            continue
        try:
            context = _tables({name: frames[name] for name in rule.datasets})
            result = context.execute(rule.sql).collect()
        except (pl.exceptions.PolarsError, OSError) as exc:
            run.could_not_run[rule.rule_id] = _reason(exc, rule.datasets)
            continue
        run.executed += 1
        if result.height:
            found.setdefault(by_upper[rule.dataset], []).extend(_issues(rule, result))
    return found, run


# ── Scaffold ──────────────────────────────────────────────────────────


def sql_rule_text(rule_id: str, domain: str, description: str) -> str:
    """The text of a new SQL rule file, with a placeholder query."""
    message = " ".join(description.split())
    table = domain.lower()
    return (
        f"-- id: {rule_id}\n"
        f"-- message: {message}\n"
        f"-- datasets: {domain.upper()}\n"
        "--\n"
        "-- A SQL rule is one SELECT. It returns the records that break the rule.\n"
        "-- The tables are the datasets named above. To read a second dataset, add\n"
        f"-- its name (datasets: {domain.upper()}, DM) and join it. Blank text is NULL.\n"
        f"-- Return USUBJID and {domain.upper()}SEQ (when the dataset has it) to locate\n"
        "-- the record, then the variables that the rule checks.\n"
        "--\n"
        f"-- Then run: uv run fleet check-rule {rule_id}.sql\n"
        "\n"
        f"SELECT USUBJID, {PLACEHOLDER}\n"
        f"FROM {table}\n"
        f"WHERE {PLACEHOLDER} IS NULL\n"
    )
