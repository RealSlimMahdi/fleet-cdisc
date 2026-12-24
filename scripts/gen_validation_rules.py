"""Write Fleet's validation rules from the register, and mark each row the rules cover.

Reads ``src/fleet/validation/rules/register.yaml`` (see
``scripts/gen_rule_register.py``) and writes one CORE rule file per check to
``rules/adamig`` and ``rules/pmda``. Two rows that state the same check share
one rule, so one problem gives one finding.

Usage::

    uv run python scripts/gen_validation_rules.py          # write
    uv run python scripts/gen_validation_rules.py --check  # fail when stale (CI)
"""

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1] / "src/fleet/validation/rules"
STRUCTURES = {
    "ADSL": "SUBJECT LEVEL ANALYSIS DATASET",
    "BDS": "BASIC DATA STRUCTURE",
    "OCCDS": "OCCURRENCE DATA STRUCTURE",
    "OTHER": "ADAM OTHER",
}
#: Dataset names of the PMDA sheet to the structure Fleet finds. The device
#: datasets (ADDL, MDBDS, MDOCCDS) belong to another guide and are left out.
PMDA_DATASETS = {
    "ADSL": "ADSL",
    "BDS": "BDS",
    "ADNCA": "BDS",
    "OCCDS": "OCCDS",
    "ADAE": "OCCDS",
    "ADAMOTHER": "OTHER",
}

NULL_COUNTS = "CORE counts a null as a value here, so correct data would give a finding."
type Check = tuple[dict, str]


def _is(name: str, operator: str, value: object = None) -> dict:
    return {"name": name, "operator": operator} | ({} if value is None else {"value": value})


def _all(*conditions: dict) -> dict:
    return {"all": list(conditions)}


def _any(*conditions: dict) -> dict:
    return {"any": list(conditions)}


def _names(names: list[str], word: str) -> str:
    return f" {word} ".join(names)


# Each builder gives the CORE check and the message of the finding.


def needs(name: str, *others: str) -> Check:
    """*name* is present, but none of *others* is."""
    subject = "is not" if len(others) == 1 else "are not"
    absent = [_is(o, "not_exists") for o in others]
    return _all(_is(name, "exists"), *absent), (
        f"{name} is present, but {_names([*others], 'and')} {subject}"
    )


def needs_each(name: str, *others: str) -> Check:
    """*name* is present, but at least one of *others* is not."""
    absent = _any(*(_is(o, "not_exists") for o in others))
    return _all(_is(name, "exists"), absent), (
        f"{name} is present, but {_names([*others], 'or')} is not"
    )


def one_needs(names: list[str], other: str) -> Check:
    """One of *names* is present, but *other* is not."""
    present = _any(*(_is(n, "exists") for n in names))
    return _all(present, _is(other, "not_exists")), (
        f"{_names(names, 'or')} is present, but {other} is not"
    )


def both_need(names: list[str], other: str) -> Check:
    """All *names* are present, but *other* is not."""
    return _all(*(_is(n, "exists") for n in names), _is(other, "not_exists")), (
        f"{_names(names, 'and')} are present, but {other} is not"
    )


def absent(*names: str) -> Check:
    """None of *names* is present."""
    verb = "is not" if len(names) == 1 else "are not"
    return _all(*(_is(n, "not_exists") for n in names)), f"{_names([*names], 'and')} {verb} present"


def filled(name: str, *others: str) -> Check:
    """*name* is populated, but at least one of *others* is null."""
    null = [_is(o, "empty") for o in others]
    condition = null[0] if len(null) == 1 else _any(*null)
    return _all(_is(name, "non_empty"), condition), (
        f"{name} is populated, but {_names([*others], 'or')} is null"
    )


def pair(a: str, b: str) -> Check:
    """Only one of *a* and *b* is populated."""
    return _any(
        _all(_is(a, "non_empty"), _is(b, "empty")), _all(_is(a, "empty"), _is(b, "non_empty"))
    ), f"Only one of {a} and {b} is populated"


def one_to_one(a: str, b: str, group: str | None = None) -> Check:
    """*a* and *b* are populated, but not one-to-one (within *group*)."""
    if group is None:
        unequal = _is(a, "is_not_unique_relationship", b)
    else:
        unequal = _any(
            _is(a, "is_inconsistent_across_dataset", [group, b]),
            _is(b, "is_inconsistent_across_dataset", [group, a]),
        )
    where = f" within {group}" if group else ""
    return _all(_is(a, "non_empty"), _is(b, "non_empty"), unequal), (
        f"{a} and {b} are not one-to-one{where}"
    )


