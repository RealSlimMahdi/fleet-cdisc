"""Write Fleet's validation rules from the register, and mark each row the rules cover.

Reads ``src/fleet/validation/rules/register.yaml`` (see
``scripts/gen_rule_register.py``) and writes one CORE rule file per check to
``rules/adamig``, ``rules/occds``, ``rules/pmda`` and ``rules/fda``. Two rows that state the same check share
one rule, so one problem gives one finding.

Usage::

    uv run python scripts/gen_validation_rules.py          # write
    uv run python scripts/gen_validation_rules.py --check  # fail when stale (CI)
"""

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

from fleet.sdtm.tdd_audit import TS_REQUIRED

ROOT = Path(__file__).parents[1] / "src/fleet/validation/rules"
STRUCTURES = {
    "ADSL": "SUBJECT LEVEL ANALYSIS DATASET",
    "BDS": "BASIC DATA STRUCTURE",
    "OCCDS": "OCCURRENCE DATA STRUCTURE",
    "OTHER": "ADAM OTHER",
    "ADAE": "OCCURRENCE DATA STRUCTURE",  # with the subclass ADVERSE EVENT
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
    keys = [group] if group else []
    where = f" within {group}" if group else ""
    return _all(
        _is(a, "non_empty"),
        _is(b, "non_empty"),
        _any(
            _is(a, "is_inconsistent_across_dataset", [*keys, b]),
            _is(b, "is_inconsistent_across_dataset", [*keys, a]),
        ),
    ), f"{a} and {b} are not one-to-one{where}"


def consistent(name: str, by: str, group: str | None = None) -> Check:
    """*name* has more than one value for one value of *by* (within *group*)."""
    keys = [group] if group else []
    where = f" within {group}" if group else ""
    return _all(
        _is(name, "non_empty"),
        _is(by, "non_empty"),
        _is(name, "is_inconsistent_across_dataset", [*keys, by]),
    ), f"{name} has more than one value for one {by}{where}"


def is_text(name: str) -> Check:
    """*name* is a character variable."""
    return _all(
        _is("variable_name", "equal_to", name), _is("variable_data_type", "equal_to", "Char")
    ), f"{name} is not a numeric variable"


def no_period_date(part: str) -> Check:
    """There are several periods, but one has no start or end date."""
    return _all(
        _is("TRT02P", "exists"),
        _is("TRTxxP", "exists"),
        _is(f"TRxx{part}DT", "not_exists"),
        _is(f"TRxx{part}DTM", "not_exists"),
    ), f"TRTxxP is present with several periods, but TRxx{part}DT and TRxx{part}DTM are not"


def no_baseline(name: str) -> Check:
    """*name* is populated, but the subject has no baseline record (``$baseline``)."""
    return _all(_is(name, "non_empty"), _is("$baseline", "equal_to", 0)), (
        f"{name} is populated, but no record of the subject and PARAMCD has ABLFL = Y"
    )


def two_baselines(basetype: str) -> Check:
    """A subject has more than one baseline record. *basetype* is an operator on BASETYPE."""
    return _all(
        _is("ABLFL", "equal_to", "Y"),
        _is("BASETYPE", basetype),
        _is("$baseline", "greater_than", 1),
    ), "The subject has more than one record with ABLFL = Y for one PARAMCD"


def partly_filled(*names: str) -> Check:
    """Some of *names* are populated, and some are not."""
    return _all(
        _any(*(_is(n, "non_empty") for n in names)), _any(*(_is(n, "empty") for n in names))
    ), f"Only some of {_names([*names], 'and')} are populated"


def not_in(name: str, dataset: str) -> Check:
    """*name* has a value that *dataset* does not have (``$known``)."""
    return _all(_is(name, "non_empty"), _is(name, "is_not_contained_by", "$known")), (
        f"{name} is not in {dataset}"
    )


def values(name: str, *allowed: str | int) -> Check:
    """*name* is populated with a value that is not in *allowed*."""
    return _all(_is(name, "non_empty"), _is(name, "is_not_contained_by", list(allowed))), (
        f"{name} is not {', '.join(map(str, allowed))} or null"
    )


def listed(name: str, allowed: list[str | int]) -> Check:
    """*name* has a value outside the list of the guide. A flag may also be N (or 0).

    The guides list Y only for many flags, and add that "a codelist of Y, N,
    null may be used". So N is no finding here; PMDA reports it (AD0269).
    """
    flag = {"Y": ["Y", "N"], 1: [1, 0]}.get(allowed[0]) if len(allowed) == 1 else None
    return values(name, *(flag or allowed))


def codelist(name: str, terms: list[str]) -> Check:
    """*name* has a value outside its CDISC codelist. All *DTF and *TMF flags share a rule."""
    flag = next((f"*{end}" for end in ("DTF", "TMF") if name.endswith(end)), name)
    return values(flag, *terms)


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


def after(start: str, end: str, operator: str = "greater_than") -> Check:
    """*start* is later than *end*."""
    return _all(
        _is(start, "non_empty"), _is(end, "non_empty"), _is(start, operator, end)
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


def not_in_adsl(name: str, *sources: str) -> Check:
    """No variable of ADSL in *sources* has the value of *name*."""
    return _all(_is(name, "non_empty"), _is(name, "is_not_contained_by", "$known")), (
        f"{name} is not a value of {_names([*sources], 'or')} in ADSL"
    )


def partly_typed(name: str) -> Check:
    """BASETYPE is null on a record with *name*, but another record of the PARAMCD has it."""
    return _all(
        _is("BASETYPE", "empty"), _is(name, "non_empty"), _is("$blank", "not_equal_to", "$records")
    ), f"BASETYPE is used for the PARAMCD, but it is null on a record with {name}"


def partly_numbered() -> Check:
    """PARAMN is null, but another record of the PARAM has it."""
    return _all(_is("PARAMN", "empty"), _is("$number", "non_empty")), (
        "PARAMN is populated on some records of the PARAM only"
    )


def _baselines(*group: str) -> list[dict]:
    """The CORE operation that counts the baseline records of a group."""
    where = {"ABLFL": "Y"}
    return [{"id": "$baseline", "operator": "record_count", "group": [*group], "filter": where}]


def _known(name: str, dataset: str) -> list[dict]:
    """The CORE operation that reads the values of *name* in another dataset."""
    return [{"id": "$known", "operator": "distinct", "name": name, "domain": dataset}]


def _operations(check: Check) -> list[dict]:
    """The CORE operations an ADaM check needs, from the results it names."""
    text = json.dumps(check[0])
    if "$known" in text:
        name = check[0]["all"][0]["name"]
        return [_known(n, "ADSL")[0] for n in ADSL_SOURCES.get(name, [name])]
    if "$number" in text:
        return [{"id": "$number", "operator": "max", "name": "PARAMN", "group": ["PARAM"]}]
    if "$blank" in text:
        count = {"operator": "record_count", "group": ["PARAMCD"]}
        return [{"id": "$records"} | count, {"id": "$blank"} | count | {"filter": {"BASETYPE": ""}}]
    if "$baseline" in text:
        by_type = '"BASETYPE", "operator": "non_empty"' in text
        return _baselines("USUBJID", "PARAMCD", *(["BASETYPE"] if by_type else []))
    return []


#: The ADSL variables that hold the possible values of a BDS variable.
ADSL_SOURCES = {
    "TRTP": ["TRTxxP", "TRTSEQP", "TRxxPGy", "TSEQPGy"],
    "TRTA": ["TRTxxA", "TRTSEQA", "TRxxAGy", "TSEQAGy"],
    "APHASE": ["APHASEw"],
    "ASPERC": ["PxxSw"],
}
SECOND_STANDARD = (
    "CORE runs one standard at a time, so it does not see SDTM and ADaM together (ADR 0088)."
)
VALUE_NOT_NAME = "CORE cannot compare a value with a variable name."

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
    "BDS.BASE.text": ([no_baseline("BASE")], None),
    "BDS.ABLFL.text": ([no_baseline("BASE")], "Not checked: DTYPE of a derived baseline."),
    **{f"ADSL.TRxxS{part}.text": ([no_period_date("S")], None) for part in ("DT", "DTM")},
    **{f"ADSL.TRxxE{part}.text": ([no_period_date("E")], None) for part in ("DT", "DTM")},
    "BDS.R2AyLO.text": ([needs("R2AyLO", "AyLO")], None),
    "BDS.R2AyHI.text": ([needs("R2AyHI", "AyHI")], None),
    "BDS.AyLO.text": ([needs("R2AyLO", "AyLO")], None),
    "BDS.AyHI.text": ([needs("R2AyHI", "AyHI")], None),
    "BDS.ARELTM.text": (
        [needs("ARELTM", "ARELTMU")],
        "Not checked: the anchor time variable, which only the metadata names.",
    ),
    **{
        f"BDS.{name}.text": (
            [not_in_adsl(name, *sources)],
            "Checked against the values of all subjects, not of the subject alone.",
        )
        for name, sources in ADSL_SOURCES.items()
    },
    "BDS.BASETYPE.text": ([partly_typed("BASE"), partly_typed("BASEC")], None),
    "BDS.PARAMN.text": ([partly_numbered()], None),
    **{f"ADSL.{name}.text": ([], SECOND_STANDARD) for name in "AGE AGEU SEX RACE AAGE".split()},
    **{f"BDS.{name}.text": ([], VALUE_NOT_NAME) for name in ("APHASEN", "ASPER")},
}
#: ADaMIG 1.0 has another text for TRTA, about the analysis.
TEXT_SINCE = {"BDS.TRTA.text": "1.1"}

_ANALYSIS = "It depends on the analysis, which the data does not show."
_METADATA = "The variable metadata must say it, and a person must read that."
_TIMING = "The guide does not list the variables that meet it."
#: ADaMIG and OCCDS definitions with a requirement that the data cannot show.
NOT_CHECKABLE = {
    **{
        f"ADSL.{name}.text": "The data does not show that the study has an investigational product."
        for name in ("TRTSDT", "TRTSDTM", "TRTEDT", "TRTEDTM")
    },
    **dict.fromkeys(
        ("ADSL.TRTSEQA.text", "BDS.AVISIT.text", "BDS.ATPT.text", "OCCDS.TREMxxFL.text"), _ANALYSIS
    ),
    **dict.fromkeys(("BDS.ANLzzFL.text", "BDS.DTYPE.text"), _METADATA),
    **dict.fromkeys(("BDS.ADY.text", "BDS.ASTDY.text", "BDS.AENDY.text"), _TIMING),
    "BDS.BASEC.text": "One flag, ABLFL, marks the baseline of BASE and BASEC.",
}
IMPUTED = "An ADaM dataset does not show that a date or a time was imputed."


def _not_checkable(row: dict) -> str | None:
    """Why the data cannot show the requirement of a definition, or ``None``."""
    if row["kind"] == "text" and row["variables"][0].endswith(("DTF", "TMF")):
        return IMPUTED
    return NOT_CHECKABLE.get(row["id"])


#: PMDA rules "Inconsistent value for": the rule IDs, then the variable, the variable it
#: must follow, and the group.
CONSISTENT = """
AD0037 AD0037B | *GRyN *GRy
AD0038 AD0038B | *GRy *GRyN
AD0076 AD0076B | TRTxxPN TRTxxP
AD0077 AD0077B | TRTxxP TRTxxPN
AD0092 AD0092B | TRTPN TRTP
AD0093 AD0093B | TRTP TRTPN
AD0095 AD0095B | TRTAN TRTA
AD0096 AD0096B | TRTA TRTAN
AD0105 AD0105B | APERIODC APERIOD
AD0106 AD0106B | APERIOD APERIODC
AD0109 AD0109B | AVISITN AVISIT PARAMCD
AD0110 AD0110B | AVISIT AVISITN PARAMCD
AD0117 AD0117B | ATPT ATPTN PARAMCD
AD0118 AD0118B | ATPTN ATPT PARAMCD
AD0123 | PARAMTYP PARAMCD
AD0124 | PARCATy PARAMCD
AD0125 AD0125B | PARCATy PARCATyN
AD0126 AD0126B | PARCATyN PARCATy
AD0129 | BASE BASEC PARAMCD
AD0130 | BASEC BASE PARAMCD
AD0135 AD0135B | SHIFTy SHIFTyN PARAMCD
AD0136 AD0136B | SHIFTyN SHIFTy PARAMCD
AD0141 | PARAM PARAMCD
AD0142 | PARAMCD PARAM
AD0146 AD0146B | PARAM PARAMN
AD0147 AD0147B | PARAMN PARAM
AD0149 AD0149B | AVALC AVAL PARAMCD
AD0150 | AVAL AVALC PARAMCD
AD0151 | CRITy PARAMCD
AD0227 AD0227B | TRTSEQP TRTSEQPN
AD0228 AD0228B | TRTSEQPN TRTSEQP
AD0229 AD0229B | TRTSEQA TRTSEQAN
AD0230 AD0230B | TRTSEQAN TRTSEQA
AD0231 | TRxxPGy TRTxxP
AD0232 AD0232B | TRxxPGy TRxxPGyN
AD0233 | TRxxPGyN TRxxPGy
AD0234 | TRxxAGy TRTxxA
AD0235 AD0235B | TRxxAGy TRxxAGyN
AD0236 AD0236B | TRxxAGyN TRxxAGy
AD0237 AD0237B | TRTPGy TRTPGyN
AD0238 AD0238B | TRTPGyN TRTPGy
AD0240 AD0240B | TRTAGy TRTAGyN
AD0241 AD0241B | TRTAGyN TRTAGy
AD0242 AD0242B | TRTxxAN TRTxxA
AD0243 AD0243B | TRTxxA TRTxxAN
AD0280 AD0280B | AESEV AESEVN
AD0281 AD0281B | AESEVN AESEV
AD0283 AD0283B | ASEV ASEVN
AD0284 AD0284B | ASEVN ASEV
AD0287 AD0287B | AEREL AERELN
AD0288 AD0288B | AERELN AEREL
AD0289 AD0289B | AREL ARELN
AD0290 AD0290B | ARELN AREL
AD0293 AD0293B | AETOXGR AETOXGRN
AD0294 AD0294B | AETOXGRN AETOXGR
AD0295 AD0295B | ATOXGR ATOXGRN
AD0296 AD0296B | ATOXGRN ATOXGR
AD0310 AD0310B | SMQzzSC SMQzzSCN
AD0311 AD0311B | SMQzzSCN SMQzzSC
AD0322 | TRTPGy TRTP
AD0323 | APHASEN APHASE
AD0324 | APHASE APHASEN
AD0325 | ASPER ASPERC APERIOD
AD0326 | ASPERC ASPER APERIOD
AD0327 | AVALCATy AVALCAyN PARAMCD
AD0328 | AVALCAyN AVALCATy PARAMCD
AD0329 | BASECATy BASECAyN PARAMCD
AD0330 | BASECAyN BASECATy PARAMCD
AD0331 | CHGCATy CHGCATyN PARAMCD
AD0332 | CHGCATyN CHGCATy PARAMCD
AD0333 | PCHGCATy PCHGCAyN PARAMCD
AD0334 | PCHGCAyN PCHGCATy PARAMCD
AD0340 | MCRITyML MCRITyMN PARAMCD
AD0341 | MCRITyMN MCRITyML PARAMCD
AD0342 | ANRLO ANRLOC PARAMCD
AD0343 | ANRLOC ANRLO PARAMCD
AD0344 | ANRHI ANRHIC PARAMCD
AD0345 | ANRHIC ANRHI PARAMCD
AD0347 | AyLO AyLOC PARAMCD
AD0348 | AyLOC AyLO PARAMCD
AD0350 | AyHI AyHIC PARAMCD
AD0351 | AyHIC AyHI PARAMCD
AD0355 | REGIONy REGIONyN
AD0356 | REGIONyN REGIONy
AD0359 | DTHCAUS DTHCAUSN
AD0360 | DTHCAUSN DTHCAUS
AD0382 | BTOXGRN BTOXGR PARAMCD
AD0384 | BTOXGRLN BTOXGRL PARAMCD
AD0388 | BTOXGRHN BTOXGRH PARAMCD
AD0396 | ATOXGRLN ATOXGRL PARAMCD
AD0400 | ATOXGRHN ATOXGRH PARAMCD
AD0403 | ATOXDSCL PARAMCD USUBJID
AD0405 | ATOXDSCH PARAMCD USUBJID
AD0468 | STRATAR STRATARN
AD0469 | STRATARN STRATAR
AD0472 | STRATwR STRATwRN
AD0473 | STRATwRN STRATwR
AD0476 | STRATAV STRATAVN
AD0477 | STRATAVN STRATAV
AD0480 | STRATwV STRATwVN
AD0481 | STRATwVN STRATwV
AD0584 | BCHGCATy BCHGCAyN PARAMCD
AD0585 | BCHGCAyN BCHGCATy PARAMCD
AD0588 | PBCHGCAy PBCHGCyN PARAMCD
AD0589 | PBCHGCyN PBCHGCAy PARAMCD
AD0616 | TRCMPGy TRCMPGyN
AD0617 | TRCMPGyN TRCMPGy
"""

PERIOD_VARIABLES = [f"PxxSw{part}" for part in ("SDT", "STM", "SDM", "SDF", "STF")]
PERIOD_VARIABLES += [f"PxxSw{part}" for part in ("EDT", "ETM", "EDM", "EDF", "ETF")]

#: PMDA rules that Fleet rules of another source cover, by the end of the rule ID.
PMDA_COVERED_BY = {"AD0047": "-REQUIRED", "CT2001": "-CODELIST"}

PMDA_CHECKS: dict[str, Check | list[Check]] = {
    "AD0058": is_text("*DT"),
    "AD0059": is_text("*TM"),
    "AD0060": is_text("*DTM"),
    "AD0078": no_period_date("S"),
    "AD0079": no_period_date("E"),
    "AD0083": (
        _all(
            _is("TRTSDT", "non_empty"),
            _is("TR01SDT", "non_empty"),
            _is("TRTSDT", "not_equal_to", "TR01SDT"),
        ),
        "TRTSDT is not equal to TR01SDT",
    ),
    "AD0090": absent(
        *("TRTP", "TRTA", "TRTPG1", "TRTAG1", "TRT01P", "TRT01A", "TR01PG1", "TR01AG1"),
        *("TRTSEQP", "TRTSEQA"),
    ),
    "AD0127": [no_baseline("BASE"), no_baseline("BASEC")],
    "AD0148": (
        _all(_is("PARAMN", "non_empty"), _is("PARAMN", "not_matches_regex", r"^-?[0-9]+(\.0+)?$")),
        "PARAMN is not an integer",
    ),
    "AD0154": [two_baselines("not_exists"), two_baselines("non_empty")],
    "AD0159": filled("AWTDIFF", "AWTARGET"),
    "AD0169": (
        _all(_is("CNSR", "non_empty"), _is("CNSR", "not_matches_regex", r"^[0-9]+(\.0+)?$")),
        "CNSR is not an integer of 0 or more",
    ),
    "AD0247": [filled("CNSR", "AVAL", "STARTDT"), *imputed("CNSR", "ADT", "ADTM")],
    "AD0256": not_in("USUBJID", "ADSL"),
    "AD0282A": [null("ASEV"), null("ASEVN")],
    "AD0304": partly_filled("SMQzzNAM", "SMQzzCD", "SMQzzSC"),
    "AD0570": [needs(name, "TRTxxP") for name in PERIOD_VARIABLES],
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

NO_ARITHMETIC = "CORE cannot calculate (ADR 0088). When it is written, compare at the decimals of the stored value."
NO_NAME = "The finding would not name the variable."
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
        ("AD0053", "AD0061", "AD0204", "AD0205", "AD0206", "AD0207", "AD0208", "AD0209")
        + ("AD0210", "AD0253", "AD0258", "AD0367", "AD1024", "AD1025", "AD1026"),
        SECOND_STANDARD,
    ),
    "AD0001": "A single dataset cannot show that the study lacks another one.",
    **dict.fromkeys(("AD0102", "AD0103", "AD0104"), VALUE_NOT_NAME),
    **dict.fromkeys(
        ("AD0605", "AD0607", "AD0609", "AD0611", "AD0613", "AD0615"),
        "Needs a join with ADSL on the number of the phase.",
    ),
    **dict.fromkeys(
        ("AD0132", "AD0133", "AD0134", "AD0223", "AD0225", "AD0582", "AD0586", "AD0084"),
        NO_ARITHMETIC,
    ),
    **dict.fromkeys(
        ("AD0013", "AD0215", "AD0273", "AD0299", "AD0303", "AD0314", "AD1018", "AD1019"), NO_NAME
    ),
    **dict.fromkeys(
        ("AD0044", "AD0045"), "CORE cannot take the date or the time out of a datetime."
    ),
    "AD0048": "CORE cannot check that no variable name ends in FL.",
    **dict.fromkeys(
        ("AD0376", "AD1011", "AD1012A"),
        "Any two names can look like a pair. The ADaMIG rules check the pairs the guide names.",
    ),
    "AD0221": "The sheet names a pattern, not the variable that decides the category.",
    "AD0252": "The sheet does not list the prohibited variables.",
    "AD0381": "The sheet does not name the variables.",
    "AD0492": "SHIFTy does not say which pair of variables it describes.",
    "AD9999": "Not a check of the data.",
}
DEVICE = "Belongs to the guide for medical devices (ADaMIG-MD)."
#: Rules that DatasetChecker.check() covers when the study has a define.yaml.
IN_FLEET = frozenset("SD0037 SD0054 SD0059 SD0060".split())


