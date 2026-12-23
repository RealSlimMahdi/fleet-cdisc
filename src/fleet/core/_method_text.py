"""Define-XML method text of the sub-namespace verbs (``pk.blq_flag``, ``onco.aval_resp``).

One function per verb.  It takes the keys of the ``derivation:`` block, with
the defaults filled in, and returns the sentence a reviewer reads in the
``MethodDef``.  A function and not a template, because the rule of a clinical
verb depends on the *value* of a key: ``inclusive: false`` changes "at or
above" into "above", and ``text_col: null`` removes half of the BLQ rule.

This text goes into a submission.  Review a change here as content: compare
it with the code of the verb, not with its name.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

Block = Mapping[str, Any]


def _num(value: Any) -> str:
    """A number as a reviewer writes it: ``38.0`` is ``38``."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _count(n: Any, noun: str) -> str:
    """``1 hour``, ``2 hours``."""
    return f"{_num(n)} {noun}{'' if n == 1 else 's'}"


def _any_of(values: Any) -> str:
    """``CR``, ``CR or PR``, ``CR, PR or SD``."""
    texts = [_num(v) for v in values]
    return " or ".join([", ".join(texts[:-1]), texts[-1]]) if len(texts) > 1 else "".join(texts)


def _rounded(digits: int | None) -> str:
    """The rounding clause, empty at full precision (ADR-0025)."""
    if digits is None:
        return ""
    return f", rounded to {_count(digits, 'decimal place')}, half away from zero"


def _then_rounded(digits: int | None) -> str:
    """The rounding as the last sentence, for a rule with several branches."""
    if digits is None:
        return ""
    return f" The result is rounded to {_count(digits, 'decimal place')}, half away from zero."


#: A rule that selects no record, as the verb applies it.
_ALL_NULL = "Missing for all records."
_NO_BLQ = "No record is treated as below the limit of quantification."


def _per(by: Any) -> str:
    return ", ".join(by or ["USUBJID"])


# ── adsl ─────────────────────────────────────────────────────────────


def _age(birth: str, reference: str, block: Block) -> str:
    missing = "Missing when a date is missing or incomplete."
    if block["unit"] == "decimal":
        return (
            f"Age in years: {reference} minus {birth} in days, divided by 365.25"
            f"{_rounded(block['round_digits'])}. {missing}"
        )
    return (
        f"Age in completed years from {birth} to {reference}. A birthday on 29 February counts "
        f"from 1 March in a year with no such day. Negative when {reference} is before {birth}. "
        f"{missing}"
    )


def adsl_age_from_dates(block: Block) -> str:
    return _age(block["birth_date"], block["reference_date"], block)


def adsl_age_years(block: Block) -> str:
    age, unit = block["age_col"], block["age_unit_col"]
    return (
        f"Age in years from {age} by {unit}: YEARS unchanged, MONTHS / 12, WEEKS * 7 / 365.25, "
        f"DAYS / 365.25, HOURS / 8766{_rounded(block['round_digits'])}. Missing when {age} is "
        f"missing, or when {unit} is missing or another value."
    )


# ── metabolic ────────────────────────────────────────────────────────


def _ratio(top: str, bottom: str, digits: int | None) -> str:
    return (
        f"{top} divided by {bottom}, both in the same unit{_rounded(digits)}. Missing when one "
        f"of them is missing, {bottom} is 0, or the ratio before rounding is above 2."
    )


def metabolic_waist_hip_ratio(block: Block) -> str:
    return _ratio(block["waist_col"], block["hip_col"], block["round_digits"])


def metabolic_waist_height_ratio(block: Block) -> str:
    return _ratio(block["waist_col"], block["height_col"], block["round_digits"])


def metabolic_body_fat_pct(block: Block) -> str:
    bmi, age, sex = block["bmi_col"], block["age_col"], block["sex_col"]
    return (
        "Body fat percentage by the Deurenberg equation (1991): "
        f"1.2 * {bmi} + 0.23 * {age} - 10.8 * S - 5.4, or for {age} of 15 years or less "
        f"1.51 * {bmi} - 0.70 * {age} - 3.6 * S + 1.4, where S is 1 when {sex} is "
        f"{block['sex_male_value']} and 0 when {sex} is {block['sex_female_value']}"
        f"{_rounded(block['round_digits'])}; missing for another {sex}, and when {bmi} or {age} is missing."
    )