def values(name: str, *allowed: str | int) -> Check:
    """*name* is populated with a value that is not in *allowed*."""
    return _all(_is(name, "non_empty"), _is(name, "is_not_contained_by", list(allowed))), (
        f"{name} is not {', '.join(map(str, allowed))} or null"
    )


def null(name: str) -> Check:
    """*name* is null."""
    return _all(_is(name, "empty")), f"{name} is null"


def zero(name: str) -> Check:
    """*name* is 0."""
    return _all(_is(name, "equal_to", 0)), f"{name} is 0"


def zero_divisor(ratio: str, divisor: str) -> Check:
    """*ratio* is populated, but its divisor is 0."""
    return _all(_is(divisor, "equal_to", 0), _is(ratio, "non_empty")), (
        f"{ratio} is populated, but {divisor} is 0"
    )


def after(start: str, end: str) -> Check:
    """*start* is later than *end*."""
    return _all(
        _is(start, "non_empty"), _is(end, "non_empty"), _is(start, "greater_than", end)
    ), f"{start} is after {end}"


def when(flag: str, value: str, name: str, operator: str, other: str, text: str) -> Check:
    """On records where *flag* is *value*, *name* fails *operator* against *other*."""
    return _all(_is(flag, "equal_to", value), _is(name, operator, other)), text


def flag_pair(flag: str, numeric: str, value: str, number: int) -> Check:
    """*flag* is *value*, but its numeric form is not *number*."""
    return _all(_is(flag, "equal_to", value), _is(numeric, "not_equal_to", number)), (
        f"{flag} is {value}, but {numeric} is not {number}"
    )


def baseline(base: str, analysis: str) -> Check:
    """On the baseline record, *base* differs from *analysis*. Both must be populated."""
    return _all(
        _is("ABLFL", "equal_to", "Y"),
        _is(base, "non_empty"),
        _is(analysis, "non_empty"),
        _is(base, "not_equal_to", analysis),
    ), f"ABLFL is Y, but {base} is not equal to {analysis}"


def paramcd() -> Check:
    """PARAMCD breaks the naming rule."""
    return _all(
        _is("PARAMCD", "non_empty"),
        _is("PARAMCD", "not_matches_regex", "^[A-Z][A-Z0-9_]{0,7}$"),
    ), "PARAMCD is not 1 to 8 letters, digits or underscores that start with a letter"


def duplicate(name: str, *keys: str) -> Check:
    """*name* occurs more than once within *keys*."""
    return _all(_is(name, "is_not_unique_set", list(keys))), f"{name} is not unique in the dataset"


def imputed(flag: str, part: str, datetime: str) -> list[Check]:
    """The imputation flag is populated, but neither *part* nor *datetime* is."""
    text = f"{flag} is populated, but {part} and {datetime} are not"
    return [
        (_all(_is(flag, "non_empty"), _is(part, "empty"), _is(datetime, "empty")), text),
        (_all(_is(flag, "non_empty"), _is(part, "empty"), _is(datetime, "not_exists")), text),
        (_all(_is(flag, "non_empty"), _is(part, "not_exists"), _is(datetime, "empty")), text),
    ]


FLAGS = ("FASFL", "SAFFL", "ITTFL", "PPROTFL", "COMPLFL", "RANDFL", "ENRLFL")

#: ADaMIG definitions whose requirement has no fixed phrase. The second item says
#: what the rule leaves out, when it checks a part only.
TEXT_CHECKS: dict[str, tuple[list[Check], str | None]] = {
    **{f"ADSL.{flag}.text": ([null(flag)], None) for flag in FLAGS},
    "BDS.APERIOD.text": (
        [filled("ASPER", "APERIOD")],
        "Not checked: APERIOD against the TRTxxP names of ADSL.",
    ),
    "BDS.AVISITN.text": ([filled("AVISITN", "AVISIT")], None),
    "BDS.PARAM.text": ([null("PARAM")], "Not checked: whether PARAM describes the parameter."),
    "BDS.PARAMCD.text": ([null("PARAMCD"), paramcd()], None),
    "BDS.AVAL.text": ([absent("AVAL", "AVALC")], None),
    "BDS.AVALC.text": ([absent("AVAL", "AVALC")], None),
    "BDS.R2AyLO.text": ([needs("R2AyLO", "AyLO")], None),
    "BDS.R2AyHI.text": ([needs("R2AyHI", "AyHI")], None),
    "BDS.AyLO.text": ([needs("R2AyLO", "AyLO")], None),
    "BDS.AyHI.text": ([needs("R2AyHI", "AyHI")], None),
    "BDS.ARELTM.text": (
        [needs("ARELTM", "ARELTMU")],
        "Not checked: the anchor time variable, which only the metadata names.",
    ),
}