# ── PMDA and FDA rules for SDTM ─────────────────────────────────────────────────── #

EVENTS = ["INTERVENTIONS", "EVENTS"]
FINDINGS = ["FINDINGS", "FINDINGS ABOUT"]
REFERENCE_DATES = "RFSTDTC RFENDTC RFXSTDTC RFXENDTC RFICDTC RFPENDTC DTHDTC BRTHDTC".split()
#: Trial Summary parameters FDA asks for in every study, with their FDA rule.
#: The list is the one `fleet tdd audit` uses.
TS_SINGLE = {
    "SD1214": "ADDON",
    "SD1216": "AGEMAX",
    "SD1218": "AGEMIN",
    "SD1220": "LENGTH",
    "SD1222": "PLANSUB",
    "SD1224": "RANDOM",
    "SD1225": "SEXPOP",
    "SD1227": "NARMS",
}
#: CORE-000024 reports a missing --BDSYCD already.
MEDDRA = "LLT LLTCD PTCD HLT HLTCD HLGT HLGTCD BODSYS SOC SOCCD".split()
#: The CDISC pilot writes "Scrnfail": a check on upper case calls it a treated subject.
TREATED = _all(
    _is("ACTARMCD", "non_empty"),
    _is("ACTARMCD", "is_not_contained_by_case_insensitive", ["SCRNFAIL", "NOTASSGN", "NOTTRT"]),
)["all"]


