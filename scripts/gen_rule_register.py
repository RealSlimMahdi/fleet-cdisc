"""Build the register of source rules: what Fleet checks and what it does not check yet.

The register lists each requirement of its sources, so that no rule is
forgotten silently:

- the variable definitions of the ADaMIG and of the OCCDS guides, from the
  CDISC Library API;
- the ADaM and SDTM sheets of the PMDA Validation Rules;
- the FDA Validator Rules, the rows for SDTMIG.

It keeps facts only (IDs, variables, versions, severity), not the source text.
``scripts/gen_validation_rules.py`` then writes the rules and sets ``status``,
``rule`` and ``reason``.

Usage::

    uv run python scripts/gen_rule_register.py --adamig DIR --pmda FILE.xlsx \
        --fda FILE.xlsx --core RULES.json

``DIR`` holds ``adamig-1-0.json`` to ``adamig-1-3.json``, each the answer of
``/mdr/adam/adamig-<version>`` of the CDISC Library API, and the same for
``adam-occds-1-0.json`` and ``adam-occds-1-1.json``. ``RULES.json`` is the
output of ``core list-rules``: it shows which FDA rules CORE checks already.
"""

import argparse
import json
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

import yaml

REGISTER = Path(__file__).parents[1] / "src/fleet/validation/rules/register.yaml"
VERSIONS = ("1.0", "1.1", "1.2", "1.3")
KEPT = ("status", "reason", "rule")
HEADER = """\
# Source rules and their status in Fleet. Generated: do not edit.
# To add a check, edit scripts/gen_validation_rules.py and run it.
#
# status: implemented      a Fleet rule checks it (named in `rule`)
#         in_core          the CDISC rules check it already (named in `core`)
#         in_fleet         DatasetChecker.check() compares the data with the define.yaml
#         not_implemented  a candidate for a new feature
#         not_relevant     it does not fit SDTMIG 3.4, or it reports correct data (see `reason`)
#         not_checkable    the data cannot show it, or it is not a requirement (see `reason`)
"""

_NAME = r"[A-Z*][A-Za-z0-9*]*[A-Z0-9*yzwx]"
#: Requirement kind to the fixed phrase the ADaMIG states it with.
PHRASES = {
    "needs": re.compile(rf"\b({_NAME}) cannot be present unless ({_NAME}) is also present"),
    "one_to_one": re.compile(
        r"one-to-one (?:relationship|map(?:ping)?)(?P<before>[^.]*?) between "
        rf"({_NAME}) and ({_NAME})(?P<after>[^.]*)"
    ),
    "both_or_none": re.compile(
        rf"When ({_NAME}) and ({_NAME}) are present, then on a given record, either both"
    ),
    "required_if_present": re.compile(rf"\b({_NAME}) is required (?:if|when) ({_NAME}) is present"),
    "not_one_to_one": re.compile(r"[Nn]ot necessarily a one-to-one map(?:ping)? to ([A-Z]+)"),
}
#: The text that names the group of a one-to-one relationship, to its variable.
GROUPS = {
    "PARAMCD": re.compile(r"within a (?:given )?(?:parameter|PARAM)"),
    "USUBJID": re.compile(r"within a subject"),
    "APERIOD": re.compile(r"within a value of APERIOD"),
}
#: Any other sentence that states a requirement: a person must read it.
_OTHER = re.compile(r"\b(?:must|required (?:if|when)|cannot be)\b")
_SPREADSHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _variables(node: object, names: tuple[str, ...] = ()) -> Iterator[tuple[str, dict]]:
    """Yield ``(data structure, variable)`` for each variable of an ADaMIG product."""
    if isinstance(node, dict):
        if {"core", "name", "description"} <= node.keys():
            yield names[1] if len(names) > 1 else "", node
            return
        inner = (*names, node["name"]) if node.get("name") else names
        for key, value in node.items():
            if key != "_links":
                yield from _variables(value, inner)
    elif isinstance(node, list):
        for value in node:
            yield from _variables(value, names)