PMDA_CHECKS: dict[str, Check | list[Check]] = {
    "AD0005": values("*FL", "Y", "N"),
    "AD0005B": values("*FL", "Y", "N"),
    "AD0006": values("*FN", 0, 1),
    "AD0006B": values("*FN", 0, 1),
    "AD0007": needs("*FN", "*FL"),
    "AD0010": flag_pair("*FL", "*FN", "Y", 1),
    "AD0011": flag_pair("*FL", "*FN", "N", 0),
    "AD0012": filled("*FN", "*FL"),
    "AD0019": [null(flag) for flag in FLAGS],
    "AD0026": [null(f"{flag[:-1]}N") for flag in FLAGS],
    "AD0033": values("*RFL", "Y"),
    "AD0034": values("*PFL", "Y"),
    "AD0035": values("*RFN", 1),
    "AD0036": values("*PFN", 1),
    "AD0046": zero("*DY"),
    "AD0054": duplicate("USUBJID", "STUDYID"),
    "AD0064": needs("TRTxxAN", "TRTxxA"),
    "AD0066": needs("TRxxPGyN", "TRxxPGy"),
    "AD0070": needs("TRxxAGyN", "TRxxAGy"),
    "AD0075": needs("TRTxxPN", "TRTxxP"),
    "AD0080": needs("TRTxxA", "TRTxxP"),
    "AD0097": needs("TRTPGyN", "TRTPGy"),
    "AD0098": after("*SDY", "*EDY"),
    "AD0099": after("*STDY", "*ENDY"),
    "AD0111": needs("ARELTM", "ARELTMU"),
    "AD0112": pair("ARELTM", "ARELTMU"),
    "AD0113": needs("ARELTMU", "ARELTM"),
    "AD0121": after("*SDT", "*EDT"),
    "AD0122": after("*SDTM", "*EDTM"),
    "AD0127A": [needs("BASE", "ABLFL"), needs("BASEC", "ABLFL")],
    "AD0132A": zero_divisor("R2BASE", "BASE"),
    "AD0133A": needs_each("R2AyLO", "AVAL", "AyLO"),
    "AD0133B": filled("R2AyLO", "AVAL", "AyLO"),
    "AD0133C": zero_divisor("R2AyLO", "AyLO"),
    "AD0134A": needs_each("R2AyHI", "AVAL", "AyHI"),
    "AD0134B": filled("R2AyHI", "AVAL", "AyHI"),
    "AD0134C": zero_divisor("R2AyHI", "AyHI"),
    "AD0137": filled("CRITyFL", "CRITy"),
    "AD0143": paramcd(),
    "AD0152": baseline("BASE", "AVAL"),
    "AD0156": needs("CRITyFL", "CRITy"),
    "AD0157": needs("CRITy", "CRITyFL"),
    "AD0160": needs("AWU", "AWLO", "AWHI"),
    "AD0163": needs("BTOXGR", "ATOXGR"),
    "AD0164": needs("BTOXGR", "ABLFL"),
    "AD0165": baseline("BTOXGR", "ATOXGR"),
    "AD0166": needs("BNRIND", "ANRIND"),
    "AD0167": needs("BNRIND", "ABLFL"),
    "AD0168": baseline("BNRIND", "ANRIND"),
    "AD0170": needs("STARTDT", "CNSR"),
    "AD0176": values("ABLFL", "Y"),
    "AD0178": values("ANLzzFL", "Y"),
    "AD0196": [null("PARAM"), null("PARAMCD")],
    "AD0198": absent("AVAL", "AVALC"),
    "AD0201": needs("TRTAGyN", "TRTAGy"),
    "AD0211": values("ABLFN", 1),
    "AD0212": values("ANLzzFN", 1),
    "AD0225A": zero_divisor("PCHG", "BASE"),
    "AD0239": both_need(["TRTPGy", "TRTA"], "TRTAGy"),
    "AD0239A": both_need(["TRxxPGy", "TRTxxA"], "TRxxAGy"),
    "AD0245": needs("CNSR", "STARTDT"),
    "AD0246": needs("CNSR", "ADT", "ADTM"),
    "AD0250": one_needs(["EVNTDESC", "CNSDTDSC"], "CNSR"),
    "AD0251": needs("CNSDTDSC", "CNSR"),
    "AD0263": filled("*DTF", "*DT"),
    "AD0264": filled("*TMF", "*TM"),
    "AD0267": pair("ADURU", "ADURN"),
    "AD0269": [values(f, "Y") for f in ("TRTEMFL", "PREFL", "ONTRTFL", "FUPFL", "LVOTFL")],
    "AD0272": values("AOCC*FL", "Y"),
    "AD0274": pair("DOSEAEON", "DOSAEONU"),
    "AD0275": pair("DOSECUMU", "DOSECUM"),
    "AD0279": [values("AESEVN", 1, 2, 3), values("ASEVN", 1, 2, 3), null("ASEVN")],
    "AD0312": values("SMQzzSC", "BROAD", "NARROW"),
    "AD0313": values("SMQzzSCN", 1, 2),
    "AD0337": needs("MCRITyML", "MCRITy"),
    "AD0338": needs("MCRITy", "MCRITyML"),
    "AD0339": filled("MCRITyML", "MCRITy"),
    "AD0346": needs("R2AyLO", "AyLO"),
    "AD0349": needs("R2AyHI", "AyHI"),
    "AD0352": needs("AyIND", "AyLO", "AyHI", "AyLOC", "AyHIC"),
    "AD0353": baseline("ByIND", "AyIND"),
    "AD0361": after("ASTDT", "AENDT"),
    "AD0362": after("ASTDTM", "AENDTM"),
    "AD0364": one_needs(["DOSEON", "DOSCUMA"], "DOSEU"),
    "AD0366": needs("RANDFL", "RANDDT"),
    "AD0366A": (
        _all(_is("RANDFL", "equal_to", "Y"), _is("RANDDT", "empty")),
        "RANDFL is Y, but RANDDT is null",
    ),
    "AD0366B": (
        _all(_is("RANDDT", "non_empty"), _is("RANDFL", "not_equal_to", "Y")),
        "RANDDT is populated, but RANDFL is not Y",
    ),
    "AD0369": imputed("*DTF", "*DT", "*DTM"),
    "AD0370": imputed("*TMF", "*TM", "*DTM"),
    "AD0401": filled("ATOXDSCL", "AVAL", "ATOXGRL"),
    "AD0402": filled("ATOXDSCH", "AVAL", "ATOXGRH"),
    "AD0450": filled("MCRITyML", "MCRITyMN"),
    "AD0451": filled("MCRITyMN", "MCRITyML"),
    "AD0482": filled("BCHGCATy", "BCHGCAyN"),
    "AD0483": filled("BCHGCAyN", "BCHGCATy"),
    "AD0484": filled("PBCHGCAy", "PBCHGCyN"),
    "AD0485": filled("PBCHGCyN", "PBCHGCAy"),
    "AD0499": needs("ASPER", "APERIOD"),
    "AD0501": filled("ASPER", "APERIOD"),
    "AD0543": needs("AVALCAyN", "AVALCATy"),
    "AD0544": needs("BASECAyN", "BASECATy"),
    "AD0545": needs("CHGCATyN", "CHGCATy"),
    "AD0546": needs("PCHGCAyN", "PCHGCATy"),
    "AD0552": needs("MCRITyMN", "MCRITyML"),
    "AD0565": needs("BCHGCAyN", "BCHGCATy"),
    "AD0566": needs("PBCHGCyN", "PBCHGCAy"),
    **{
        rule: when(part, "Y", total, "not_equal_to", "Y", f"{part} is Y, but {total} is not Y")
        for rule, part, total in (
            ("AD0647", "TREMxxFL", "TRTEMFL"),
            ("AD0648", "TRTEMwFL", "TRTEMFL"),
            ("AD0649", "ONTRxxFL", "ONTRTFL"),
            ("AD0650", "ONTRTwFL", "ONTRTFL"),
        )
    },
    "AD0651": needs("ONTRxxFL", "ONTRTFL"),
    "AD0652": needs("ONTRTwFL", "ONTRTFL"),
    "AD0658": values("NCAXFN", 1),
    "AD0659": values("PKSUMXFN", 1),
    "AD0660": values("METABFL", "Y"),
    "AD0661": needs("ADOSEDUR", "NDOSEDUR", "DOSEDURU"),
    "AD0662": filled("TMPCTDF", "ARRLT", "NRRLT"),
    "AD0666": filled("DOSPCTDF", "DOSEP", "DOSEA"),
    "AD0667": filled("DOSPCTDF", "TRTA"),
}

