"""Fleet's own rules: the ADaMIG rules CDISC does not publish, and the agency rules.

The rule files in ``rules/`` use the CORE rule schema with two additions that
CORE 0.15 cannot run itself, so this module resolves them against the datasets
of the run (ADR 0084):

- **Data structure.** CORE stops with an error on ``Data Structures: BASIC DATA
  STRUCTURE``. Fleet finds the structure of each dataset and names the datasets.
- **Index names.** ``TRTPGyN`` stands for ``TRTPG1N``, ``TRTPG2N`` and so on.
  Fleet writes one rule for each index the dataset has.

``rules/register.yaml`` lists every source rule, with the ones Fleet does not
check yet.
"""

import copy
import re
from collections.abc import Iterator, Mapping
from functools import cache
from pathlib import Path
from typing import Literal, get_args

import polars as pl
import yaml

#: The agencies whose rules Fleet can add to the CDISC rules.
Authority = Literal["pmda", "fda"]
AUTHORITIES: tuple[str, ...] = get_args(Authority)
#: The standards each agency has rules for in Fleet. The others are in the register.
AUTHORITY_STANDARDS = {"pmda": ("adam", "sdtm"), "fda": ("sdtm",)}
_IG_NAMES = {"adam": "ADaMIG", "sdtm": "SDTMIG"}

RULES_DIR = Path(__file__).parent / "rules"

#: What each index letter of an ADaM variable name stands for.
_INDEX = {
    "xx": r"(?:0[1-9]|[1-9][0-9])",
    "zz": r"(?:0[1-9]|[1-9][0-9])",
    "y": r"[1-9][0-9]?",
    "w": r"[1-9][0-9]?",
    "*": r"[A-Z0-9_]+",
}
_INDEX_NAME = re.compile(r"xx|zz|y|w|\*")
#: A variable name with an index, as it stands in a message.
_WORD = re.compile(r"[A-Z*][A-Za-z0-9_*]*")
#: Operators that need no value, so the variable may be absent.
_PRESENCE = frozenset({"exists", "not_exists"})
_BDS_NAMES = frozenset({"PARAM", "PARAMCD", "AVAL", "AVALC"})
_OCCDS_NAME = re.compile(r"[A-Z]{2}(?:TERM|DECOD|TRT)")


def data_structure(name: str, columns: list[str]) -> str:
    """The ADaM data structure of a dataset, from its name and its variables.

    Args:
        name: Dataset name, for example ``"ADLB"``.
        columns: Its variable names.

    Returns:
        str: The CDISC class name, for example ``"BASIC DATA STRUCTURE"``.
            ``"ADAM OTHER"`` when nothing shows the structure.
    """
    if name.upper() == "ADSL":
        return "SUBJECT LEVEL ANALYSIS DATASET"
    if _BDS_NAMES & set(columns):
        return "BASIC DATA STRUCTURE"
    if name.upper() == "ADAE" or any(_OCCDS_NAME.fullmatch(c) for c in columns):
        return "OCCURRENCE DATA STRUCTURE"
    return "ADAM OTHER"


def is_adverse_event(name: str, columns: list[str]) -> bool:
    """Whether an occurrence dataset holds adverse events: it is ADAE, or it has AETERM."""
    return name.upper() == "ADAE" or "AETERM" in columns


@cache
def _load(folder: str) -> tuple[dict, ...]:
    files = sorted((RULES_DIR / folder).glob("*.yaml"))
    return tuple(yaml.safe_load(f.read_text(encoding="utf-8")) for f in files)


def select_rules(standard: str, version: str, authority: str | None = None) -> list[dict]:
    """The Fleet rules for one standard and IG version.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        version: Dotted IG version, for example ``"1.3"``.
        authority: An agency whose rules are added, or ``None``.

    Returns:
        list[dict]: The rules, not yet resolved against datasets. SDTM has
            agency rules only: CORE ships the SDTMIG rules.
    """
    rules = [*_load("adamig"), *_load("occds")] if standard == "adam" else []
    rules += _load(authority) if authority else ()
    wanted = (_IG_NAMES[standard], version)
    return [
        rule
        for rule in rules
        if any(
            (s["Name"], s["Version"]) == wanted for a in rule["Authorities"] for s in a["Standards"]
        )
    ]


def _conditions(check: dict) -> Iterator[dict]:
    """Yield each single condition of a CORE ``Check`` block."""
    for key in ("all", "any"):
        for part in check.get(key, ()):
            yield from _conditions(part) if part.keys() & {"all", "any"} else (part,)


def _others(condition: dict) -> list[str]:
    """The variables a condition compares its own variable with."""
    value, operator = condition.get("value"), condition["operator"]
    if operator in ("is_inconsistent_across_dataset", "is_not_unique_set"):
        return list(value)
    if operator in ("is_not_unique_relationship", "greater_than"):
        return [value]
    if operator == "not_equal_to" and isinstance(value, str) and len(value) > 1:
        return [value]
    return []