def metabolic_visceral_fat_flag(block: Block) -> str:
    waist, sex = block["waist_col"], block["sex_col"]
    return (
        f"Set to '{block['flag_value']}' when {waist} is at or above "
        f"{_num(block['male_threshold'])} cm ({sex} = {block['sex_male_value']}) or "
        f"{_num(block['female_threshold'])} cm ({sex} = {block['sex_female_value']}); missing "
        f"otherwise, for another {sex}, and when {waist} is missing or outside 50 to 250 cm."
    )


def metabolic_bmi_category_adult(block: Block) -> str:
    bmi, labels = block["bmi_col"], block["labels"]
    if labels is None:
        return (
            f"WHO adult class of {bmi}: Underweight (below 18.5), Normal weight (18.5 to below "
            "25), Overweight (25 to below 30), Obese (30 or more). Missing when "
            + f"{bmi} is missing."
        )
    if not labels:
        return _ALL_NULL
    lower, classes = None, []
    for label, upper in labels.items():
        if upper == float("inf"):
            classes.append(f"{label} ({_num(lower)} or more)" if lower is not None else str(label))
        elif lower is None:
            classes.append(f"{label} (below {_num(upper)})")
        else:
            classes.append(f"{label} ({_num(lower)} to below {_num(upper)})")
        lower = upper
    return f"Class of {bmi}: {', '.join(classes)}. Missing when {bmi} is missing or in no class."


# ── neuro ────────────────────────────────────────────────────────────


def neuro_centiloid(block: Block) -> str:
    suvr, slope, intercept, source = block["suvr_col"], block["slope"], block["intercept"], ""
    if slope is None and intercept is None:
        from fleet.adam.neuro_namespace import centiloid_calibration

        key = (block["tracer"], block["pipeline"], block["ref_region"])
        slope, intercept = centiloid_calibration(*key) or (None, None)
        source = " (calibration for {}, {}, {})".format(*key)
    if slope is None or intercept is None:
        # The verb refuses this block; the define must not show an invented equation.
        return f"Centiloid value from {suvr}: the slope and the intercept are not known."
    return (
        f"Centiloid value: {_num(slope)} * {suvr} "
        f"{'-' if intercept < 0 else '+'} {_num(abs(intercept))}{source}"
        f"{_rounded(block['round_digits'])}; missing when {suvr} is missing, 0 or below."
    )


def neuro_mmse_category(block: Block) -> str:
    normal, mild, moderate = (
        block[f"{level}_threshold"] for level in ("normal", "mild", "moderate")
    )
    return (
        f"MMSE severity from {block['score_col']}: Normal ({normal} to 30), Mild ({mild} to "
        f"below {normal}), Moderate ({moderate} to below {mild}), Severe (0 to below "
        f"{moderate}). Missing when {block['score_col']} is missing or outside 0 to 30."
    )


def neuro_moca_category(block: Block) -> str:
    normal, mci = block["normal_threshold"], block["mci_threshold"]
    return (
        f"MoCA category from {block['score_col']}: Normal ({normal} to 30), MCI ({mci} to "
        f"below {normal}), Impaired (0 to below {mci}). Missing when "
        f"{block['score_col']} is missing or outside 0 to 30."
    )


def neuro_cdrsob_total(block: Block) -> str:
    return (
        f"CDR Sum of Boxes: {' + '.join(block['domain_cols'])}"
        f"{_rounded(block['round_digits'])}; missing when a box score is missing."
    )


def neuro_panss_total(block: Block) -> str:
    return (
        f"PANSS total: {block['positive_col']} + {block['negative_col']} + "
        f"{block['general_col']}; missing when a subscale is missing."
    )


# ── occds ────────────────────────────────────────────────────────────