def invalid(name: str, operator: str, what: str) -> Check:
    """*name* is not ISO 8601. An interval (start/end) is accepted as a duration."""
    interval = [_is(name, "does_not_contain", "/")] if what == "duration" else []
    return _all(_is(name, "non_empty"), *interval, _is(name, operator)), (
        f"{name} is not an ISO 8601 {what}"
    )


def ts_value(parameter: str, operator: str, value: object, text: str) -> Check:
    """TSVAL of one Trial Summary parameter is populated with a wrong value."""
    return _all(
        _is("TSPARMCD", "equal_to", parameter),
        _is("TSVAL", "non_empty"),
        _is("TSVAL", operator, value),
    ), f"TSVAL of {parameter} is not {text}"


def ts_missing(parameter: str) -> Check:
    """TS has no record for one parameter. ``$records`` counts them."""
    return _all(_is("$records", "equal_to", 0)), f"TS has no {parameter} record"


def ts_missing_when(parameter: str, trigger: str, value: str) -> Check:
    """TS has no record for *parameter*, but *trigger* is *value* (``$trigger`` counts it)."""
    return _all(_is("$trigger", "greater_than", 0), _is("$records", "equal_to", 0)), (
        f"{trigger} is {value}, but TS has no {parameter} record"
    )


def ts_null_when(parameter: str, trigger: str, value: str) -> Check:
    """TSVAL of *parameter* is null, but *trigger* is *value*."""
    return _all(
        _is("$trigger", "greater_than", 0),
        _is("TSPARMCD", "equal_to", parameter),
        _is("TSVAL", "empty"),
    ), f"{trigger} is {value}, but TSVAL of {parameter} is null"