#: Why a PMDA rule has no Fleet rule yet, by the start of its ID or in full.
PMDA_REASONS = {
    **dict.fromkeys(("CT", "SD"), "Needs controlled terminology or the Define-XML."),
    **dict.fromkeys(
        ("AD0041", "AD0042", "AD0043"), "Needs the SAS format, which Fleet does not pass to CORE."
    ),
    **dict.fromkeys(
        ("AD0016", "AD0018", "AD0320"), "Needs the label, which Fleet does not pass to CORE."
    ),
    **dict.fromkeys(
        ("AD0001", "AD0053", "AD0061", "AD0102", "AD0103", "AD0104", "AD020", "AD0210", "AD0253")
        + ("AD0256", "AD0258", "AD0367", "AD0605", "AD0607", "AD0609", "AD0611", "AD0613")
        + ("AD0615", "AD1024", "AD1025", "AD1026"),
        "Needs a second dataset, for example ADSL or DM.",
    ),
    **dict.fromkeys(
        ("AD0132", "AD0133", "AD0134", "AD0223", "AD0225", "AD0582", "AD0586"),
        "Needs arithmetic with a rounding tolerance.",
    ),
}


class Rules:
    """The rule files of one run, with one file per different check."""

    def __init__(self) -> None:
        self.files: dict[str, dict] = {}
        self._known: dict[tuple[str, str, str], str] = {}

    def add(
        self, rule_id: str, check: Check, structures: list[str], versions: list[str], source: dict
    ) -> list[str]:
        """Add one check and return the IDs of the rules that cover it."""
        body, message = check
        key = json.dumps(body)
        covering, wanted = [], {(s, v) for s in structures for v in versions}
        for structure, version in sorted(wanted):
            found = self._known.get((key, structure, version))
            if found is not None:
                wanted.discard((structure, version))
                if found not in covering:
                    covering.append(found)
        if not wanted:
            return covering
        left_structures = [s for s in structures if any((s, v) in wanted for v in versions)]
        left_versions = [v for v in versions if any((s, v) in wanted for s in structures)]
        for structure in left_structures:
            for version in left_versions:
                self._known.setdefault((key, structure, version), rule_id)
        self.files[rule_id] = _rule(
            rule_id, body, message, left_structures, left_versions, **source
        )
        return [*covering, rule_id]