def occds_onset_recovery(block: Block) -> str:
    start, ref, outcome = block["start_date"], block["ref_date"], block["outcome_col"]
    sequelae = "RECOVERED/RESOLVED WITH SEQUELAE"
    yes, no = (
        ["RECOVERED/RESOLVED"],
        ["RECOVERING/RESOLVING", "NOT RECOVERED/NOT RESOLVED", "FATAL"],
    )
    (yes if block["sequelae_recovered"] else no).append(sequelae)
    return (
        f"For an event with the date of {start} on or after the date of {ref}: 'Y' when {outcome} "
        f"is {_any_of(yes)}; 'N' when {outcome} is {_any_of(no)}; missing when {outcome} is UNKNOWN "
        f"or missing. Missing for an event that started before {ref} or has no complete start date."
    )


# ── onco ─────────────────────────────────────────────────────────────


def onco_aval_resp(block: Block) -> str:
    source = block["source"]
    return (
        f"Numeric code of {source}: CR = 1, PR = 2, SD = 3, NON-CR/NON-PD = 4, PD = 5, NE = 6, and "
        f"7 for the text 'MISSING'. Missing when {source} has no value, or is ND or UNK."
    )


def onco_tumor_response_flag(block: Block) -> str:
    responses = ["CR", "PR"] if block["responses"] is None else block["responses"]
    if not responses:
        return _ALL_NULL
    return (
        f"Set to '{block['flag_value']}' when {block['source']} is {_any_of(responses)}; "
        "missing otherwise."
    )


def onco_best_overall_response(block: Block) -> str:
    source, date, per = block["source"], block["date_col"], _per(block["by"])
    if block["stop_at_pd"]:
        read = (
            f"over the assessments up to and including the date of the first PD by {date}. In a "
            "group with a dated PD, an assessment with no date is not used"
        )
    else:
        read = "over all assessments, also those after a PD"
    text = (
        f"Best {source} per {per}, on each record of the group, in the order CR, PR, SD, "
        f"NON-CR/NON-PD, PD, NE, MISSING, {read}."
    )
    if block["min_sd_days"]:
        text += (
            f" SD or NON-CR/NON-PD counts as NE when {date} is before {block['reference_date']} + "
            f"{block['min_sd_days']} days, or when one of the two dates is missing."
        )
    return text + (
        " The text 'MISSING' when the group has no response (no value, ND or UNK). A confirmation "
        "of the response is not required."
    )


def onco_confirmed_response_flag(block: Block) -> str:
    responses = block["responses"] or ["CR", "PR"]
    source, date, days = block["source"], block["date_col"], block["confirmation_days"]
    max_ne, max_sd = block["max_nr_ne"], block["max_nr_sd"]
    how, between = [], []
    ne = "NE" if max_ne is None else f"at most {max_ne} NE"
    if "CR" in responses:
        how.append("CR for a CR")
        between.append(f"for a CR, only CR and {ne}")
    if "PR" in responses:
        how.append("CR or PR for a PR")
        sd = "" if max_sd == 0 else (", SD" if max_sd is None else f", at most {max_sd} SD")
        between.append(f"for a PR, only CR, PR{sd} and {ne}, with each PR dated before each CR")
    return (
        f"Set to '{block['flag_value']}' on a {_any_of(responses)} record of {source} that a later "
        f"assessment confirms, per {_per(block['by'])}; missing otherwise. The confirming "
        f"assessment is the first one that is later by {date}, at least {days} days, with "
        f"{', and '.join(how)}. The assessments after the record, up to and including that date, "
        f"must be: {'; '.join(between)}. An assessment with no response in that period prevents "
        "the confirmation. Assessments with no date, and those after the first PD, are not used."
    )


# ── ophtha ───────────────────────────────────────────────────────────


def ophtha_etdrs_to_logmar(block: Block) -> str:
    return f"logMAR value: 1.7 - 0.02 * {block['source']}{_rounded(block['round_digits'])}."


def ophtha_logmar_to_etdrs(block: Block) -> str:
    return f"ETDRS letter score: 85 - 50 * {block['source']}{_rounded(block['round_digits'])}."