def _count(name: str, parameter: str, value: str | None = None) -> dict:
    """The CORE operation that counts the TS records of one parameter."""
    where = {"TSPARMCD": parameter} | ({} if value is None else {"TSVAL": value})
    return {"id": name, "operator": "record_count", "filter": where}


def _no_disposition_date() -> list[Check]:
    """A DS record has no date and no study day; DSDTC and DSSTDY may be absent."""
    text = "DSSTDTC, DSDTC and DSSTDY are all missing"
    return [
        (_all(_is("DSSTDTC", "empty"), _is("DSDTC", dtc), _is("DSSTDY", day)), text)
        for dtc in ("empty", "not_exists")
        for day in ("empty", "not_exists")
    ]


#: Agency rules CORE does not check, that fit SDTMIG 3.4: classes, domains, checks.
#: PMDA and FDA share most rule IDs, so one check serves both.
#: TS parameters the agencies ask for in every study, besides those of `fleet tdd audit`.
TS_ALWAYS = {
    "SD2201": "ADDON",
    "SD2204": "LENGTH",
    "SD2206": "RANDOM",
    "SD2208": "STOPRULE",
    "SD2226": "DCUTDTC",
    "SD2227": "DCUTDESC",
    "SD2233": "SENDTC",
    "SD2234": "ACTSUB",
    "SD2235": "HLTSUBJI",
}
#: TS parameters that depend on another: the parameter, its trigger and the value of it.
TS_MISSING_WHEN = {
    "SD2211": ("TDIGRP", "HLTSUBJI", "N"),
    "SD2212": ("TINDTP", "STYPE", "INTERVENTIONAL"),
    "SD2216": ("CURTRT", "ADDON", "Y"),
    "SD2219": ("TRT", "STYPE", "INTERVENTIONAL"),
}
TS_NULL_WHEN = {
    "SD1307": ("TDIGRP", "HLTSUBJI", "N"),
    "SD1308": ("CURTRT", "ADDON", "Y"),
    "SD1309": ("TRT", "STYPE", "INTERVENTIONAL"),
}
#: The CORE operations a rule needs before its check, by rule ID.
OPERATIONS: dict[str, list[dict]] = {
    **{rule: [_count("$records", parameter)] for parameter, rule in TS_REQUIRED.items()},
    **{rule: [_count("$records", parameter)] for rule, parameter in TS_ALWAYS.items()},
    **{
        rule: [_count("$trigger", trigger, value), _count("$records", parameter)]
        for rule, (parameter, trigger, value) in TS_MISSING_WHEN.items()
    },
    **{
        rule: [_count("$trigger", trigger, value)]
        for rule, (_, trigger, value) in TS_NULL_WHEN.items()
    },
    "SD1306": [_count("$trigger", "HLTSUBJI", "Y")],
    "SD0066": _known("ARMCD", "TA"),
    "SD1014": _known("TAETORD", "TA"),
    "SD1017": _known("VISITNUM", "TV"),
    "SD1097": [{"id": "$records", "operator": "record_count", "filter": {"QNAM": "AETRTEM"}}],
}