def _rule(
    rule_id: str,
    check: dict,
    message: str,
    structures: list[str],
    versions: list[str],
    *,
    organization: str,
    origin: str,
    origin_version: str | None,
    source_id: str,
    note: str = "",
) -> dict:
    """One rule in the CORE rule schema."""
    presence = "non_empty" not in json.dumps(check) and "_exists" in json.dumps(check)
    return {
        "Core": {"Id": rule_id, "Status": "Draft", "Version": "1"},
        "Description": f"Raise a finding when {message}.",
        "Rule Type": "Record Data",
        "Sensitivity": "Dataset" if presence else "Record",
        "Executability": "Fully Executable",
        "Authorities": [
            {
                "Organization": organization,
                "Standards": [
                    {
                        "Name": "ADaMIG",
                        "Version": version,
                        "References": [
                            {
                                "Origin": origin,
                                "Version": origin_version or version,
                                "Rule Identifier": {"Id": source_id, "Version": "1"},
                            }
                        ],
                    }
                    for version in versions
                ],
            }
        ],
        "Scope": {"Data Structures": {"Include": [STRUCTURES[s] for s in structures]}},
        "Check": check,
        "Outcome": {"Message": f"{message}{note}"},
    }


def _adamig_checks(row: dict, paired: dict[tuple[str, ...], list[str]]) -> tuple[list, list, str]:
    """The checks of one ADaMIG row, the versions they hold for, and what is left out."""
    names, versions = row["variables"], row["versions"]
    match row["kind"]:
        case "required":
            if names[0] in ("AVAL", "AVALC"):
                # ADaMIG 1.0 marks both, but a parameter needs only one (PMDA AD0198).
                return [absent("AVAL", "AVALC")], versions, ""
            # TRTxxP is required for the first period, so a check needs its real name.
            return [absent(names[0].replace("xx", "01"))], versions, ""
        case "needs" | "required_if_present":
            first, second = names if row["kind"] == "needs" else reversed(names)
            return [needs(first, second)], versions, ""
        case "both_or_none":
            return [pair(*names)], versions, ""
        case "one_to_one":
            safe = [v for v in versions if v in paired.get(tuple(names), [])]
            left = [v for v in versions if v not in safe]
            reason = f"Not checked for {', '.join(left)}: {NULL_COUNTS}" if left else ""
            return ([one_to_one(*names, row.get("group"))] if safe else []), safe, reason
        case "text":
            checks, reason = TEXT_CHECKS.get(row["id"], ([], "A person must read the definition."))
            return checks, versions, reason or ""
    return [], versions, row.get("reason", "")