def ophtha_study_eye(block: Block) -> str:
    return (
        f"LEFT when {block['source']} is OS, RIGHT when it is OD, BILATERAL when it is OU, in "
        "upper or lower case; missing otherwise."
    )


def ophtha_affected_eye(block: Block) -> str:
    lat, eye = block["lat_col"], block["study_eye_col"]
    return (
        f"For {block['loc_col']} = {_any_of(block['loc_values'] or ['EYE'])}, with {lat} and {eye} "
        f"each LEFT, RIGHT or BILATERAL (upper or lower case), the first rule that applies: 'Both "
        f"Eyes' when {lat} is BILATERAL; 'Study Eye' when {eye} is BILATERAL or equal to {lat}; "
        "'Fellow Eye' otherwise. Missing for all other records."
    )


_DIRECTIONS = {"ge": "at or above", "gt": "above", "le": "at or below", "lt": "below"}


def ophtha_bcva_criterion(block: Block) -> str:
    direction = str(block["direction"]).lower()
    return (
        f"Set to '{block['flag_value']}' when {block['value_col']} is "
        f"{_DIRECTIONS.get(direction, direction)} {_num(block['threshold'])}; missing otherwise."
    )


# ── peds ─────────────────────────────────────────────────────────────


def peds_age_days(block: Block) -> str:
    return (
        f"Age in days: the date of {block['analysis_date']} minus the date of "
        f"{block['birth_date']}, with no day added. Missing when a date is missing or incomplete."
    )


def peds_age_months(block: Block) -> str:
    birth, day = block["birth_date"], block["analysis_date"]
    return (
        f"Age in completed calendar months from {birth} to {day}: a month is complete when the day "
        f"of the month of {day} is equal to or after that of {birth}. Missing when a date is "
        "missing or incomplete."
    )


def peds_age_years(block: Block) -> str:
    return _age(block["birth_date"], block["analysis_date"], block)


def peds_corrected_age(block: Block) -> str:
    days, weeks = block["age_days_col"], block["gestational_weeks_col"]
    limit = block["max_age_years"]
    who = f"with {weeks} below {block['preterm_weeks']} weeks"
    unless = ""
    if limit is not None:
        years = _count(limit, "year")
        who += f" and an age of {years} or less"
        unless = f", unless the age is above {years}"
    return (
        f"Age in years, {days} / 365.25. For a child {who}, it is corrected for the birth before "
        f"{block['term_weeks']} weeks: ({days} - 7 * ({block['term_weeks']} - {weeks})) / 365.25."
        f"{_then_rounded(block['round_digits'])} Missing when {days} is missing, and when {weeks} "
        f"is missing or outside 20 to 45{unless}."
    )


def peds_prematurity_flag(block: Block) -> str:
    weeks = block["gestational_weeks_col"]
    return (
        f"Set to '{block['flag_value']}' when {weeks} is below {block['threshold']} weeks; missing "
        f"otherwise, and when {weeks} is missing or outside 20 to 45."
    )


_GROWTH_CLASSES = {
    "CDC2000": (
        "CDC 2000 growth charts (file bmiagerev.csv), ages 24 to below 240 months, row of the "
        "sex at the completed month + 0.5: Underweight (below the 5th percentile), Healthy weight (5th to below 85th), "
        "Overweight (85th to below 95th), Obesity (95th or above)"
    ),
    "WHO2007": (
        "WHO 2007 growth reference, ages 61 to 228 months, with z = ((BMI / M)**L - 1) / "
        "(L * S), L, M and S of the sex interpolated linearly between two months, and z "
        "rounded to 2 decimal places: Severe thinness (below -3), "
        "Thinness (-3 to below -2), Normal (-2 to 1), Overweight (above 1 to 2), Obesity "
        "(above 2)"
    ),
}


def peds_bmi_percentile_category(block: Block) -> str:
    sex = block["sex_col"]
    return (
        f"BMI-for-age class from {block['bmi_col']} (kg/m2), {block['age_months_col']} and {sex} "
        f"({block['sex_male_value']} is male, {block['sex_female_value']} is female) by the "
        f"{_GROWTH_CLASSES[block['reference']]}. Missing when a value is missing or outside the "
        "reference, or the BMI is not above 0."
    )