SDTM_CHECKS: dict[str, tuple[list[str], list[str], list[Check]]] = {
    "SD0003": (
        [],
        [],
        [
            *(invalid(name, "invalid_date", "date") for name in ("--DTC", "--STDTC", "--ENDTC")),
            *(invalid(name, "invalid_date", "date") for name in REFERENCE_DATES),
            invalid("--DUR", "invalid_duration", "duration"),
        ],
    ),
    "SD0012": (EVENTS, [], [after("--STDY", "--ENDY")]),
    "SD0024": (FINDINGS, [], [filled("--ENDTC", "--DTC")]),
    "SD0049": ([*EVENTS, *FINDINGS], [], [filled("--STRTPT", "--STTPT")]),
    "SD0050": ([*EVENTS, *FINDINGS], [], [filled("--ENRTPT", "--ENTPT")]),
    "SD1118": ([], ["DS"], _no_disposition_date()),
    "SD1128": ([], ["RELREC"], [values("RELTYPE", "ONE", "MANY")]),
    "SD1213": (
        [],
        ["DM"],
        [(_all(*TREATED, _is("RFSTDTC", "empty")), "Subject is treated, but RFSTDTC is null")],
    ),
    "SD1331": (EVENTS, [], [after("--STDTC", "--DTC", "date_greater_than")]),
    **{
        rule: ([], ["TE"], [duplicate(name, "STUDYID")])
        for rule, name in (("SD1064", "ETCD"), ("SD1068", "ELEMENT"))
    },
    "SD1342": ([], ["DM"], [filled("RFXENDTC", "RFXSTDTC")]),
    "SD1343": (
        [],
        ["DM"],
        [(_all(*TREATED, _is("RFXSTDTC", "empty")), "Subject is treated, but RFXSTDTC is null")],
    ),
    "SD1350": ([], ["PP"], [filled("PPSTINT", "PPENINT")]),
    "SD1351": ([], ["PP"], [filled("PPENINT", "PPSTINT")]),
    "SD1449": ([], ["AE"], [filled("AETERM", f"AE{part}") for part in MEDDRA]),
    "SD1450": ([], ["CV", "EG", "PP", "RE"], [needs("--STINT", "--ENINT")]),
    "SD1451": ([], ["CV", "EG", "PP", "RE"], [needs("--ENINT", "--STINT")]),
    **{
        rule: (
            [],
            ["TS"],
            [
                (
                    _all(
                        _is("TSPARMCD", "equal_to", parameter),
                        _is("TSPARMCD", "is_not_unique_set", ["STUDYID"]),
                    ),
                    f"TS has more than one {parameter} record",
                )
            ],
        )
        for rule, parameter in TS_SINGLE.items()
    },
    "SD0066": (
        [],
        ["DM"],
        [
            (
                _all(
                    _is("ARMCD", "non_empty"),
                    _is("ARMCD", "is_not_contained_by_case_insensitive", ["SCRNFAIL", "NOTASSGN"]),
                    _is("ARMCD", "is_not_contained_by", "$known"),
                ),
                "ARMCD is not in TA",
            )
        ],
    ),
    "SD1014": ([*EVENTS, *FINDINGS, "SPECIAL PURPOSE"], [], [not_in("TAETORD", "TA")]),
    "SD1017": (
        [],
        ["SV"],
        [
            (
                _all(
                    _is("VISITNUM", "non_empty"),
                    _is("SVUPDES", "empty"),
                    _is("VISITNUM", "is_not_contained_by", "$known"),
                ),
                "The visit is planned (no SVUPDES), but VISITNUM is not in TV",
            )
        ],
    ),
    "SD1097": (
        [],
        ["SUPPAE"],
        [(_all(_is("$records", "equal_to", 0)), "SUPPAE has no AETRTEM record")],
    ),
    "SD1019": (
        [],
        ["SV"],
        [
            (
                _all(_is("SVUPDES", "non_empty"), _is("VISITDY", "non_empty")),
                "The visit is unplanned (SVUPDES), but VISITDY is populated",
            )
        ],
    ),
    "SD1053": (
        [],
        ["TA", "TV"],
        [
            (
                _all(_is("ARMCD", "is_contained_by_case_insensitive", ["SCRNFAIL", "NOTASSGN"])),
                "ARMCD is SCRNFAIL or NOTASSGN, which is not an arm of the trial",
            )
        ],
    ),
    "SD1306": (
        [],
        ["TS"],
        [
            (
                _all(
                    _is("$trigger", "greater_than", 0),
                    _is("TSPARMCD", "equal_to", "TDIGRP"),
                    _is("TSVAL", "non_empty"),
                ),
                "HLTSUBJI is Y, but TSVAL of TDIGRP is populated",
            )
        ],
    ),
    "SD2247A": (
        [],
        ["TS"],
        [ts_value("SSTDTC", "is_incomplete_date", None, "a complete date")],
    ),
    "SD2286": (["INTERVENTIONS"], [], [filled("--VAMTU", "--VAMT")]),
    **{rule: ([], ["TS"], [ts_missing(parm)]) for parm, rule in TS_REQUIRED.items()},
    **{rule: ([], ["TS"], [ts_missing(parm)]) for rule, parm in TS_ALWAYS.items()},
    **{rule: ([], ["TS"], [ts_missing_when(*when)]) for rule, when in TS_MISSING_WHEN.items()},
    **{rule: ([], ["TS"], [ts_null_when(*when)]) for rule, when in TS_NULL_WHEN.items()},
    **{
        rule: ([], ["TS"], [ts_value(parm, "invalid_duration", None, "an ISO 8601 duration")])
        for rule, parm in (("SD1217", "AGEMIN"), ("SD1219", "LENGTH"))
    },
    **{
        rule: ([], ["TS"], [ts_value(parm, "is_not_contained_by", ["Y", "N"], "Y or N")])
        for rule, parm in (("SD1223", "RANDOM"), ("SD1295", "ADDON"), ("SD1296", "ADAPT"))
    },
    **{
        rule: ([], ["TS"], [ts_value(parm, "not_matches_regex", r"^[0-9]+$", "a whole number")])
        for rule, parm in (("SD1221", "PLANSUB"), ("SD2246", "NARMS"), ("SD2249", "ACTSUB"))
    },
    **{
        rule: ([], ["TS"], [ts_value(parm, "invalid_date", None, "an ISO 8601 date")])
        for rule, parm in (("SD2245", "DCUTDTC"), ("SD2248", "SENDTC"))
    },
    "SD1269": (
        [],
        ["TS"],
        [
            ts_value(
                "RANDQT",
                "not_matches_regex",
                r"^(0?\.[0-9]+|0|1|1\.0+)$",
                "a number from 0 to 1",
            )
        ],
    ),
}