def _pmda_reason(rule_id: str) -> str:
    for start in sorted(PMDA_REASONS, key=len, reverse=True):
        if rule_id.startswith(start):
            return PMDA_REASONS[start]
    return "No check written yet."


def build() -> tuple[dict[str, dict], dict[str, list[dict]]]:
    """The rule files, and the register with the status of each row."""
    register = yaml.safe_load((ROOT / "register.yaml").read_text(encoding="utf-8"))
    rules = Rules()
    # PARAM and PARAMCD may never be null, so a null there is a finding in any case.
    paired: dict[tuple[str, ...], list[str]] = {("PARAMCD", "PARAM"): ["1.0", "1.1", "1.2", "1.3"]}
    paired |= {
        tuple(row["variables"]): row["versions"]
        for row in register["adamig"]
        if row["kind"] == "both_or_none"
    }

    def settle(row: dict, covering: list[str], reason: str) -> None:
        if row["status"] == "not_checkable":
            return
        row.pop("rule", None)
        row.pop("reason", None)
        row["status"] = "implemented" if covering else "not_implemented"
        if covering:
            row["rule"] = covering
        if reason:
            row["reason"] = reason

    for row in register["adamig"]:
        checks, versions, reason = _adamig_checks(row, paired)
        structure = row["id"].split(".")[0]
        stem = "ADAMIG-" + row["id"].replace(".", "-").replace("*", "x").upper()
        covering: list[str] = []
        for number, check in enumerate(checks, start=1):
            rule_id = stem if len(checks) == 1 else f"{stem}-{number}"
            source = {
                "organization": "CDISC",
                "origin": "ADaMIG variable definition",
                "origin_version": None,
                "source_id": row["id"],
            }
            covering += rules.add(rule_id, check, [structure], versions, source)
        settle(row, list(dict.fromkeys(covering)), reason)

    for row in register["pmda_adam_6_0"]:
        found = PMDA_CHECKS.get(row["id"], [])
        checks = found if isinstance(found, list) else [found]
        structures = list(
            dict.fromkeys(PMDA_DATASETS[d] for d in row["datasets"] if d in PMDA_DATASETS)
        )
        covering = []
        for number, check in enumerate(checks, start=1):
            rule_id = f"PMDA-{row['id']}" if len(checks) == 1 else f"PMDA-{row['id']}-{number}"
            source = {
                "organization": "PMDA",
                "origin": "PMDA Validation Rules",
                "origin_version": "6.0",
                "source_id": row["id"],
                "note": f" (PMDA {row['id']}, {row['severity']})",
            }
            covering += rules.add(rule_id, check, structures, row["versions"], source)
        reason = "" if checks else _pmda_reason(row["id"])
        settle(row, list(dict.fromkeys(covering)), reason)
    return rules.files, register


def render() -> dict[Path, str]:
    """Every generated file with its text."""
    from gen_rule_register import dump

    files, register = build()
    out = {ROOT / "register.yaml": dump(register)}
    for rule_id, rule in files.items():
        folder = "pmda" if rule_id.startswith("PMDA-") else "adamig"
        out[ROOT / folder / f"{rule_id}.yaml"] = yaml.safe_dump(rule, sort_keys=False, width=100)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail when a file is stale")
    args = parser.parse_args()
    files = render()
    present = {*ROOT.glob("adamig/*.yaml"), *ROOT.glob("pmda/*.yaml")}
    if args.check:
        stale = [p for p, t in files.items() if not p.exists() or p.read_text("utf-8") != t]
        stale += present - files.keys()
        if stale:
            sys.exit(f"{len(stale)} stale rule file(s): run scripts/gen_validation_rules.py")
        return
    for path in present - files.keys():
        path.unlink()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"{len(files) - 1} rules written")


if __name__ == "__main__":
    main()