# ── pk ───────────────────────────────────────────────────────────────


def _blq(block: Block) -> str:
    """The condition for a BLQ record (ADR-0015); empty when the block reads no BLQ rule."""
    from fleet.adam.pk_namespace import BLQ_TEXT

    conc, lloq, text = block["conc_col"], block["lloq_col"], block["text_col"]
    parts = []
    if block["numeric_below_lloq"] and lloq is not None:
        parts.append(f"(1) {conc} is below {lloq}")
    if text is not None:
        rule = (
            "starts with '<' or is BLQ, BQL, BLOQ or LLOQ (upper or lower case, spaces ignored)"
            if block["blq_text"] == BLQ_TEXT
            else f"matches the pattern {block['blq_text']}"
        )
        parts.append(f"(2) {conc} is missing and {text} {rule}")
    # One rule needs no number.
    return ", or ".join(parts) if len(parts) > 1 else "".join(parts)[4:]


def pk_blq_flag(block: Block) -> str:
    blq = _blq(block)
    return f"Set to 'Y' when {blq}; missing otherwise." if blq else f"{_ALL_NULL} {_NO_BLQ}"


def pk_blqfn(block: Block) -> str:
    blq = _blq(block)
    return f"1 when {blq}; 0 otherwise." if blq else f"0 for all records. {_NO_BLQ}"


def pk_blq_impute(block: Block) -> str:
    conc, lloq, method = block["conc_col"], block["lloq_col"], block["method"]
    blq = _blq(block)
    if not blq:
        return f"Value of {conc}. {_NO_BLQ}"
    value = {"half_lloq": f"{lloq} / 2", "zero": "0", "lloq": lloq, "missing": "Missing"}[method]
    needs_limit = method in ("half_lloq", "lloq")
    no_limit = f" Missing when such a record has no {lloq}." if needs_limit else ""
    return f"{value} when {blq}; {conc} otherwise.{no_limit}"


def pk_avalcat(block: Block) -> str:
    conc, text, digits = block["conc_col"], block["text_col"], block["digits"]
    rounded = "" if digits is None else f", rounded to {_count(digits, 'significant digit')}"
    fallback = "Missing" if text is None else text
    shown = (
        f"{conc} as text with no zeros at the end of the decimals{rounded}. {fallback} when {conc} "
        "is not a number."
    )
    blq = _blq(block)
    return f"'{block['blq_label']}' when {blq}; otherwise {shown}" if blq else f"{shown} {_NO_BLQ}"


_TIME_UNITS = {"s": "seconds", "min": "minutes", "h": "hours", "d": "days"}


def pk_nominal_time(block: Block) -> str:
    source, target = (_TIME_UNITS.get(block[k], block[k]) for k in ("input_unit", "output_unit"))
    if source == target:
        return f"Nominal time in {target} from {block['from_col']}."
    return f"Nominal time from {block['from_col']}, converted from {source} to {target}."


def pk_predose_flag(block: Block) -> str:
    time = block["time_col"]
    end = "at or before" if block["include_zero"] else "before"
    return (
        f"Set to 'Y' when {time} is {end} 0 and not more than "
        f"{_count(block['window_hrs'], 'hour')} before 0; missing otherwise."
    )


def pk_dose_normalized(block: Block) -> str:
    dose = block["dose_col"]
    return f"{block['conc_col']} divided by {dose}; missing when {dose} is missing or 0."


def pk_evid(block: Block) -> str:
    if block["from_col"] is not None:
        return f"NONMEM event identifier: value of {block['from_col']} as an integer."
    return f"NONMEM event identifier: set to {block['conc_indicator']} for all records."


def pk_mdv(block: Block) -> str:
    evid, conc = block["evid_col"], block["conc_col"]
    parts = []
    if evid is not None:
        parts.append(f"{evid} is missing or is not 0")
    if conc is not None:
        parts.append(f"{conc} is missing or is not a number")
    return f"NONMEM missing dependent variable: 1 when {', or '.join(parts)}; 0 otherwise."