def _bindings(names: set[str], columns: list[str]) -> list[dict[str, str]]:
    """The index values for which a dataset has at least one of *names*."""
    found: dict[tuple, dict[str, str]] = {}
    wanted = {letter for name in names for letter in _INDEX_NAME.findall(name)}
    for name in names:
        letters = _INDEX_NAME.findall(name)
        if set(letters) != wanted:
            continue
        parts = [
            f"({_INDEX[p]})" if p in _INDEX else re.escape(p)
            for p in re.split(r"(xx|zz|y|w|\*)", name)
        ]
        pattern = re.compile("".join(parts))
        for column in columns:
            match = pattern.fullmatch(column)
            if match:
                binding = dict(zip(letters, match.groups(), strict=True))
                found.setdefault(tuple(sorted(binding.items())), binding)
    # *names* is a set: sort, so that two runs report in the same order.
    return [found[key] for key in sorted(found)]


def _fill(text: str, binding: dict[str, str]) -> str:
    return _INDEX_NAME.sub(lambda m: binding.get(m[0], m[0]), text)


def _resolve(rule: dict, names: set[str], binding: dict[str, str], frame: pl.DataFrame) -> dict:
    """The rule with real variable names and the operators the column types need."""
    out = copy.deepcopy(rule)
    for condition in _conditions(out["Check"]):
        others = _others(condition)
        condition["name"] = _fill(condition["name"], binding)
        if others:
            filled = [_fill(o, binding) for o in others]
            condition["value"] = filled if isinstance(condition["value"], list) else filled[0]
        kind = frame.schema.get(condition["name"])
        if condition["operator"] == "greater_than" and kind is not None and kind.is_temporal():
            # CORE reads a date as text: greater_than then finds nothing and says SUCCESS.
            condition["operator"] = "date_greater_than"
    message = out["Outcome"]["Message"]
    out["Outcome"]["Message"] = _WORD.sub(
        lambda m: _fill(m[0], binding) if m[0] in names else m[0], message
    )
    return out


def resolve_rules(rules: list[dict], frames: Mapping[str, pl.DataFrame]) -> dict[str, dict]:
    """Resolve the rules against the datasets of one engine run.

    Args:
        rules: Rules from :func:`select_rules`.
        frames: Dataset name to its frame.

    Returns:
        dict[str, dict]: Engine rule ID to the rule CORE can run. The part of
            the ID before ``"@"`` is the ID of the rule file.
    """
    structures = {name: data_structure(name, df.columns) for name, df in frames.items()}
    out: dict[str, dict] = {}
    for rule in rules:
        rule_id = rule["Core"]["Id"]
        if "Data Structures" not in rule["Scope"]:
            out[rule_id] = rule  # An SDTM rule: CORE knows its classes and the -- prefix.
            continue
        conditions = list(_conditions(rule["Check"]))
        names = {n for c in conditions for n in (c["name"], *_others(c))}
        valued = {
            n
            for c in conditions
            if c["operator"] not in _PRESENCE
            for n in (c["name"], *_others(c))
        }
        indexed = any(_INDEX_NAME.search(n) for n in names)
        for dataset, structure in structures.items():
            if structure not in rule["Scope"]["Data Structures"]["Include"]:
                continue
            frame = frames[dataset]
            if "Subclasses" in rule["Scope"] and not is_adverse_event(dataset, frame.columns):
                continue
            bindings = _bindings(names, frame.columns) if indexed else [{}]
            for binding in bindings:
                if indexed and not {_fill(n, binding) for n in valued} <= set(frame.columns):
                    continue
                engine_id = f"{rule_id}@{dataset}" + "".join(f".{v}" for v in binding.values())
                resolved = _resolve(rule, names, binding, frame)
                resolved["Core"]["Id"] = engine_id
                resolved["Scope"] = {
                    "Classes": {"Include": ["ALL"]},
                    "Domains": {"Include": [dataset]},
                }
                out[engine_id] = resolved
    return out


def write_rules(rules: Mapping[str, dict], folder: Path) -> None:
    """Write the resolved rules to *folder*, one file each, for the engine's ``-lr``."""
    folder.mkdir(parents=True)
    for number, rule in enumerate(rules.values()):
        text = yaml.safe_dump(rule, sort_keys=False)
        (folder / f"{number:04d}.yaml").write_text(text, encoding="utf-8")


#: How much a status says when one rule file ran as several engine rules.
_STATUS_ORDER = ("SKIPPED", "SUCCESS", "ISSUE_REPORTED")


def merge_report(report: dict) -> dict:
    """Give each row of an engine report the ID of its rule file.

    One rule file can run as several engine rules (one per dataset and index).
    ``Rules_Report`` keeps one row per file, with the status that says most.
    An engine rule that stopped with an error keeps its own ID, so the
    findings of the same file on other datasets are not lost.
    """
    rows: dict[str, dict] = {}
    stopped = set()
    for row in report.get("Rules_Report") or []:
        status = str(row.get("status", "")).upper().replace(" ", "_")
        if status not in _STATUS_ORDER:
            stopped.add(row.get("core_id"))
            rows[str(row.get("core_id"))] = row
            continue
        rule_id = str(row.get("core_id")).partition("@")[0]
        kept = rows.get(rule_id)
        if kept is None or _STATUS_ORDER.index(status) > _STATUS_ORDER.index(kept["status"]):
            rows[rule_id] = {**row, "core_id": rule_id, "status": status}
    issues = [
        item
        if item.get("core_id") in stopped
        else {**item, "core_id": str(item.get("core_id")).partition("@")[0]}
        for item in report.get("Issue_Details") or []
    ]
    return {**report, "Rules_Report": list(rows.values()), "Issue_Details": issues}