#: Agency rules CORE checks under another ID, so the sheets do not link them.
IN_CORE = {
    "SD0007": ["CORE-000699"],
    "SD0013": ["CORE-000711", "CORE-000718"],
    "SD0014": ["CORE-000308"],
    "SD0015": ["CORE-000305"],
    "SD0025": ["CORE-000866"],
    "SD0028": ["CORE-000672"],
    "SD0031": ["CORE-000892"],
    "SD0040": ["CORE-000303"],
    "SD0046": ["CORE-000302"],
    "SD0070": ["CORE-000885"],
    "SD0079": ["CORE-000927"],
    "SD0080": ["CORE-000717"],
    "SD1002": ["CORE-000711"],
    "SD1021": ["CORE-000867", "CORE-000890"],
    "SD1033": ["CORE-000318"],
    "SD1034": ["CORE-000318"],
    "SD1035": ["CORE-000522"],
    "SD1043": ["CORE-000303"],
    "SD1050": ["CORE-000132"],
    "SD1069": ["CORE-000179"],
    "SD1070": ["CORE-000179"],
    "SD1071": ["CORE-000765"],
    "SD1083": ["CORE-000321"],
    "SD1084": ["CORE-000853"],
    "SD1087": ["CORE-000328"],
    "SD1091": ["CORE-000776"],
    "SD1121": ["CORE-001043"],
    "SD1122": ["CORE-000863"],
    "SD1123": ["CORE-000099"],
    "SD1124": ["CORE-000774"],
    "SD1130": ["CORE-000302"],
    "SD1131": ["CORE-000643"],
    "SD1133": ["CORE-000791"],
    "SD1134": ["CORE-000791"],
    "SD1150": ["CORE-000743"],
    "SD1151": ["CORE-000743"],
    "SD1203": ["CORE-000720"],
    "SD1204": ["CORE-000952"],
    "SD1205": ["CORE-000239"],
    "SD1206": ["CORE-000238"],
    "SD1207": ["CORE-000238"],
    "SD1208": ["CORE-000714"],
    "SD1212": ["CORE-000542"],
    "SD1238": ["CORE-000248"],
    "SD1245": ["CORE-000165"],
    "SD1330": ["CORE-000707"],
    "SD1332": ["CORE-000657"],
    "SD1333": ["CORE-000659"],
    "SD1334": ["CORE-000713"],
    "SD1335": ["CORE-000658"],
    "SD1339": ["CORE-000701"],
    "SD1347": ["CORE-000841"],
    "SD1439": ["CORE-000914"],
    "SD1445": ["CORE-000915"],
    "SD2247": ["CORE-000505"],
    "SD1448": ["CORE-000732"],
    "SD1452": ["CORE-000518"],
    "SD2005": ["CORE-000705"],
    "SD2020": ["CORE-000068"],
    "SD2023": ["CORE-001043"],
    "SD2236": ["CORE-000655"],
    "SD2237": ["CORE-000656"],
    "SD2270": ["CORE-000700"],
    "SD2271": ["CORE-000862"],
    "SD2272": ["CORE-000864"],
    "SD1142": ["CORE-000765"],
    "SD1310": ["CORE-000741"],
    "SD1311": ["CORE-000741"],
    "SD1313": ["CORE-000701"],
    "SD1454": ["CORE-000110"],
    "SD1461": ["CORE-000024"],
    "SD1464": ["CORE-000094"],
    "SD1465": ["CORE-000017"],
    "SD1467": ["CORE-000014"],
    "SD1468": ["CORE-000291"],
    "SD1469": ["CORE-000292"],
    "SD1470": ["CORE-000290"],
    "SD1471": ["CORE-000289"],
    "SD1472": ["CORE-000298"],
    "SD1473": ["CORE-000299"],
    "SD2022": ["CORE-000189"],
    "SD2228": ["CORE-000741"],
    "SD2231": ["CORE-000741"],
    "SD2288": ["CORE-000296"],
}

#: Agency rules that would report correct SDTMIG 3.4 data.
SDTM_NOT_RELEVANT = {
    "SD0021": "DS and DV records have no end date, so correct records would be reported.",
    "SD0022": "The start of a medical history event can be unknown.",
    "SD0026": "A result can have no unit, for example pH.",
    "SD0029": "A result can have no unit, for example pH.",
    "SD0084": "An infant can have AGE 0.",
    "SD0087": "A subject who is randomized but not treated can have no RFSTDTC.",
    "SD1129": "SDTMIG 3.4 has no AGETXT, and CORE reports a missing AGE.",
    "SD1135": "RFSTDTC can be the randomization date, after a run-in treatment.",
    "SD1202": "A serious adverse event can start after the end of participation.",
    "SD1209": "A subject on treatment at the data cut has no RFXENDTC.",
    "SD1210": "The data cannot show that a study did not collect the consent date.",
    "SD1364": "SDTMIG 3.4 gives the reason in ARMNRS, which CORE checks.",
    "SD2019": "SDTMIG 3.4 has no AGETXT.",
    "SD1265": "A coded value is assigned, but it is not subjective, so QEVAL can be null.",
    "SD1312": "A device study has no pharmacological class.",
    "SD1354": "An arm can have no subject yet.",
    "SD1375": "RFENDTC can be another date than the end of treatment.",
    "SD1376": "A subject on treatment at the data cut has no RFENDTC.",
    "SD1462": "A sponsor can use another class than the primary SOC for the analysis.",
    "SD1463": "A sponsor can use another class than the primary SOC for the analysis.",
    "SD1476": "Some countries do not allow the collection of race.",
    "SD0082": "A subject on treatment has no final disposition record yet.",
    "SD1446": "A subject on treatment has no final disposition record yet.",
    "SD1340": "SDTMIG 3.4 gives the reason in ARMNRS, which CORE checks.",
    "SD2223": "A device study has no pharmacological class.",
}
SDTM_OUTSIDE = "Needs a dictionary, controlled terminology or the Define-XML."
NOT_FOR_34 = "The PMDA sheet does not mark it for SDTMIG 3.4."
EXTERNAL = frozenset(
    """
    SD0008 SD0008C SD0037 SD0054 SD0059 SD0060 SD0061 SD1063 SD1114 SD1114C SD1152 SD1228 SD1229
    SD1230 SD1231 SD1322 SD1323 SD1324 SD1325 SD1344 SD1345 SD1346 SD1440 SD1441 SD1442 SD1443
    SD1444 SD2006 SD2007 SD2008 SD2008C SD2009 SD2010 SD2010C SD2011 SD2012 SD2012C SD2013 SD2014
    SD2015 SD2015C SD2016 SD2240 SD2241 SD2242 SD2243 SD2244 SD2250 SD2251 SD2253 SD2254 SD2256
    SD2257 SD2258 SD2259 SD2260 SD2261 SD2262 SD2263 SD2264 SD2265 SD2266 SD2267 SD2268 SD2269
    SD2283 SD2285
    """.split()
)
SECOND_DATASET = frozenset("SD1233 SD1318 SD1321".split())
#: TS parameters the FDA conformance guide lists as desired.
DESIRED = frozenset("SD2274 SD2276 SD2277 SD2278 SD2279 SD2282 SD2287".split())
NOT_WRITTEN = {
    **dict.fromkeys(
        ("SD1020", "SD1106", "SD1107", "SD1108", "SD1109", "SD1110", "SD1111", "SD1112")
        + ("SD1113", "SD1115"),
        "A single dataset cannot show that the study lacks another one.",
    ),
    **dict.fromkeys(
        ("SD1117", "SD1201", "SD1237", "SD1352"),
        "The key of a record is in the Define-XML; a fixed key reports correct records.",
    ),
    **dict.fromkeys(("SD1457", "SD1474"), "The finding would not name the dataset or variable."),
    "SD1475": "Needs the label, which Fleet does not pass to CORE.",
    "SD0006": "A subject can have no baseline record.",
    "SD0062": "Fleet reads the file before CORE, and names a file it cannot read.",
    "SD1029": "CORE checks named variables, and this rule is for every variable.",
    "SD1077": "The sheet does not list the variables that the agency expects.",
    "SD1078": "CORE checks named variables, and this rule is for every variable.",
    "SD1082": "Needs the stored length, which only the XPT file has.",
    "SD1096": "Needs the stored length, which only the XPT file has.",
    "SD1116": "Needs the stored length, which only the XPT file has.",
    "SD1120": "Only a person can see that a supplemental qualifier is a comment.",
    "SD1234": "Belongs to the guide for medical devices (SDTMIG-MD).",
    "SD1260": "The sheet does not list the terminologies that have a version.",
    "SD1263": "It uses the test code ORGANISM, which a study can replace by another one.",
    "SD9999": "Not a check of the data.",
    "SD1348": "The test name tells the interval in free text.",
}