def pk_amt(block: Block) -> str:
    return (
        f"Dose amount: {block['dose_col']} on dose records ({block['evid_col']} 1 or 4); "
        "missing otherwise."
    )


def pk_cmt(block: Block) -> str:
    return (
        f"Compartment number: {block['dose_cmt']} on dose records ({block['evid_col']} 1 or 4), "
        f"{block['conc_cmt']} on observation records ({block['evid_col']} 0); missing otherwise."
    )


def pk_mrrlt(block: Block) -> str:
    time = block["arrlt_col"]
    return f"0 when {time} is below 0; {time} otherwise. Missing when {time} is missing."


def pk_log_conc(block: Block) -> str:
    name = {"e": "Natural logarithm", "2": "Base 2 logarithm", "10": "Base 10 logarithm"}
    conc = block["conc_col"]
    return (
        f"{name.get(block['base'], 'Logarithm')} of {conc}; missing when {conc} is missing, "
        "0 or below."
    )


def pk_anl_flag(block: Block) -> str:
    if block["exclude_dtype"]:
        return f"Set to 'Y' when {block['dtype_col']} is missing; missing otherwise."
    return "Set to 'Y' for all records."


# ── tte ──────────────────────────────────────────────────────────────

_DAYS_PER_UNIT = {"weeks": "7", "months": "30.4375", "years": "365.25"}


def tte_aval(block: Block) -> str:
    unit, one = block["unit"], block["add_one"]
    days = "end - start" + (" + 1 day" if one else "")
    divided = f"({days}) / {_DAYS_PER_UNIT[unit]}" if unit in _DAYS_PER_UNIT else days
    added = " The day is added only when the end is on or after the start." if one else ""
    return (
        f"Time to event or censoring in {unit}: {divided}. The end is the date of ADTM, or ADT when "
        "there is no complete ADTM; the start is the date of STARTDTM, or STARTDT when there is no "
        f"complete STARTDTM.{added} Missing when the start or the end is missing."
    )


# ── vaccine ──────────────────────────────────────────────────────────


def vaccine_fever_flag(block: Block) -> str:
    temp = block["temp_col"]
    return (
        f"Set to '{block['flag_value']}' when {temp} is "
        f"{'at or above' if block['inclusive'] else 'above'} {_num(block['threshold'])} °C; missing "
        f"otherwise, and when {temp} is missing or outside 25 to 45 °C."
    )


def vaccine_seroconversion_flag(block: Block) -> str:
    aval, base, lloq = block["aval_col"], block["base_col"], block["lloq_col"]
    flag, fold = block["flag_value"], _num(block["fold_rise"])
    if lloq is None:
        return (
            f"Set to '{flag}' when {aval} / {base} is {fold} or more; missing otherwise, and when "
            f"{aval} is missing or {base} is missing or 0."
        )
    negative = block["seronegative_fold"]
    negative = fold if negative is None else _num(negative)
    return (
        f"Set to '{flag}' when the baseline {base} is below the baseline limit {lloq} and {aval} "
        f"is at least {negative} * {lloq}, or when {base} is at or above {lloq} and {aval} is at "
        f"least {fold} * {base}; missing otherwise, and when one of the three is missing."
    )


def vaccine_seroresponse_flag(block: Block) -> str:
    return (
        f"Set to '{block['flag_value']}' when {block['aval_col']} is at or above "
        f"{_num(block['threshold'])}; missing otherwise."
    )


def vaccine_aval_adis(block: Block) -> str:
    result, lloq, uloq, text = (
        block[k] for k in ("stresn_col", "lloq_col", "uloq_col", "orres_col")
    )
    low = f"{lloq} / 2" if block["lloq_rule"] == "half" else lloq
    out = f"{low} when {result} is below {lloq}; "
    if uloq:
        out += f"{uloq} when {result} is above {uloq}; "
    out += f"{result} otherwise."
    if text:
        high = uloq or (
            "the number after the first '>' or '>=' (missing when the text after it is not one number)"
        )
        out += (
            f" When {result} is missing: {low} when {text} contains '<'; else, when {text} contains "
            f"'>', {high}; else missing."
        )
    else:
        out += f" Missing when {result} is missing."
    return out + _then_rounded(block["round_digits"])


