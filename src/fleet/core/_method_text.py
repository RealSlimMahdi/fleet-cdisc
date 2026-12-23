"""Define-XML method text of the sub-namespace verbs (``pk.blq_flag``, ``onco.aval_resp``).

One function per verb.  It gets the keys of the ``derivation:`` block, with the
defaults filled in, and a function that names a variable for the reader
(``WEIGHT`` is ``ADSL.WEIGHT`` in a define).  It returns the text a reviewer
reads in the ``MethodDef``.

The standard of each text (ADR-0083): a reader with no clinical knowledge and no
access to the code can derive the variable again.  In this order:

1. what the variable is, in plain words;
2. the variables it comes from, with their units;
3. the steps, in words;
4. the formula, when the value is a calculation;
5. when the value is missing;
6. the source, only when the block follows it.

An abbreviation is explained in each text that uses it, because a reviewer can
read one variable only.  No code: no expression, no pattern, no ``null``.

A function and not a template, because the rule of a clinical verb depends on
the *value* of a key: ``inclusive: false`` changes "38.0 or higher" into "higher
than 38.0", and ``text_col: null`` removes half of the BLQ rule.

This text goes into a submission.  Review a change here as content: compare it
with the code of the verb, not with its name.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

Block = Mapping[str, Any]
#: Names a column for the reader: ``WEIGHT`` → ``ADSL.WEIGHT``.
Var = Callable[[str], str]


# ── words ────────────────────────────────────────────────────────────


def _num(value: Any) -> str:
    """A number as a reviewer writes it: ``40.0`` is ``40``."""
    if type(value) is float and value.is_integer():
        return str(int(value))
    return str(value)


def _tenths(value: Any) -> str:
    """A temperature: ``38`` is ``38.0``."""
    if type(value) in (int, float) and value == int(value):
        return f"{value:.1f}"
    return str(value)


def _count(n: Any, noun: str) -> str:
    """``1 hour``, ``2 hours``."""
    return f"{_num(n)} {noun}{'' if n == 1 else 's'}"


def _list(values: Any, last: str = "or") -> str:
    """``CR``, ``CR or PR``, ``CR, PR or SD``."""
    texts = [_num(v) for v in values]
    return (
        f" {last} ".join([", ".join(texts[:-1]), texts[-1]]) if len(texts) > 1 else "".join(texts)
    )


def _text(*lines: str) -> str:
    """The lines that apply, one below the other."""
    return "\n".join(line for line in lines if line)


def _steps(*steps: str) -> str:
    """The steps that apply, numbered; one step needs no number."""
    used = [step for step in steps if step]
    if len(used) == 1:
        return used[0]
    return "\n".join(f"({n}) {step}" for n, step in enumerate(used, start=1))


def _rounded(digits: Any) -> str:
    """The rounding, empty at full precision (ADR-0025)."""
    if digits is None:
        return ""
    return f"Rounded to {_count(digits, 'decimal place')}. A half is rounded away from zero."


def _group(by: Any, var: Var) -> str:
    """``for each subject (ADRS.USUBJID)``, or the variables of the group."""
    keys = list(by or ["USUBJID"])
    if keys == ["USUBJID"]:
        return f"for each subject ({var('USUBJID')})"
    return f"for each group of records with the same {_list(map(var, keys), 'and')}"


def _of(by: Any) -> str:
    """What the group is called later in the text."""
    return "subject" if list(by or ["USUBJID"]) == ["USUBJID"] else "group"


_LLOQ = "lower limit of quantification (LLOQ, the smallest amount that the laboratory can measure reliably)"
_NO_RECORD = "The study defines no value for this rule, so the variable is missing for all records."


# ── adsl ─────────────────────────────────────────────────────────────


def _age(birth: str, day: str, called: str, block: Block, var: Var) -> str:
    missing = f"Missing when the date of birth or the {called} is missing or incomplete."
    source = f"Derived from the date of birth {var(birth)} and the {called} {var(day)}. The time of the day is not used."
    if block["unit"] == "decimal":
        return _text(
            f"Age in years, with decimals, on the {called}. {source}",
            "The number of days between the two dates is divided by 365.25, the mean number of days in a year.",
            f"Formula: ({day} - {birth}) / 365.25.",
            _rounded(block["round_digits"]),
            missing,
        )
    return _text(
        f"Age in completed years on the {called}. {source}",
        f"The age is the year of the {called} minus the year of birth, minus 1 when the birthday is not yet "
        "reached in that year. A person born on 29 February has the birthday on 1 March in a year that has no "
        f"29 February. When the {called} is before the date of birth, the age is the number of completed years "
        "between the two dates, with a minus sign.",
        missing,
    )


def adsl_age_from_dates(block: Block, var: Var) -> str:
    return _age(block["birth_date"], block["reference_date"], "reference date", block, var)


def adsl_age_years(block: Block, var: Var) -> str:
    age, unit = var(block["age_col"]), var(block["age_unit_col"])
    return _text(
        f"Age in years. Derived from the age {age} and its unit {unit}. The unit is read in upper or lower case.",
        "When the unit is YEARS, the age does not change. MONTHS: the age is divided by 12. WEEKS: the age is "
        "multiplied by 7 and divided by 365.25. DAYS: the age is divided by 365.25. HOURS: the age is divided by "
        "8766 (365.25 days of 24 hours).",
        _rounded(block["round_digits"]),
        "Missing when the age is missing, or when the unit is missing or is another word.",
    )


# ── metabolic ────────────────────────────────────────────────────────


def _ratio(name: str, top: tuple[str, str], bottom: tuple[str, str], block: Block, var: Var) -> str:
    (top_name, top_col), (bottom_name, bottom_col) = top, bottom
    return _text(
        f"{name}. Derived as the {top_name} {var(top_col)} divided by the {bottom_name} {var(bottom_col)}. The "
        "two values are in the same unit.",
        f"Formula: {top_col} / {bottom_col}.",
        _rounded(block["round_digits"]),
        f"Missing when one of the two values is missing, when the {bottom_name} is 0, or when the ratio before "
        "rounding is higher than 2, because the two values are then not in the same unit.",
    )


def metabolic_waist_hip_ratio(block: Block, var: Var) -> str:
    waist, hip = block["waist_col"], block["hip_col"]
    return _ratio(
        "Waist-to-hip ratio", ("waist circumference", waist), ("hip circumference", hip), block, var
    )


def metabolic_waist_height_ratio(block: Block, var: Var) -> str:
    waist, height = block["waist_col"], block["height_col"]
    return _ratio(
        "Waist-to-height ratio", ("waist circumference", waist), ("height", height), block, var
    )


def _sex(block: Block, var: Var) -> str:
    male, female = block["sex_male_value"], block["sex_female_value"]
    return f"the sex {var(block['sex_col'])} ({male} = male, {female} = female)"


def _other_sex(block: Block) -> str:
    return f"the sex is not {block['sex_male_value']} or {block['sex_female_value']}"


def metabolic_body_fat_pct(block: Block, var: Var) -> str:
    bmi, age = block["bmi_col"], block["age_col"]
    return _text(
        f"Percentage of body fat, estimated from the body mass index {var(bmi)} in kg/m2, the age {var(age)} in "
        f"completed years and {_sex(block, var)}. There is one equation for persons older than 15 years, and one "
        "for persons of 15 years or younger.",
        f"Formula, older than 15 years: 1.2 × {bmi} + 0.23 × {age} - 10.8 (male only) - 5.4.",
        f"Formula, 15 years or younger: 1.51 × {bmi} - 0.70 × {age} - 3.6 (male only) + 1.4.",
        _rounded(block["round_digits"]),
        f"Missing when the body mass index or the age is missing, or when {_other_sex(block)}.",
        "Source: Deurenberg et al., British Journal of Nutrition, 1991.",
    )


def metabolic_visceral_fat_flag(block: Block, var: Var) -> str:
    male, female = block["male_threshold"], block["female_threshold"]
    published = male == 102 and female == 88
    return _text(
        "Abdominal obesity flag. Shows if the waist is so large that there is too much fat in the abdomen. "
        f"Derived from the waist circumference {var(block['waist_col'])} in centimeters and {_sex(block, var)}.",
        f"Set to '{block['flag_value']}' when the waist is {_num(male)} cm or more for a male, or {_num(female)} "
        "cm or more for a female.",
        "Missing when the waist is smaller, is missing, or is outside 50 to 250, because such a value is not a "
        f"waist in centimeters. Also missing when {_other_sex(block)}.",
        "Source: American Heart Association statement on the metabolic syndrome (Grundy et al., Circulation, "
        "2005)."
        if published
        else "The study defines the limits.",
    )


def metabolic_bmi_category_adult(block: Block, var: Var) -> str:
    bmi, labels = var(block["bmi_col"]), block["labels"]
    derived = f"Derived from the body mass index (BMI) {bmi} in kg/m2:"
    if labels is None:
        return _text(
            f"Weight class of an adult. {derived} 'Underweight' when it is lower than 18.5, 'Normal weight' when "
            "it is 18.5 or higher and lower than 25, 'Overweight' when it is 25 or higher and lower than 30, and "
            "'Obese' when it is 30 or higher.",
            "Missing when the BMI is missing.",
            "Source: World Health Organization, Technical Report Series 894, 2000.",
        )
    if not labels:
        return f"Weight class of an adult. {_NO_RECORD}"
    lower, classes = None, []
    for label, upper in labels.items():
        limits = [] if lower is None else [f"{_num(lower)} or higher"]
        if upper != float("inf"):
            limits.append(f"lower than {_num(upper)}")
        classes.append(f"'{label}' when it is {' and '.join(limits)}")
        lower = upper
    return _text(
        f"Weight class of an adult. {derived} {_list(classes, 'and')}.",
        "Missing when the BMI is missing or is in no class.",
        "The study defines the classes.",
    )


# ── neuro ────────────────────────────────────────────────────────────


def neuro_centiloid(block: Block, var: Var) -> str:
    suvr, slope, intercept = block["suvr_col"], block["slope"], block["intercept"]
    what = (
        "Amount of amyloid (a protein) in the brain on the Centiloid scale. On this scale, 0 is the mean of young "
        "healthy persons and 100 is the mean of patients with typical Alzheimer's disease. Derived from the "
        f"standardized uptake value ratio (SUVR) {var(suvr)} of the PET scan."
    )
    origin = "The study gives the slope and the intercept."
    if slope is None and intercept is None:
        from fleet.adam.neuro_namespace import centiloid_calibration

        key = (block["tracer"], block["pipeline"], block["ref_region"])
        slope, intercept = centiloid_calibration(*key) or (None, None)
        origin = (
            "The slope and the intercept are those of the tracer {}, the image analysis {} and the reference "
            "region {}."
        ).format(*key)
    if slope is None or intercept is None:
        # The verb refuses this block; the define must not show an invented equation.
        return _text(what, "The slope and the intercept of the conversion are not known.")
    sign = "-" if intercept < 0 else "+"
    return _text(
        f"{what} The SUVR is multiplied by a slope, and an intercept is added. {origin}",
        f"Formula: {_num(slope)} × {suvr} {sign} {_num(abs(intercept))}.",
        _rounded(block["round_digits"]),
        "Missing when the SUVR is missing or is not above 0.",
        "Source: Klunk et al., Alzheimer's & Dementia, 2015.",
    )


def _classes(*classes: tuple[str, Any, Any]) -> str:
    """``'Mild' when it is 19 or higher and lower than 24``; the first class has a closed top."""
    out = []
    for n, (label, low, high) in enumerate(classes):
        limits = (
            f"from {_num(low)} to {_num(high)}"
            if n == 0
            else f"{_num(low)} or higher and lower than {_num(high)}"
        )
        out.append(f"'{label}' when it is {limits}")
    return _list(out, "and")


def neuro_mmse_category(block: Block, var: Var) -> str:
    normal, mild, moderate = (
        block[f"{level}_threshold"] for level in ("normal", "mild", "moderate")
    )
    return _text(
        "Severity of the loss of mental ability. Derived from the total score "
        f"{var(block['score_col'])} of the Mini-Mental State Examination (MMSE), a test from 0 to 30 in which a "
        "higher score is better: "
        f"{_classes(('Normal', normal, 30), ('Mild', mild, normal), ('Moderate', moderate, mild), ('Severe', 0, moderate))}.",
        "Missing when the score is missing or is outside 0 to 30.",
        "Source: Tombaugh and McIntyre, Journal of the American Geriatrics Society, 1992."
        if (normal, mild, moderate) == (24, 19, 10)
        else "The study defines the limits.",
    )


def neuro_moca_category(block: Block, var: Var) -> str:
    normal, mci = block["normal_threshold"], block["mci_threshold"]
    return _text(
        "Category of mental ability. Derived from the total score "
        f"{var(block['score_col'])} of the Montreal Cognitive Assessment (MoCA), a test from 0 to 30 in which a "
        f"higher score is better: {_classes(('Normal', normal, 30), ('MCI', mci, normal), ('Impaired', 0, mci))}. "
        "MCI is mild cognitive impairment.",
        "Missing when the score is missing or is outside 0 to 30.",
        f"Source: Nasreddine et al., Journal of the American Geriatrics Society, 2005, for the limit of {_num(normal)}. "
        "The study defines the limit between 'MCI' and 'Impaired'."
        if normal == 26
        else "The study defines the limits.",
    )


def neuro_cdrsob_total(block: Block, var: Var) -> str:
    boxes = block["domain_cols"]
    return _text(
        "Severity of dementia: the Sum of Boxes of the Clinical Dementia Rating (CDR). The CDR gives a score to 6 "
        "areas of daily life, the boxes (memory, orientation, judgment, community affairs, home and hobbies, "
        "personal care). A higher sum is more severe. Derived as the sum of the 6 box scores "
        f"{_list(map(var, boxes), 'and')}.",
        f"Formula: {' + '.join(boxes)}.",
        _rounded(block["round_digits"]),
        "Missing when one of the 6 scores is missing.",
        "Source: Morris, Neurology, 1993.",
    )


def neuro_panss_total(block: Block, var: Var) -> str:
    parts = [block[f"{part}_col"] for part in ("positive", "negative", "general")]
    positive, negative, general = map(var, parts)
    return _text(
        "Severity of the symptoms of schizophrenia: the total score of the Positive and Negative Syndrome Scale "
        f"(PANSS). A higher score is more severe. Derived as the sum of the positive scale {positive}, the "
        f"negative scale {negative} and the general psychopathology scale {general}.",
        f"Formula: {' + '.join(parts)}.",
        "Missing when one of the three scores is missing.",
        "Source: Kay et al., Schizophrenia Bulletin, 1987.",
    )


# ── occds ────────────────────────────────────────────────────────────


def occds_onset_recovery(block: Block, var: Var) -> str:
    yes = ["RECOVERED/RESOLVED"]
    no = ["RECOVERING/RESOLVING", "NOT RECOVERED/NOT RESOLVED", "FATAL"]
    (yes if block["sequelae_recovered"] else no).append("RECOVERED/RESOLVED WITH SEQUELAE")
    return _text(
        "Recovery flag. Shows if the subject recovered from an event that started on or after the reference date. "
        f"Derived from the start date of the event {var(block['start_date'])}, the reference date "
        f"{var(block['ref_date'])} and the outcome of the event {var(block['outcome_col'])}. The time of the day is "
        "not used.",
        f"For an event that started on or after the reference date: 'Y' when the outcome is {_list(yes)}, and 'N' "
        f"when the outcome is {_list(no)}.",
        "Missing when the outcome is UNKNOWN or missing, when the event started before the reference date, or when "
        "one of the two dates is missing or incomplete.",
        "The study defines if a recovery with sequelae (lasting effects) is a recovery.",
    )


# ── onco ─────────────────────────────────────────────────────────────

_RESPONSES = {
    "CR": "complete response (CR)",
    "PR": "partial response (PR)",
    "SD": "stable disease (SD)",
    "NON-CR/NON-PD": "neither complete response nor progressive disease (NON-CR/NON-PD)",
    "PD": "progressive disease (PD)",
    "NE": "not evaluable (NE)",
}
_RECIST = "Source: RECIST 1.1 (Eisenhauer et al., European Journal of Cancer, 2009)"


def onco_aval_resp(block: Block, var: Var) -> str:
    codes = [f"{n} = {name}" for n, name in enumerate(_RESPONSES.values(), start=1)]
    return _text(
        f"Tumor response as a number. Derived from the tumor response {var(block['source'])}: "
        f"{', '.join(codes)}, 7 = the text 'MISSING'. A lower number is a better response.",
        "Missing when the response is blank, not done (ND) or unknown (UNK).",
    )


def onco_tumor_response_flag(block: Block, var: Var) -> str:
    responses = ["CR", "PR"] if block["responses"] is None else block["responses"]
    if not responses:
        return f"Tumor response flag. {_NO_RECORD}"
    names = [_RESPONSES.get(str(value), _num(value)) for value in responses]
    return _text(
        "Tumor response flag. Shows if the assessment is a response to the treatment. Derived from the tumor "
        f"response {var(block['source'])}.",
        f"Set to '{block['flag_value']}' when the response is {_list(names)}.",
        "Missing in all other cases.",
        f"{_RECIST}."
        if set(responses) == {"CR", "PR"}
        else "The study defines the list of responses.",
    )


def onco_best_overall_response(block: Block, var: Var) -> str:
    date, stop, days = var(block["date_col"]), block["stop_at_pd"], block["min_sd_days"]
    dates = [f"the assessment date {date}"] if stop or days else []
    if days:
        dates.append(f"the reference date {var(block['reference_date'])}")
    until = (
        ", up to the first progressive disease (PD)"
        if stop
        else ", also after a progressive disease (PD)"
    )
    return _text(
        f"Best overall response: the most favorable tumor response{until}. Derived from the tumor response "
        f"{_list([var(block['source']), *dates], 'and')}, {_group(block['by'], var)}. All records of the {_of(block['by'])} get "
        "the same value.",
        _steps(
            "Leave out the assessments after the date of the first PD. When this date is known, also leave out the "
            "assessments with no date."
            if stop
            else "",
            "Count a stable disease (SD), and a response that is neither complete response nor progressive disease "
            f"(NON-CR/NON-PD), as not evaluable (NE) when the assessment is earlier than {_count(days, 'day')} "
            "after the reference date, or when one of the two dates is missing."
            if days
            else "",
            "Take the first of these responses that occurs: complete response (CR), partial response (PR), SD, "
            "NON-CR/NON-PD, PD, NE."
            if days
            else "Take the first of these responses that occurs: complete response (CR), partial response (PR), "
            "stable disease (SD), neither complete response nor progressive disease (NON-CR/NON-PD), PD, not "
            "evaluable (NE).",
        ),
        "Set to the text 'MISSING' when no response occurs, because all are blank, not done (ND) or unknown (UNK). "
        "So the variable is never missing.",
        "A second assessment that confirms the response is not necessary.",
        f"{_RECIST}." + (" The study defines the minimum time for SD." if days else "")
        if stop
        else "The study defines that a response after a PD counts.",
    )


def onco_confirmed_response_flag(block: Block, var: Var) -> str:
    responses = block["responses"] or ["CR", "PR"]
    cr, pr = "CR" in responses, "PR" in responses
    max_ne, max_sd, days = block["max_nr_ne"], block["max_nr_sd"], block["confirmation_days"]
    names = _list([name for on, name in ((cr, "complete (CR)"), (pr, "partial (PR)")) if on])
    ne = "" if max_ne == 0 else " or not evaluable (NE)"
    limits = "the limits for NE and SD" if pr else "the limit for NE"
    sd = "" if max_sd == 0 else ", stable disease (SD)"

    def limit(maximum: Any, what: str) -> str:
        if maximum is None:
            return f"The number of {what} has no limit."
        return "" if maximum == 0 else f"At most {_num(maximum)} of them can be {what}."

    confirms = _list(
        [t for on, t in ((cr, "CR for a CR record"), (pr, "CR or PR for a PR record")) if on], "and"
    )
    allowed = [
        f"For a CR record, each must be CR{ne}." if cr else "",
        f"For a PR record, each must be CR{',' if sd or ne else ' or'} PR{sd}{ne}, and each PR must be dated before "
        "each CR."
        if pr
        else "",
        limit(max_ne, "NE"),
        limit(max_sd, "SD") if pr else "",
        "A blank response is not accepted.",
    ]
    return _text(
        f"Confirmed response flag. Marks a tumor response, {names}, that a later assessment confirms. Derived from "
        f"the tumor response {var(block['source'])} and the assessment date {var(block['date_col'])}, "
        f"{_group(block['by'], var)}.",
        _steps(
            "Leave out the assessments with no date, and those after the date of the first progressive disease (PD).",
            f"For each {_list([r for r in ('CR', 'PR') if r in responses])} record, find the first later assessment, "
            f"{_count(days, 'day')} or more after it, that has {confirms}.",
            "Check all assessments after the record, up to and including the date of the assessment of step 2. "
            + " ".join(t for t in allowed if t),
            f"Set to '{block['flag_value']}' when step 2 finds an assessment and all rules of step 3 are met.",
        ),
        "Missing in all other cases.",
        f"{_RECIST}, for the 28 days. The study defines {limits}."
        if days == 28
        else f"The study defines the number of days and {limits}.",
    )


# ── ophtha ───────────────────────────────────────────────────────────

_ETDRS = (
    "number of letters read on the ETDRS eye chart (Early Treatment Diabetic Retinopathy Study)"
)
_LOGMAR = "logMAR scale (logarithm of the minimum angle of resolution), on which a lower value is a better vision"
_BECK = "Source: Beck et al., American Journal of Ophthalmology, 2003."


def ophtha_etdrs_to_logmar(block: Block, var: Var) -> str:
    source = block["source"]
    return _text(
        f"Sharpness of vision on the {_LOGMAR}. Derived from the {_ETDRS} {var(source)}: the number of letters is "
        "multiplied by 0.02, and the result is subtracted from 1.7.",
        f"Formula: 1.7 - 0.02 × {source}.",
        _rounded(block["round_digits"]),
        "Missing when the number of letters is missing.",
        _BECK,
    )


def ophtha_logmar_to_etdrs(block: Block, var: Var) -> str:
    source = block["source"]
    return _text(
        f"Sharpness of vision as the {_ETDRS}. Derived from the value {var(source)} on the {_LOGMAR}: the value is "
        "multiplied by 50, and the result is subtracted from 85.",
        f"Formula: 85 - 50 × {source}.",
        _rounded(block["round_digits"]),
        "Missing when the logMAR value is missing.",
        _BECK,
    )


def ophtha_study_eye(block: Block, var: Var) -> str:
    return _text(
        f"Eye that the study treats or examines. Derived from the eye code {var(block['source'])}: 'LEFT' when the "
        "code is OS (oculus sinister, the left eye), 'RIGHT' when it is OD (oculus dexter, the right eye), and "
        "'BILATERAL' when it is OU (oculus uterque, both eyes). The code is read in upper or lower case.",
        "Missing when the code is missing or is another text.",
    )


def ophtha_affected_eye(block: Block, var: Var) -> str:
    locations = _list(block["loc_values"] or ["EYE"])
    return _text(
        "Affected eye. Shows if the event or the finding is in the eye that the study treats. Derived from the body "
        f"location {var(block['loc_col'])}, the side {var(block['lat_col'])} and the study eye "
        f"{var(block['study_eye_col'])}. The texts are read in upper or lower case.",
        f"Only for a record with the location {locations}, when the side and the study eye are each LEFT, RIGHT or "
        "BILATERAL. The first rule that applies gives the value:",
        _steps(
            "'Both Eyes' when the side is BILATERAL.",
            "'Study Eye' when the study eye is BILATERAL, or is the same as the side.",
            "'Fellow Eye', the other eye, in all other cases.",
        ),
        "Missing for all other records.",
    )


def _compared(direction: str, limit: str) -> str:
    """``70 or higher``, ``lower than 70``."""
    return {
        "ge": f"{limit} or higher",
        "gt": f"higher than {limit}",
        "le": f"{limit} or lower",
        "lt": f"lower than {limit}",
    }.get(direction, f"{direction} {limit}")


def ophtha_bcva_criterion(block: Block, var: Var) -> str:
    met = _compared(str(block["direction"]).lower(), _num(block["threshold"]))
    return _text(
        "Vision criterion flag. Shows if the best corrected visual acuity (BCVA, the vision with the best glasses) "
        f"meets the limit of the study. Derived from the BCVA score {var(block['value_col'])}.",
        f"Set to '{block['flag_value']}' when the score is {met}.",
        "Missing when the score does not meet the limit or is missing.",
        "The study defines the limit.",
    )


# ── peds ─────────────────────────────────────────────────────────────


def peds_age_days(block: Block, var: Var) -> str:
    birth, day = block["birth_date"], block["analysis_date"]
    return _text(
        f"Age in days on the analysis date. Derived as the number of days from the date of birth {var(birth)} to the "
        f"analysis date {var(day)}. The age is 0 on the day of birth. The time of the day is not used.",
        f"Formula: {day} - {birth}.",
        "Missing when one of the two dates is missing or incomplete.",
    )


def peds_age_months(block: Block, var: Var) -> str:
    birth, day = block["birth_date"], block["analysis_date"]
    return _text(
        f"Age in completed months on the analysis date. Derived from the date of birth {var(birth)} and the analysis "
        f"date {var(day)}. The time of the day is not used.",
        "The age is 12 times the difference between the two years, plus the difference between the two months, minus "
        "1 when the day of the month of the analysis date is before the day of the month of birth.",
        f"Formula: 12 × (year of {day} - year of {birth}) + (month of {day} - month of {birth}), minus 1 when the "
        "month is not completed.",
        "Missing when one of the two dates is missing or incomplete.",
    )


def peds_age_years(block: Block, var: Var) -> str:
    return _age(block["birth_date"], block["analysis_date"], "analysis date", block, var)


def peds_corrected_age(block: Block, var: Var) -> str:
    days, weeks = block["age_days_col"], block["gestational_weeks_col"]
    preterm, term, limit = block["preterm_weeks"], block["term_weeks"], block["max_age_years"]
    who = f"born before {_num(preterm)} weeks of pregnancy (preterm)"
    unless = ""
    if limit is not None:
        who += f", with an age of {_count(limit, 'year')} or less"
        unless = f" For a child older than {_count(limit, 'year')}, only the age is necessary."
    return _text(
        "Age in years, corrected for a birth that was too early: the age that the child would have if it was born on "
        f"the due date. Derived from the age {var(days)} in days and the length of the pregnancy at birth "
        f"{var(weeks)} in weeks.",
        "For each child, the age in days is divided by 365.25, the mean number of days in a year. "
        f"For a child {who}, the time between the birth and week {_num(term)} is first subtracted, with 7 days for "
        "each week.",
        f"Formula, no correction: {days} / 365.25.",
        f"Formula, with correction: ({days} - 7 × ({_num(term)} - {weeks})) / 365.25.",
        _rounded(block["round_digits"]),
        "Missing when the age is missing. Missing when the length of the pregnancy is missing, or is outside 20 to "
        f"45, because such a value is not in weeks.{unless}",
        "Source: American Academy of Pediatrics, Pediatrics, 2004."
        if (preterm, term, limit) == (37, 40, 3)
        else "The study defines the limits.",
    )


def peds_prematurity_flag(block: Block, var: Var) -> str:
    threshold = block["threshold"]
    return _text(
        "Preterm birth flag. Shows if the child was born too early. Derived from the length of the pregnancy at "
        f"birth {var(block['gestational_weeks_col'])} in weeks.",
        f"Set to '{block['flag_value']}' when the child was born before {_num(threshold)} weeks.",
        "Missing when the child was born later, when the length of the pregnancy is missing, or when it is outside 20 "
        "to 45, because such a value is not in weeks.",
        "Source: definition of preterm birth of the World Health Organization."
        if threshold == 37
        else "The study defines the limit.",
    )


def peds_bmi_percentile_category(block: Block, var: Var) -> str:
    what = (
        "Weight class of a child, compared with children of the same age and sex. Derived from the body mass index "
        f"(BMI) {var(block['bmi_col'])} in kg/m2, the age {var(block['age_months_col'])} in months and "
        f"{_sex(block, var)}."
    )
    missing = (
        "Missing when one of the three values is missing, when the BMI is not above 0, when "
        f"{_other_sex(block)}, or when the age is not "
    )
    if block["reference"] == "CDC2000":
        return _text(
            f"{what} The reference is the BMI-for-age table of the CDC growth charts of 2000 (file bmiagerev.csv).",
            _steps(
                "In the table, take the row of the sex, with the age in completed months plus 0.5. For example, for an "
                "age of 24.0 to 24.9 months, take the row 24.5.",
                "Compare the BMI with the percentiles P5, P85 and P95 of this row: 'Underweight' when it is lower than "
                "P5, 'Healthy weight' when it is P5 or higher and lower than P85, 'Overweight' when it is P85 or "
                "higher and lower than P95, and 'Obesity' when it is P95 or higher.",
            ),
            f"{missing}from 24 to less than 240 months.",
            "Source: Centers for Disease Control and Prevention (CDC), growth charts, 2000.",
        )
    return _text(
        f"{what} The reference is the BMI-for-age table of the World Health Organization (WHO) for 5 to 19 years.",
        _steps(
            "In the table, take the values L, M and S of the sex for the age in months. When the age is between two "
            "months, calculate each value on the straight line between the two months.",
            "Calculate the z-score, the distance to the median of the reference. Round it to 2 decimal places. A half "
            "is rounded away from zero.",
            "Give the class: 'Severe thinness' when the z-score is lower than -3, 'Thinness' when it is -3 or higher "
            "and lower than -2, 'Normal' when it is from -2 to 1, 'Overweight' when it is higher than 1 and not "
            "higher than 2, and 'Obesity' when it is higher than 2.",
        ),
        f"Formula: z-score = (({block['bmi_col']} / M) to the power L - 1) / (L × S).",
        f"{missing}from 61 to 228 months.",
        "Source: WHO growth reference 2007 (de Onis et al., Bulletin of the World Health Organization, 2007).",
    )


# ── pk ───────────────────────────────────────────────────────────────


def _blq_from(block: Block, var: Var) -> str:
    """The variables that the BLQ rule reads."""
    names = [f"the numeric result {var(block['conc_col'])}"]
    if block["text_col"] is not None:
        names.append(f"the text result {var(block['text_col'])}")
    if block["lloq_col"] is not None:
        names.append(f"the limit {var(block['lloq_col'])}")
    return _list(names, "and")


def _blq(block: Block) -> str:
    """When a result is below the limit (ADR-0015); empty when the block has no rule."""
    from fleet.adam.pk_namespace import BLQ_TEXT

    cases = []
    if block["numeric_below_lloq"] and block["lloq_col"] is not None:
        cases.append(f"the numeric result is lower than {block['lloq_col']}")
    if block["text_col"] is not None:
        shows = (
            "starts with '<' or is BLQ, BQL, BLOQ or LLOQ, in upper or lower case"
            if block["blq_text"] == BLQ_TEXT
            else f"matches the pattern {block['blq_text']}"
        )
        cases.append(f"there is no numeric result, and the text result {shows}")
    if len(cases) == 2:
        return f"A result is below the limit in two cases: (1) {cases[0]}; (2) {cases[1]}."
    return f"A result is below the limit when {cases[0]}." if cases else ""


_NO_BLQ = "The study defines no rule for a result below the limit, so no result is below it."


def pk_blq_flag(block: Block, var: Var) -> str:
    rule = _blq(block)
    return _text(
        f"Flag for a concentration below the {_LLOQ}. Derived from {_blq_from(block, var)}.",
        rule or _NO_BLQ,
        "Set to 'Y' for a result below the limit. Missing for all other results."
        if rule
        else "Missing for all records.",
    )


def pk_blqfn(block: Block, var: Var) -> str:
    rule = _blq(block)
    return _text(
        f"Number that shows a concentration below the {_LLOQ}. Derived from {_blq_from(block, var)}.",
        rule or _NO_BLQ,
        "Set to 1 for a result below the limit, and to 0 for all other results."
        if rule
        else "Set to 0 for all records.",
    )


def pk_blq_impute(block: Block, var: Var) -> str:
    conc, lloq, method = block["conc_col"], block["lloq_col"], block["method"]
    rule = _blq(block)
    if not rule:
        return _text(
            f"Analysis concentration. Derived from the numeric result {var(conc)}, with no change.",
            _NO_BLQ,
            "Missing when there is no numeric result.",
        )
    replaced = {
        "half_lloq": "replaced by half of that limit",
        "zero": "replaced by 0",
        "lloq": "replaced by that limit",
        "missing": "set to missing",
    }[method]
    no_result = (
        "when there is no numeric result and the text result does not show a result below the limit"
        if block["text_col"] is not None
        else "when there is no numeric result"
    )
    no_limit = (
        f"when a result below the limit has no value in {lloq}, or "
        if method in ("half_lloq", "lloq")
        else ""
    )
    if method == "missing":
        no_limit = "for a result below the limit, and "
    return _text(
        f"Analysis concentration. A result below the {_LLOQ} is {replaced}. Derived from {_blq_from(block, var)}.",
        rule,
        f"Formula for these results: {lloq} / 2." if method == "half_lloq" else "",
        f"All other results keep the value of {conc}.",
        f"Missing {no_limit}{no_result}.",
        "No standard sets this rule. The study defines it.",
    )


def pk_avalcat(block: Block, var: Var) -> str:
    text, digits, rule = block["text_col"], block["digits"], _blq(block)
    label = (
        f"Set to '{block['blq_label']}' for a result below the limit. For all other results, the"
        if rule
        else "The"
    )
    rounded = (
        ""
        if digits is None
        else f" The number is first rounded to {_count(digits, 'significant digit')}. A half is rounded away from zero."
    )
    return _text(
        f"Concentration as text, for a table or a listing. A result below the {_LLOQ} is shown as a label. Derived "
        f"from {_blq_from(block, var)}."
        if rule
        else f"Concentration as text, for a table or a listing. Derived from {_blq_from(block, var)}.",
        rule or _NO_BLQ,
        f"{label} numeric result is written as text, with no zeros at the end of the decimals: 5.0 is '5'.{rounded}",
        "When there is no numeric result, the text result is used. Missing when there is no text result."
        if text is not None
        else "Missing when there is no numeric result.",
    )


_TIME_UNITS = {
    "s": ("seconds", 1),
    "min": ("minutes", 60),
    "h": ("hours", 3600),
    "d": ("days", 86400),
}


def pk_nominal_time(block: Block, var: Var) -> str:
    source = block["from_col"]
    (given, size), (wanted, wanted_size) = (
        _TIME_UNITS[block[k]] for k in ("input_unit", "output_unit")
    )
    if given == wanted:
        how = "The value does not change."
        formula = ""
    else:
        larger = size > wanted_size
        factor = size // wanted_size if larger else wanted_size // size
        how = f"The value is {'multiplied' if larger else 'divided'} by {factor}."
        formula = f"Formula: {source} {'×' if larger else '/'} {factor}."
    return _text(
        f"Planned time of the sample after the dose, in {wanted}. Derived from the planned time {var(source)} in "
        f"{given}. {how}",
        formula,
        "Missing when the planned time is missing.",
    )


def pk_predose_flag(block: Block, var: Var) -> str:
    window = _count(block["window_hrs"], "hour")
    at_dose = ", or at the time of the dose" if block["include_zero"] else ""
    return _text(
        "Pre-dose sample flag. Shows if the sample was taken shortly before the dose. Derived from the time "
        f"{var(block['time_col'])} of the sample in hours after the dose. A time before the dose is negative.",
        f"Set to 'Y' when the sample was taken before the dose, and not more than {window} before it{at_dose}.",
        "Missing in all other cases.",
        "The study defines the time limit.",
    )


def pk_dose_normalized(block: Block, var: Var) -> str:
    conc, dose = block["conc_col"], block["dose_col"]
    return _text(
        "Concentration for one unit of dose, to compare subjects with different doses. Derived as the concentration "
        f"{var(conc)} divided by the dose {var(dose)}.",
        f"Formula: {conc} / {dose}.",
        "Missing when the concentration or the dose is missing, or when the dose is 0.",
    )


_NONMEM = "for the population pharmacokinetic analysis with the program NONMEM"
_EVID = "0 = observation, 1 = dose, 2 = other event, 3 = reset, 4 = reset and dose"


def pk_evid(block: Block, var: Var) -> str:
    what = f"Type of the record {_NONMEM} (EVID: {_EVID})."
    if block["from_col"] is not None:
        return _text(
            f"{what} Derived from {var(block['from_col'])}, with no change.",
            "Missing when that value is missing.",
        )
    return f"{what} Set to {_num(block['conc_indicator'])} for all records."


def pk_mdv(block: Block, var: Var) -> str:
    evid, conc = block["evid_col"], block["conc_col"]
    names, cases = [], []
    if evid is not None:
        names.append(f"the type of the record {var(evid)} ({_EVID})")
        cases.append("the record is not an observation (its type is not 0, or is missing)")
    if conc is not None:
        names.append(f"the concentration {var(conc)}")
        cases.append("the concentration is missing or is not a number")
    return _text(
        f"Missing dependent variable {_NONMEM}: shows the records that give no concentration to the analysis. "
        f"Derived from {_list(names, 'and')}.",
        f"Set to 1 when {', or '.join(cases)}. Set to 0 in all other cases.",
        "Source: NONMEM users guide.",
    )


def pk_amt(block: Block, var: Var) -> str:
    return _text(
        f"Amount of the dose {_NONMEM}. Derived from the dose {var(block['dose_col'])} and the type of the record "
        f"{var(block['evid_col'])} ({_EVID}).",
        "Set to the dose for a dose record (type 1 or 4).",
        "Missing for all other records, and when the dose is missing.",
        "Source: NONMEM users guide.",
    )


def pk_cmt(block: Block, var: Var) -> str:
    return _text(
        f"Compartment number {_NONMEM}: the part of the body in the model that receives the dose, or in which the "
        f"concentration is measured. Derived from the type of the record {var(block['evid_col'])} ({_EVID}).",
        f"Set to {_num(block['dose_cmt'])} for a dose record (type 1 or 4), and to {_num(block['conc_cmt'])} for an "
        "observation (type 0).",
        "Missing for all other records.",
        "The model of the study defines the numbers.",
    )


def pk_mrrlt(block: Block, var: Var) -> str:
    return _text(
        f"Time of the sample after the reference dose, with no negative value. Derived from the time "
        f"{var(block['arrlt_col'])} of the sample after the reference dose.",
        "A time below 0, before the dose, is set to 0. All other times do not change.",
        "Missing when the time is missing.",
    )


def pk_log_conc(block: Block, var: Var) -> str:
    conc = block["conc_col"]
    name, symbol = {
        "e": ("Natural logarithm (base e)", "ln"),
        "2": ("Logarithm with base 2", "log2"),
        "10": ("Logarithm with base 10", "log10"),
    }[block["base"]]
    return _text(
        f"{name} of the concentration {var(conc)}.",
        f"Formula: {symbol}({conc}).",
        "Missing when the concentration is missing or is not above 0, because it then has no logarithm.",
    )


def pk_anl_flag(block: Block, var: Var) -> str:
    what = "Analysis flag. Shows the records that are used in the analysis."
    if block["exclude_dtype"]:
        return _text(
            f"{what} Derived from the derivation type {var(block['dtype_col'])}, which has a value only when the "
            "study calculated the record, for example to replace a missing result.",
            "Set to 'Y' when the derivation type is missing or blank: the record was collected and not calculated.",
            "Missing for all other records.",
        )
    return f"{what} Set to 'Y' for all records."


# ── tte ──────────────────────────────────────────────────────────────

_DAYS_PER_UNIT = {
    "weeks": ("7", "7, the number of days in a week"),
    "months": ("30.4375", "30.4375, the mean number of days in a month"),
    "years": ("365.25", "365.25, the mean number of days in a year"),
}


def tte_aval(block: Block, var: Var) -> str:
    unit, one = block["unit"], block["add_one"]
    divisor, why = _DAYS_PER_UNIT.get(unit, ("", ""))
    days = "end date - start date" + (" + 1" if one else "")
    return _text(
        f"Time to the event, in {unit}. For a subject with no event, the time to the censoring: the last date on which "
        f"the subject was known to have no event. Derived from the start date {var('STARTDT')} and the end date "
        f"{var('ADT')}. When the dates also exist with a time (STARTDTM, ADTM) and are complete, the date of "
        "these variables is used.",
        "The time is the number of days from the start date to the end date"
        + (
            ", plus 1, so that the first and the last day both count. The 1 is not added when the end date is before "
            "the start date."
            if one
            else "."
        )
        + (f" The number of days is divided by {why}." if why else ""),
        f"Formula: ({days}) / {divisor}." if divisor else f"Formula: {days}.",
        "Missing when the start date or the end date is missing or incomplete.",
    )


# ── vaccine ──────────────────────────────────────────────────────────


def vaccine_fever_flag(block: Block, var: Var) -> str:
    limit, inclusive = block["threshold"], block["inclusive"]
    shown = _tenths(limit)
    lower = f"lower than {shown}" if inclusive else f"{shown} or lower"
    return _text(
        f"Fever flag. Shows if the body temperature {var(block['temp_col'])}, in degrees Celsius, is a fever.",
        f"Set to '{block['flag_value']}' when the temperature is {_compared('ge' if inclusive else 'gt', shown)}.",
        f"Missing when the temperature is {lower}, is missing, or is outside 25 to 45, because such a value is not a "
        "body temperature in degrees Celsius.",
        "Source: FDA toxicity grading scale for vaccine trials, 2007."
        if limit == 38 and inclusive
        else "The study defines the limit.",
    )


def vaccine_seroconversion_flag(block: Block, var: Var) -> str:
    aval, base, lloq = block["aval_col"], block["base_col"], block["lloq_col"]
    fold, negative = block["fold_rise"], block["seronegative_fold"]
    negative = fold if negative is None else negative
    what = (
        "Seroconversion flag. Shows if the amount of antibodies in the blood (the titer) rose enough after the "
        f"vaccination. Derived from the titer {var(aval)} and the titer before the vaccination (the baseline) "
        f"{var(base)}"
    )
    flag = block["flag_value"]
    if lloq is None:
        return _text(
            f"{what}.",
            f"Set to '{flag}' when the titer divided by the baseline is {_num(fold)} or higher.",
            f"Formula: {aval} / {base}.",
            "Missing when the result is lower, when one of the two values is missing, or when the baseline is 0.",
            "The study defines the limit.",
        )
    return _text(
        f"{what}, and from the {_LLOQ} {var(lloq)} of the baseline sample.",
        f"Set to '{flag}' in one of these cases:",
        _steps(
            f"The baseline is lower than the limit, and the titer is {_num(negative)} times the limit or higher.",
            f"The baseline is the limit or higher, and the titer is {_num(fold)} times the baseline or higher.",
        ),
        "Missing in all other cases, and when one of the three values is missing.",
        "Source: the rule of the FDA guidance for seasonal inactivated influenza vaccines, 2007."
        if fold == 4 and negative == 4
        else "The study defines the limits.",
    )


def vaccine_seroresponse_flag(block: Block, var: Var) -> str:
    return _text(
        "Antibody level flag. Shows if the amount of antibodies in the blood (the titer) reaches the limit of the "
        f"study. Derived from the titer {var(block['aval_col'])}.",
        f"Set to '{block['flag_value']}' when the titer is {_num(block['threshold'])} or higher.",
        "Missing when the titer is lower or is missing.",
        "The study defines the limit.",
    )


def vaccine_aval_adis(block: Block, var: Var) -> str:
    result, lloq, uloq, text = (
        block[k] for k in ("stresn_col", "lloq_col", "uloq_col", "orres_col")
    )
    half = block["lloq_rule"] == "half"
    low = "half of the lower limit" if half else "the lower limit"
    names = [f"the numeric result {var(result)}", f"the {_LLOQ} {var(lloq)}"]
    if uloq:
        names.append(f"the upper limit of quantification {var(uloq)}")
    if text:
        names.append(f"the result as collected {var(text)}")
    high = (
        "the upper limit"
        if uloq
        else "the number after the first '>' or '>='. When the text after this sign is not one number, the value is "
        "missing"
    )
    return _text(
        "Analysis value of the antibody test. A result outside the limits of the test is replaced by a value at the "
        f"limit. Derived from {_list(names, 'and')}.",
        "The first rule that applies gives the value:",
        _steps(
            f"When the numeric result is lower than the lower limit: {low}.",
            "When the numeric result is higher than the upper limit: the upper limit."
            if uloq
            else "",
            "When there is a numeric result between the limits: this result."
            if uloq
            else "When there is another numeric result: this result.",
            f"When there is no numeric result and the collected result contains '<': {low}."
            if text
            else "",
            f"When there is no numeric result and the collected result contains '>': {high}."
            if text
            else "",
        ),
        f"Formula for half of the lower limit: {lloq} / 2." if half else "",
        _rounded(block["round_digits"]),
        "Missing when no rule applies, or when the limit that the rule needs is missing.",
        "No standard sets the value for a result below the lower limit. The study defines it.",
    )


def vaccine_event_flag(block: Block, var: Var) -> str:
    cutoff, severity, inclusive = _num(block["cutoff"]), block["severity_col"], block["inclusive"]
    values = block["severity_values"]
    values = ["Y", "MILD", "MODERATE", "SEVERE"] if values is None else values
    names = [f"the measured value {var(block['aval_col'])}"]
    event = f"the measured value is {_compared('ge' if inclusive else 'gt', cutoff)}"
    no_event = f"the measured value is {_compared('lt' if inclusive else 'le', cutoff)}"
    if severity is not None:
        names.append(f"the severity {var(severity)}")
        if values:
            event += f", or the severity is {_list(values)}"
        no_event += ", or the severity is N"
    return _text(
        "Reaction flag. Shows if a reaction to the vaccination occurred at least one time. Derived from "
        f"{_list(names, 'and')}, {_group(block['by'], var)}.",
        f"A record shows a reaction when {event}.",
        _steps(
            f"Set to '{block['flag_value']}' on all records of the {_of(block['by'])} when at least one of its records "
            "shows a reaction.",
            f"Set to '{block['no_event_value']}' on a record of another {_of(block['by'])} when {no_event}.",
        ),
        "Missing on all other records.",
        "The study defines the limit.",
    )


#: ``algorithm:`` value → the function that gives its method text.
METHOD_TEXT = {
    name.replace("_", ".", 1): function
    for name, function in list(globals().items())
    if callable(function)
    and name.partition("_")[0]
    in {
        "adsl",
        "metabolic",
        "neuro",
        "occds",
        "onco",
        "ophtha",
        "peds",
        "pk",
        "tte",
        "vaccine",
    }
}