def _values(structure: str, variable: dict) -> Iterator[dict]:
    """Yield the allowed values of one variable, when the guide lists them."""
    allowed = sorted(variable.get("valueList") or [])
    if allowed:
        name = variable["name"]
        yield {
            "id": f"{structure}.{name}.values",
            "kind": "values",
            "variables": [name],
            "values": [int(v) if v.isdigit() else v for v in allowed],
        }


#: The CDISC codelists that take no new term, by NCI code. The terms are those of
#: every published version since 2014, so a study on an old package passes.
FIXED_CODELISTS: dict[str, tuple[str, list[str]]] = {
    "C81223": ("DATEFL", ["Y", "M", "D"]),
    "C81226": ("TIMEFL", ["H", "M", "S"]),
    "C81225": ("PARAMTYP", ["DERIVED"]),
    "C66781": ("AGEU", ["YEARS", "MONTHS", "WEEKS", "DAYS", "HOURS"]),
    "C66731": ("SEX", ["F", "M", "U", "UNDIFFERENTIATED", "INTERSEX"]),
}


def _codelist(structure: str, variable: dict) -> Iterator[dict]:
    """Yield the codelist of one variable, when CDISC allows no new term in it."""
    links = variable.get("_links", {}).get("codelist") or []
    codes = {link["href"].rpartition("/")[2] for link in links}
    if len(codes) == 1 and (code := codes.pop()) in FIXED_CODELISTS:
        name, (codelist, terms) = variable["name"], FIXED_CODELISTS[code]
        yield {
            "id": f"{structure}.{name}.codelist",
            "kind": "codelist",
            "variables": [name],
            "codelist": codelist,
            "values": terms,
        }


def _requirements(structure: str, variable: dict) -> Iterator[dict]:
    """Yield the testable requirements one variable definition states."""
    name, text = variable["name"], variable["description"].replace("\\n", " ")
    text = re.sub(r"\(i\.e\.,[^)]*\)\s*", "", text)
    text = text.replace("DTHCGy", "DTHCGRy")  # A typing error in the ADaMIG.
    text = re.sub(
        r"one-to-one mapping (?:with|to) PARAM\b",
        f"one-to-one mapping between {name} and PARAM",
        text,
    )
    if variable["core"] == "Req":
        yield {"id": f"{structure}.{name}.required", "kind": "required", "variables": [name]}
    yield from _values(structure, variable)
    yield from _codelist(structure, variable)
    left = text
    for kind, phrase in PHRASES.items():
        for match in phrase.finditer(text):
            found = re.findall(_NAME, match[0])
            names = [name, match[1]] if kind == "not_one_to_one" else found[:2]
            if kind == "one_to_one":
                names = [match[2], match[3]]
            left = left.replace(match[0], "")
            if kind in ("one_to_one", "both_or_none"):
                names = [name, *(n for n in names if n != name)]
            row = {
                "id": f"{structure}.{names[0]}.{kind}.{names[1]}",
                "kind": kind,
                "variables": names[:2],
            }
            if kind == "one_to_one":
                where = match["before"] + match["after"]
                group = next((g for g, p in GROUPS.items() if p.search(where)), None)
                if group:
                    row |= {"id": f"{row['id']}.by_{group}", "group": group}
            yield row
    # What is left of a sentence whose requirement has its own row.
    left = re.sub(r"(?:either both )?must be populated or both must be null", "", left)
    left = re.sub(r"there must be a\s*\.", "", left, flags=re.IGNORECASE)
    if _OTHER.search(left):
        yield {"id": f"{structure}.{name}.text", "kind": "text", "variables": [name]}


def adamig_requirements(folder: Path) -> list[dict]:
    """The requirements of every ADaMIG version, one row per requirement."""
    rows: dict[str, dict] = {}
    for version in VERSIONS:
        product = json.loads((folder / f"adamig-{version.replace('.', '-')}.json").read_text())
        for structure, variable in _variables(product):
            for row in _requirements(structure, variable):
                versions = rows.setdefault(row["id"], {**row, "versions": []})["versions"]
                if version not in versions:
                    versions.append(version)
    return list(rows.values())