def vaccine_event_flag(block: Block) -> str:
    aval, cutoff, severity = block["aval_col"], _num(block["cutoff"]), block["severity_col"]
    values = block["severity_values"]
    values = ["Y", "MILD", "MODERATE", "SEVERE"] if values is None else values
    above, below = ("at or above", "below") if block["inclusive"] else ("above", "at or below")
    event = f"{aval} is {above} {cutoff}"
    no_event = f"{aval} is {below} {cutoff}"
    if severity is not None:
        if values:
            event += f" or {severity} is {_any_of(values)}"
        no_event += f" or {severity} is N"
    return (
        f"Set to '{block['flag_value']}' on all records of a group ({', '.join(block['by'])}) that "
        f"has at least one event: {event}. In a group with no event, '{block['no_event_value']}' on "
        f"a record where {no_event}, and missing on all other records."
    )


#: ``algorithm:`` value → the function that gives its method text.
METHOD_TEXT = {
    "adsl.age_from_dates": adsl_age_from_dates,
    "adsl.age_years": adsl_age_years,
    "metabolic.bmi_category_adult": metabolic_bmi_category_adult,
    "metabolic.body_fat_pct": metabolic_body_fat_pct,
    "metabolic.visceral_fat_flag": metabolic_visceral_fat_flag,
    "metabolic.waist_height_ratio": metabolic_waist_height_ratio,
    "metabolic.waist_hip_ratio": metabolic_waist_hip_ratio,
    "neuro.cdrsob_total": neuro_cdrsob_total,
    "neuro.centiloid": neuro_centiloid,
    "neuro.mmse_category": neuro_mmse_category,
    "neuro.moca_category": neuro_moca_category,
    "neuro.panss_total": neuro_panss_total,
    "occds.onset_recovery": occds_onset_recovery,
    "onco.aval_resp": onco_aval_resp,
    "onco.best_overall_response": onco_best_overall_response,
    "onco.confirmed_response_flag": onco_confirmed_response_flag,
    "onco.tumor_response_flag": onco_tumor_response_flag,
    "ophtha.affected_eye": ophtha_affected_eye,
    "ophtha.bcva_criterion": ophtha_bcva_criterion,
    "ophtha.etdrs_to_logmar": ophtha_etdrs_to_logmar,
    "ophtha.logmar_to_etdrs": ophtha_logmar_to_etdrs,
    "ophtha.study_eye": ophtha_study_eye,
    "peds.age_days": peds_age_days,
    "peds.age_months": peds_age_months,
    "peds.age_years": peds_age_years,
    "peds.bmi_percentile_category": peds_bmi_percentile_category,
    "peds.corrected_age": peds_corrected_age,
    "peds.prematurity_flag": peds_prematurity_flag,
    "pk.amt": pk_amt,
    "pk.anl_flag": pk_anl_flag,
    "pk.avalcat": pk_avalcat,
    "pk.blq_flag": pk_blq_flag,
    "pk.blq_impute": pk_blq_impute,
    "pk.blqfn": pk_blqfn,
    "pk.cmt": pk_cmt,
    "pk.dose_normalized": pk_dose_normalized,
    "pk.evid": pk_evid,
    "pk.log_conc": pk_log_conc,
    "pk.mdv": pk_mdv,
    "pk.mrrlt": pk_mrrlt,
    "pk.nominal_time": pk_nominal_time,
    "pk.predose_flag": pk_predose_flag,
    "tte.aval": tte_aval,
    "vaccine.aval_adis": vaccine_aval_adis,
    "vaccine.event_flag": vaccine_event_flag,
    "vaccine.fever_flag": vaccine_fever_flag,
    "vaccine.seroconversion_flag": vaccine_seroconversion_flag,
    "vaccine.seroresponse_flag": vaccine_seroresponse_flag,
}