def _sdtm_reason(row: dict, marked: set[str]) -> tuple[str, str]:
    """Status and reason of an agency row without a check. *marked* rows are for 3.4."""
    if row["id"] in SDTM_NOT_RELEVANT:
        return "not_relevant", SDTM_NOT_RELEVANT[row["id"]]
    if row["id"] not in marked:
        return "not_relevant", NOT_FOR_34
    if row["id"].startswith("CT") or row["id"] in EXTERNAL:
        return "not_implemented", SDTM_OUTSIDE
    if row["id"] in SECOND_DATASET:
        return "not_implemented", "Needs a second dataset, for example DM or TA."
    if row["id"] in DESIRED:
        return "not_implemented", "FDA lists the parameter as desired, not as required."
    return "not_implemented", NOT_WRITTEN.get(row["id"], "No check written yet.")


def _sdtm_sheet(
    register: dict, files: dict[str, dict], source: str, agency: str, origin: str, version: str
) -> None:
    """Add the rule files of one agency for SDTM and set the status of each of its rows."""
    # Only the PMDA sheet has a column for 3.4, so it says which shared rules fit 3.4.
    pmda = {row["id"]: "3.4" in row["versions"] for row in register["pmda_sdtm_6_0"]}
    marked = {row["id"] for row in register[source] if pmda.get(row["id"], True)}
    for row in register[source]:
        for key in ("rule", "reason"):
            row.pop(key, None)
        if row["id"] in IN_CORE:
            row["core"] = {"3.4": IN_CORE[row["id"]]}
        in_core = row.get("core", {})
        if "3.4" in in_core:
            row["status"] = "in_core"
            continue
        if row["id"] in IN_FLEET:
            row["status"] = "in_fleet"
            continue
        classes, domains, checks = SDTM_CHECKS.get(row["id"], ([], [], []))
        if not checks:
            row["status"], row["reason"] = _sdtm_reason(row, marked)
            continue
        # A version that CORE checks already gets no second finding.
        versions = [v for v in dict.fromkeys((*row["versions"], "3.4")) if v not in in_core]
        row["status"], row["rule"] = "implemented", []
        severity = f", {row['severity']}" if "severity" in row else ""
        for number, (check, message) in enumerate(checks, start=1):
            rule_id = f"{agency}-{row['id']}"
            rule_id = rule_id if len(checks) == 1 else f"{rule_id}-{number}"
            rule = _rule(
                rule_id,
                check,
                message,
                [],
                versions,
                organization=agency,
                origin=origin,
                origin_version=version,
                source_id=row["id"],
                note=f" ({agency} {row['id']}{severity})",
                standard="SDTMIG",
            )
            rule["Scope"] = {
                "Classes": {"Include": classes or ["ALL"]},
                "Domains": {"Include": domains or ["ALL"]},
            }
            if row["id"] in OPERATIONS:
                rule["Operations"] = OPERATIONS[row["id"]]
                if check["all"][0]["name"] in ("$records", "$trigger") and "TSPARMCD" not in str(
                    check
                ):
                    rule["Sensitivity"] = "Dataset"
            files[rule_id] = rule
            row["rule"].append(rule_id)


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
        operations = _operations(check)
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
        ) | ({"Operations": operations} if operations else {})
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
    standard: str = "ADaMIG",
) -> dict:
    """One rule in the CORE rule schema."""
    operators = set(re.findall(r'"operator": "(\w+)"', json.dumps(check)))
    presence = operators <= {"exists", "not_exists"}
    metadata = '"variable_name"' in json.dumps(check)
    return {
        "Core": {"Id": rule_id, "Status": "Draft", "Version": "1"},
        "Description": f"Raise a finding when {message}.",
        "Rule Type": "Variable Metadata Check" if metadata else "Record Data",
        "Sensitivity": "Dataset" if presence else "Record",
        "Executability": "Fully Executable",
        "Authorities": [
            {
                "Organization": organization,
                "Standards": [
                    {
                        "Name": standard,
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
        "Scope": {"Data Structures": {"Include": [STRUCTURES[s] for s in structures]}}
        | ({"Subclasses": {"Include": ["ADVERSE EVENT"]}} if structures == ["ADAE"] else {}),
        "Check": check,
        "Outcome": {"Message": f"{message}{note}"},
    }


def _adamig_checks(row: dict, groups: dict[frozenset[str], str]) -> tuple[list, list, str]:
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
        case "values":
            return [listed(names[0], row["values"])], versions, ""
        case "both_or_none":
            return [pair(*names)], versions, ""
        case "one_to_one":
            # Some versions name the group in another sentence, or not at all.
            group = groups.get(frozenset(names))
            return [one_to_one(*names, group)], versions, ""
        case "codelist":
            return [codelist(names[0], row["values"])], versions, ""
        case "text":
            checks, reason = TEXT_CHECKS.get(row["id"], ([], "A person must read the definition."))
            versions = [v for v in versions if v >= TEXT_SINCE.get(row["id"], "1.0")]
            return checks, versions, reason or ""
    return [], versions, row.get("reason", "")


#: OCCDS 1.0 and 1.1 are both used with ADaMIG 1.1, 1.2 and 1.3.
OCCDS_ADAMIG = ["1.1", "1.2", "1.3"]


def _occds_checks(row: dict) -> tuple[list[Check], str]:
    """The checks of one OCCDS row, and what is left out."""
    name, both = row["variables"][0], len(row["versions"]) == 2
    if row["kind"] == "values":
        if row["versions"] == ["1.0"] and name != "AESER":
            return [], "OCCDS 1.1 gives a CDISC codelist instead, which can hold more values."
        return [listed(name, row["values"])], ""
    if row["kind"] == "codelist":
        return [codelist(name, row["values"])], ""
    if row["kind"] != "required":
        return [], VALUE_NOT_NAME if name == "APERIOD" else "A person must read the definition."
    if not both:
        only = row["versions"][0]
        return [], f"Only OCCDS {only} requires it, and a study does not name its OCCDS version."
    if name == "--TERM":
        return [needs("MHDECOD", "MHTERM")], "Checked for medical history; ADAE has its own row."
    if name == "CMTRT":
        return [needs("CMDECOD", "CMTRT")], ""
    return [absent(name)], ""


def _pmda_consistent() -> dict[str, tuple[str, str, str | None]]:
    """PMDA rule ID to the variable, the one it follows and the group."""
    found = {}
    for line in CONSISTENT.strip().splitlines():
        ids, _, names = line.partition(" | ")
        name, by, *group = names.split()
        found |= {rule_id: (name, by, group[0] if group else None) for rule_id in ids.split()}
    return found


def _pmda_reason(rule_id: str) -> str:
    for start in sorted(PMDA_REASONS, key=len, reverse=True):
        if rule_id.startswith(start):
            return PMDA_REASONS[start]
    return "No check written yet."


def build() -> tuple[dict[str, dict], dict[str, list[dict]]]:
    """The rule files, and the register with the status of each row."""
    register = yaml.safe_load((ROOT / "register.yaml").read_text(encoding="utf-8"))
    rules = Rules()
    #: One-to-one pair, group, data structure and version to the rule that checks it.
    mutual: dict[tuple, str] = {}
    groups = {
        frozenset(row["variables"]): row["group"] for row in register["adamig"] if "group" in row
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

    for row in (*register["adamig"], *register["occds"]):
        if reason := _not_checkable(row):
            row |= {"status": "not_checkable", "reason": reason}

    for row in register["adamig"]:
        checks, versions, reason = _adamig_checks(row, groups)
        structure = row["id"].split(".")[0]
        stem = "ADAMIG-" + row["id"].replace(".", "-").replace("*", "x").upper()
        if row["kind"] == "codelist":
            stem = f"ADAMIG-{structure}-{checks[0][0]['all'][0]['name'].replace('*', 'x')}-CODELIST".upper()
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
            if row["kind"] == "one_to_one":
                key = (frozenset(row["variables"]), groups.get(frozenset(row["variables"])))
                for version in versions:
                    mutual.setdefault((*key, structure, version), covering[-1])
        settle(row, list(dict.fromkeys(covering)), reason)

    for row in register["occds"]:
        checks, reason = _occds_checks(row)
        rule_id = row["id"].replace("--", "").replace(".", "-").upper()
        rule_id = rule_id if rule_id.startswith("OCCDS-") else f"OCCDS-{rule_id}"
        if row["kind"] == "codelist":
            rule_id = f"OCCDS-{checks[0][0]['all'][0]['name'].replace('*', 'x')}-CODELIST".upper()
        source = {
            "organization": "CDISC",
            "origin": "ADaM OCCDS variable definition",
            "origin_version": row["versions"][-1],
            "source_id": row["id"],
        }
        structure = row["id"].split(".")[0]
        covering = []
        for check in checks:
            covering += rules.add(rule_id, check, [structure], OCCDS_ADAMIG, source)
        settle(row, covering, reason)

    consistency = _pmda_consistent()
    others = list(rules.files)
    for row in register["pmda_adam_6_0"]:
        if row["id"] in IN_FLEET:
            row.pop("reason", None)
            row["status"] = "in_fleet"
            continue
        if row["id"] in PMDA_COVERED_BY:
            end = PMDA_COVERED_BY[row["id"]]
            settle(row, [r for r in others if r.endswith(end)], "Checked for some variables only.")
            continue
        found = PMDA_CHECKS.get(row["id"], [])
        checks = found if isinstance(found, list) else [found]
        structures = list(
            dict.fromkeys(PMDA_DATASETS[d] for d in row["datasets"] if d in PMDA_DATASETS)
        )
        covering = []
        versions = row["versions"]
        if row["id"] in consistency:
            name, by, group = consistency[row["id"]]
            keys = {
                (s, v): (frozenset((name, by)), group, s, v) for s in structures for v in versions
            }
            covering = [mutual[key] for key in keys.values() if key in mutual]
            left = [pair for pair, key in keys.items() if key not in mutual]
            structures = [s for s in structures if any(pair[0] == s for pair in left)]
            versions = [v for v in versions if any(pair[1] == v for pair in left)]
            checks = [consistent(name, by, group)] if left else []
        for number, check in enumerate(checks, start=1):
            rule_id = f"PMDA-{row['id']}" if len(checks) == 1 else f"PMDA-{row['id']}-{number}"
            source = {
                "organization": "PMDA",
                "origin": "PMDA Validation Rules",
                "origin_version": "6.0",
                "source_id": row["id"],
                "note": f" (PMDA {row['id']}, {row['severity']})",
            }
            covering += rules.add(rule_id, check, structures, versions, source)
        reason = "" if covering else _pmda_reason(row["id"])
        if not structures and not covering:
            reason = DEVICE
        if row["id"] == "AD0159":
            reason = "Not checked: ADY and ARELTM."
        settle(row, list(dict.fromkeys(covering)), reason)

    pmda = ("pmda_sdtm_6_0", "PMDA", "PMDA Validation Rules", "6.0")
    fda = ("fda_sdtm_1_6", "FDA", "FDA Validator Rules", "1.6")
    for sheet in (pmda, fda):
        _sdtm_sheet(register, rules.files, *sheet)
    return rules.files, register


def render() -> dict[Path, str]:
    """Every generated file with its text."""
    from gen_rule_register import dump

    files, register = build()
    out = {ROOT / "register.yaml": dump(register)}
    for rule_id, rule in files.items():
        folder = rule_id.partition("-")[0].lower()
        out[ROOT / folder / f"{rule_id}.yaml"] = yaml.safe_dump(rule, sort_keys=False, width=100)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail when a file is stale")
    args = parser.parse_args()
    files = render()
    present = {*ROOT.glob("*/*.yaml")}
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