def occds_requirements(folder: Path) -> list[dict]:
    """The requirements of the OCCDS guides 1.0 and 1.1, one row per requirement.

    ``versions`` are OCCDS versions. ``ADAE`` rows are the requirements for
    adverse events: OCCDS 1.1 lists them apart, OCCDS 1.0 states them in the text.
    """
    rows: dict[str, dict] = {}
    for version in ("1.0", "1.1"):
        product = json.loads(
            (folder / f"adam-occds-{version.replace('.', '-')}.json").read_text(encoding="utf-8")
        )
        for structure, variable in _variables(product):
            adverse = structure == "AE"
            found = list(_requirements("OCCDS", variable))
            if adverse:
                found = [row for row in found if row["kind"] == "required"]
            for_ae = "Required for Adverse Event data" in variable["description"]
            if version == "1.0" and (variable["core"] == "Req" or for_ae):
                if variable["name"] != "CMTRT":
                    found.append({"kind": "required", "variables": [variable["name"]], "ae": True})
            for row in found:
                if row["variables"][0] in ("STUDYID", "USUBJID") and "id" not in row:
                    continue
                if adverse and row["variables"][0] in ("STUDYID", "USUBJID"):
                    continue  # Every occurrence dataset needs them: the OCCDS row covers ADAE.
                if adverse or row.pop("ae", False) or row["kind"] == "values":
                    row["variables"] = [n.replace("--", "AE") for n in row["variables"]]
                    owner = "OCCDS" if row["kind"] == "values" else "ADAE"
                    row["id"] = f"{owner}.{row['variables'][0]}.{row['kind']}"
                versions = rows.setdefault(row["id"], {**row, "versions": []})["versions"]
                if version not in versions:
                    versions.append(version)
    return list(rows.values())


def _sheet(workbook: Path, name: str) -> list[dict[str, str]]:
    """The rows of one Excel sheet, each as column letter to text."""
    with zipfile.ZipFile(workbook) as book:
        strings = [
            "".join(t.text or "" for t in item.iter(f"{_SPREADSHEET}t"))
            for item in ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
        ]
        sheets = ElementTree.fromstring(book.read("xl/workbook.xml")).iter(f"{_SPREADSHEET}sheet")
        number = [s.get("name") for s in sheets].index(name) + 1
        root = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{number}.xml"))
    rows = []
    for row in root.iter(f"{_SPREADSHEET}row"):
        cells = {}
        for cell in row:
            value = cell.find(f"{_SPREADSHEET}v")
            if value is not None and value.text is not None:
                text = strings[int(value.text)] if cell.get("t") == "s" else value.text
                cells[re.sub(r"\d", "", cell.get("r", ""))] = text.strip()
        rows.append(cells)
    return rows


def pmda_rules(workbook: Path) -> list[dict]:
    """The rules of the PMDA ADaM sheet, one row per rule ID."""
    rows = []
    for cells in _sheet(workbook, "ADaM Rules"):
        if not re.fullmatch(r"[A-Z]{2}\d+[A-Z]?", cells.get("A", "")):
            continue
        rows.append(
            {
                "id": cells["A"],
                "severity": cells.get("E", ""),
                "datasets": [d.strip() for d in cells.get("D", "").split(",") if d.strip()],
                "variables": sorted(set(re.findall(rf"(?<!\w){_NAME}", cells.get("B", "")))),
                "versions": [v for v, c in zip(VERSIONS, "FGHI", strict=True) if cells.get(c)],
            }
        )
    return rows


def _core_rules(listing: Path) -> dict[str, dict[str, set[str]]]:
    """CDISC rule ID to the CORE rules that check it, by SDTMIG version."""
    found: dict[str, dict[str, set[str]]] = {}
    for rule in json.loads(listing.read_text(encoding="utf-8")):
        for authority in rule["authorities"]:
            for standard in authority["Standards"]:
                if standard["Name"] != "SDTMIG":
                    continue
                for reference in standard["References"]:
                    source = str(reference["Rule_Identifier"]["Id"])
                    versions = found.setdefault(source, {})
                    versions.setdefault(str(standard["Version"]), set()).add(rule["core_id"])
    return found


def fda_rules(workbook: Path, core: Path) -> list[dict]:
    """The SDTMIG rows of the FDA sheet, with the CORE rules that check each one.

    The sheet names the CDISC rule behind a row in ``Publisher ID``, and CORE
    cites the same ID. The sheet has no column for SDTMIG 3.4.
    """
    checked = _core_rules(core)
    rows = []
    for cells in _sheet(workbook, "FDA Validator Rules v1.6"):
        if not re.fullmatch(r"[A-Z]{2}\d+[A-Z]?", cells.get("A", "")):
            continue
        if not any(cells.get(column) for column in "GHIJ"):
            continue  # SEND only
        by_version: dict[str, set[str]] = {}
        for source in re.findall(r"[A-Z]+\d+", cells.get("C", "")):
            for version, rules in checked.get(source, {}).items():
                by_version.setdefault(version, set()).update(rules)
        row: dict = {
            "id": cells["A"],
            "publisher": cells.get("C", ""),
            "domains": [d.strip() for d in cells.get("F", "").split(",") if d.strip()],
            "versions": [v for v, c in (("3.2", "I"), ("3.3", "J")) if cells.get(c)],
        }
        if by_version:
            row["core"] = {v: sorted(r) for v, r in sorted(by_version.items())}
        rows.append(row)
    return rows


def pmda_sdtm_rules(workbook: Path, fda: list[dict]) -> list[dict]:
    """The rows of the PMDA SDTM sheet for SDTMIG 3.2, 3.3 and 3.4.

    The sheet names no CDISC rule, but it shares most IDs with the FDA sheet,
    so the CORE rules of a row are those of the FDA row with the same ID.
    """
    core = {row["id"]: row["core"] for row in fda if "core" in row}
    rows = []
    for cells in _sheet(workbook, "SDTM Rules"):
        if not re.fullmatch(r"[A-Z]{2}\d+[A-Z]?", cells.get("A", "")):
            continue
        row: dict = {
            "id": cells["A"],
            "severity": cells.get("E", ""),
            "domains": [d.strip() for d in cells.get("D", "").split(",") if d.strip()],
            "versions": [v for v, c in (("3.2", "H"), ("3.3", "I"), ("3.4", "J")) if cells.get(c)],
        }
        if cells["A"] in core:
            row["core"] = {version: list(rules) for version, rules in core[cells["A"]].items()}
        rows.append(row)
    return rows


def build(
    adamig: Path, pmda: Path, fda: Path, core: Path, register: Path = REGISTER
) -> dict[str, list[dict]]:
    """The register content, with the status of the present file kept."""
    old = yaml.safe_load(register.read_text(encoding="utf-8")) if register.exists() else {}
    fda_rows = fda_rules(fda, core)
    sources = {
        "adamig": adamig_requirements(adamig),
        "occds": occds_requirements(adamig),
        "pmda_adam_6_0": pmda_rules(pmda),
        "pmda_sdtm_6_0": pmda_sdtm_rules(pmda, fda_rows),
        "fda_sdtm_1_6": fda_rows,
    }
    for source, rows in sources.items():
        kept = {row["id"]: row for row in old.get(source, [])}
        for row in rows:
            row["status"] = "not_implemented"
            if row.get("kind") == "not_one_to_one":
                row["status"] = "not_checkable"
                row["reason"] = "The ADaMIG allows several categories for one value."
            row.update({k: v for k, v in kept.get(row["id"], {}).items() if k in KEPT})
    return sources


def dump(content: dict[str, list[dict]]) -> str:
    """The text of the register file."""
    return HEADER + yaml.safe_dump(content, sort_keys=False, width=100, default_flow_style=None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--adamig", type=Path, required=True)
    parser.add_argument("--pmda", type=Path, required=True)
    parser.add_argument("--fda", type=Path, required=True)
    parser.add_argument("--core", type=Path, required=True)
    args = parser.parse_args()
    content = build(args.adamig, args.pmda, args.fda, args.core)
    REGISTER.write_text(dump(content), encoding="utf-8")
    for source, rows in content.items():
        print(f"{source}: {len(rows)} rows")


if __name__ == "__main__":
    main()
