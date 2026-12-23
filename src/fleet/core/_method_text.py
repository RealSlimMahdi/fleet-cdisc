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


#: A rule that selects no record, as the verb applies it.
_ALL_NULL = "Null for all records."
_NO_BLQ = "No record is treated as below the limit of quantification."


def _per(by: Any) -> str:
    return ", ".join(by or ["USUBJID"])


# ── adsl ─────────────────────────────────────────────────────────────


def _age(birth: str, reference: str, block: Block) -> str:
    if block["unit"] == "decimal":
        return (
            f"Age in years: days from {birth} to {reference} divided by 365.25"
            f"{_rounded(block['round_digits'])}."
        )
    return f"Age in completed years from {birth} to {reference}."


def adsl_age_from_dates(block: Block) -> str:
    return _age(block["birth_date"], block["reference_date"], block)


def adsl_age_years(block: Block) -> str:
    return (
        f"{block['age_col']} converted to years with the unit in {block['age_unit_col']} "
        "(1 year = 12 months, 365.25/7 weeks, 365.25 days or 8766 hours)"
        f"{_rounded(block['round_digits'])}; null when the unit is missing or is not one of these."
    )


# ── metabolic ────────────────────────────────────────────────────────


def _ratio(top: str, bottom: str, digits: int | None) -> str:
    return (
        f"{top} divided by {bottom}{_rounded(digits)}; null when {bottom} is 0 or the ratio "
        "is above 2 (the two columns are not in one unit)."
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
        f"{_rounded(block['round_digits'])}; null for another {sex}."
    )


def metabolic_visceral_fat_flag(block: Block) -> str:
    waist, sex = block["waist_col"], block["sex_col"]
    return (
        f"Set to '{block['flag_value']}' when {waist} is at or above "
        f"{_num(block['male_threshold'])} cm ({sex} = {block['sex_male_value']}) or "
        f"{_num(block['female_threshold'])} cm ({sex} = {block['sex_female_value']}); null "
        f"otherwise, for another {sex}, and when {waist} is missing or outside 50 to 250 cm."
    )


def metabolic_bmi_category_adult(block: Block) -> str:
    bmi, labels = block["bmi_col"], block["labels"]
    if labels is None:
        return (
            f"WHO adult class of {bmi}: Underweight (below 18.5), Normal weight (18.5 to below "
            "25), Overweight (25 to below 30), Obese (30 or more); null when missing."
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
    return f"Class of {bmi}: {', '.join(classes)}; null when missing or in no class."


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
        f"{_rounded(block['round_digits'])}; null when {suvr} is missing, 0 or below."
    )


def neuro_mmse_category(block: Block) -> str:
    normal, mild, moderate = (
        block[f"{level}_threshold"] for level in ("normal", "mild", "moderate")
    )
    return (
        f"MMSE severity from {block['score_col']}: Normal ({normal} to 30), Mild ({mild} to "
        f"below {normal}), Moderate ({moderate} to below {mild}), Severe (0 to below "
        f"{moderate}); null when missing or outside 0 to 30."
    )


def neuro_moca_category(block: Block) -> str:
    normal, mci = block["normal_threshold"], block["mci_threshold"]
    return (
        f"MoCA category from {block['score_col']}: Normal ({normal} to 30), MCI ({mci} to "
        f"below {normal}), Impaired (0 to below {mci}); null when missing or outside 0 to 30."
    )


def neuro_cdrsob_total(block: Block) -> str:
    return (
        f"CDR Sum of Boxes: {' + '.join(block['domain_cols'])}"
        f"{_rounded(block['round_digits'])}; null when a box score is missing."
    )


def neuro_panss_total(block: Block) -> str:
    return (
        f"PANSS total: {block['positive_col']} + {block['negative_col']} + "
        f"{block['general_col']}; null when a subscale is missing."
    )


# ── occds ────────────────────────────────────────────────────────────


def occds_onset_recovery(block: Block) -> str:
    return (
        f"Set to 'Y' when {block['start_date']} is on or after {block['ref_date']} and "
        f"{block['end_date']} is not missing; null otherwise."
    )


# ── onco ─────────────────────────────────────────────────────────────


def onco_aval_resp(block: Block) -> str:
    return (
        f"Numeric code of {block['source']}: CR = 1, PR = 2, SD = 3, NON-CR/NON-PD = 4, PD = 5, "
        "NE = 6, MISSING = 7; null when missing, ND or UNK."
    )


def onco_tumor_response_flag(block: Block) -> str:
    responses = ["CR", "PR"] if block["responses"] is None else block["responses"]
    if not responses:
        return _ALL_NULL
    return (
        f"Set to '{block['flag_value']}' when {block['source']} is {_any_of(responses)}; "
        "null otherwise."
    )


def onco_best_overall_response(block: Block) -> str:
    text = (
        f"Most favorable {block['source']} per {_per(block['by'])}, in the order CR, PR, SD, "
        "NON-CR/NON-PD, PD, NE, MISSING, over all records of the group"
    )
    if block["min_sd_days"]:
        text += (
            f"; SD or NON-CR/NON-PD counts as NE when {block['date_col']} is before "
            f"{block['reference_date']} + {block['min_sd_days']} days or a date is missing"
        )
    return text + "; MISSING when the group has no known response."


def onco_confirmed_response_flag(block: Block) -> str:
    responses = block["responses"] or ["CR", "PR"]
    max_ne, max_sd = block["max_nr_ne"], block["max_nr_sd"]
    how = []
    between = []
    ne = "NE" if max_ne is None else f"at most {max_ne} NE"
    if "CR" in responses:
        how.append("a CR by a later CR")
        between.append(f"for a CR, only CR and {ne}")
    if "PR" in responses:
        how.append("a PR by a later CR or PR")
        sd = "" if max_sd == 0 else (", SD" if max_sd is None else f", at most {max_sd} SD")
        between.append(f"for a PR, only CR, PR{sd} and {ne}, with each PR dated before each CR")
    return (
        f"Set to '{block['flag_value']}' on a {_any_of(responses)} record of {block['source']} "
        f"that is confirmed per {_per(block['by'])}: {', '.join(how)}, at least "
        f"{block['confirmation_days']} days later by {block['date_col']}. Later assessments, "
        f"up to the date of the first confirming one: {'; '.join(between)}. Assessments with no "
        "date, and those after the first PD, are not used. "
        "Null otherwise."
    )


# ── ophtha ───────────────────────────────────────────────────────────


def ophtha_etdrs_to_logmar(block: Block) -> str:
    return f"logMAR value: 1.7 - 0.02 * {block['source']}{_rounded(block['round_digits'])}."


def ophtha_logmar_to_etdrs(block: Block) -> str:
    return f"ETDRS letter score: 85 - 50 * {block['source']}{_rounded(block['round_digits'])}."


def ophtha_study_eye(block: Block) -> str:
    return (
        f"LEFT when {block['source']} is OS, RIGHT when it is OD, BILATERAL when it is OU; "
        "null otherwise."
    )


def ophtha_affected_eye(block: Block) -> str:
    lat, eye = block["lat_col"], block["study_eye_col"]
    return (
        f"For {block['loc_col']} = {_any_of(block['loc_values'] or ['EYE'])}: 'Both Eyes' when "
        f"{lat} is BILATERAL; 'Study Eye' when {lat} is equal to {eye} or {eye} is BILATERAL; "
        f"'Fellow Eye' when {lat} is the other eye. Null for another location, or when {lat} "
        f"or {eye} is not LEFT, RIGHT or BILATERAL."
    )


_DIRECTIONS = {"ge": "at or above", "gt": "above", "le": "at or below", "lt": "below"}


def ophtha_bcva_criterion(block: Block) -> str:
    direction = str(block["direction"]).lower()
    return (
        f"Set to '{block['flag_value']}' when {block['value_col']} is "
        f"{_DIRECTIONS.get(direction, direction)} {_num(block['threshold'])}; null otherwise."
    )


# ── peds ─────────────────────────────────────────────────────────────


def peds_age_days(block: Block) -> str:
    return f"Age in days: {block['analysis_date']} minus {block['birth_date']}."


def peds_age_months(block: Block) -> str:
    return (
        f"Age in completed calendar months from {block['birth_date']} to {block['analysis_date']}."
    )


def peds_age_years(block: Block) -> str:
    return _age(block["birth_date"], block["analysis_date"], block)


def peds_corrected_age(block: Block) -> str:
    days, weeks, term = block["age_days_col"], block["gestational_weeks_col"], block["term_weeks"]
    text = (
        f"Corrected age in years: ({days} - 7 * ({term} - {weeks})) / 365.25"
        f"{_rounded(block['round_digits'])}. No correction ({days} / 365.25) when {weeks} is "
        f"{term} or more"
    )
    limit = block["max_age_years"]
    if limit is None:
        return text + f". Null when {weeks} is missing or outside 20 to 45."
    return text + (
        f", or when the age is above {_count(limit, 'year')}. Null when {weeks} is missing or "
        f"outside 20 to 45 and the age is not above {_count(limit, 'year')}."
    )


def peds_prematurity_flag(block: Block) -> str:
    weeks = block["gestational_weeks_col"]
    return (
        f"Set to '{block['flag_value']}' when {weeks} is below {block['threshold']} weeks; null "
        f"otherwise, and when {weeks} is missing or outside 20 to 45."
    )


_GROWTH_CLASSES = {
    "CDC2000": (
        "CDC 2000 growth charts, ages 24 to below 240 months, table row of the completed "
        "month: Underweight (below the 5th percentile), Healthy weight (5th to below 85th), "
        "Overweight (85th to below 95th), Obesity (95th or above)"
    ),
    "WHO2007": (
        "WHO 2007 growth reference, ages 61 to 228 months, z-score from L, M and S "
        "interpolated by month and rounded to 2 decimals: Severe thinness (below -3), "
        "Thinness (-3 to below -2), Normal (-2 to 1), Overweight (above 1 to 2), Obesity "
        "(above 2)"
    ),
}


def peds_bmi_percentile_category(block: Block) -> str:
    sex = block["sex_col"]
    return (
        f"BMI-for-age class from {block['bmi_col']}, {block['age_months_col']} and {sex} "
        f"({block['sex_male_value']} is male, {block['sex_female_value']} is female) by the "
        f"{_GROWTH_CLASSES[block['reference']]}; null when a value is missing or outside the "
        "reference."
    )


# ── pk ───────────────────────────────────────────────────────────────


def _blq(block: Block) -> str:
    """The condition for a BLQ record (ADR-0015); empty when the block reads no BLQ rule."""
    from fleet.adam.pk_namespace import BLQ_TEXT

    conc, lloq, text = block["conc_col"], block["lloq_col"], block["text_col"]
    parts = []
    if block["numeric_below_lloq"] and lloq is not None:
        parts.append(f"{conc} is below {lloq}")
    if text is not None:
        rule = (
            "starts with '<' or is BLQ, BQL, BLOQ or LLOQ"
            if block["blq_text"] == BLQ_TEXT
            else f"matches the pattern {block['blq_text']}"
        )
        parts.append(f"{conc} is missing and {text} {rule}")
    return ", or ".join(parts)


def pk_blq_flag(block: Block) -> str:
    blq = _blq(block)
    return f"Set to 'Y' when {blq}; null otherwise." if blq else f"{_ALL_NULL} {_NO_BLQ}"


def pk_blqfn(block: Block) -> str:
    blq = _blq(block)
    return f"1 when {blq}; 0 otherwise." if blq else f"0 for all records. {_NO_BLQ}"


def pk_blq_impute(block: Block) -> str:
    conc, lloq = block["conc_col"], block["lloq_col"]
    value = {
        "half_lloq": f"{lloq} / 2",
        "zero": "0",
        "lloq": lloq,
        "missing": "null",
    }.get(block["method"], block["method"])
    blq = _blq(block)
    return f"{value} when {blq}; {conc} otherwise." if blq else f"Value of {conc}. {_NO_BLQ}"


def pk_avalcat(block: Block) -> str:
    conc, text, digits = block["conc_col"], block["text_col"], block["digits"]
    rounded = "" if digits is None else f" rounded to {_count(digits, 'significant digit')}"
    fallback = "" if text is None else f", or {text} when {conc} is not a number"
    shown = f"{conc} as text{rounded}{fallback}."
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
        f"{_count(block['window_hrs'], 'hour')} before 0; null otherwise."
    )


def pk_dose_normalized(block: Block) -> str:
    dose = block["dose_col"]
    return f"{block['conc_col']} divided by {dose}; null when {dose} is missing or 0."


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
        "null otherwise."
    )


def pk_cmt(block: Block) -> str:
    return (
        f"Compartment number: {block['dose_cmt']} on dose records ({block['evid_col']} 1 or 4), "
        f"{block['conc_cmt']} on observation records ({block['evid_col']} 0); null otherwise."
    )


def pk_mrrlt(block: Block) -> str:
    time = block["arrlt_col"]
    return f"{time}, with a value below 0 set to 0."


def pk_log_conc(block: Block) -> str:
    name = {"e": "Natural logarithm", "2": "Base 2 logarithm", "10": "Base 10 logarithm"}
    conc = block["conc_col"]
    return (
        f"{name.get(block['base'], 'Logarithm')} of {conc}; null when {conc} is missing, "
        "0 or below."
    )


def pk_anl_flag(block: Block) -> str:
    if block["exclude_dtype"]:
        return f"Set to 'Y' when {block['dtype_col']} is missing; null otherwise."
    return "Set to 'Y' for all records."


# ── tte ──────────────────────────────────────────────────────────────

_DAYS_PER_UNIT = {"weeks": "7", "months": "30.4375", "years": "365.25"}


def tte_aval(block: Block) -> str:
    unit = block["unit"]
    days = "ADT - STARTDT" + (" + 1 day" if block["add_one"] else "")
    divided = f"({days}) / {_DAYS_PER_UNIT[unit]}" if unit in _DAYS_PER_UNIT else days
    text = f"Time to event or censoring in {unit}: {divided}"
    if block["add_one"]:
        text += "; the day is not added when ADT is before STARTDT"
    return text + ". The date part of ADTM and of STARTDTM is used when present."


# ── vaccine ──────────────────────────────────────────────────────────


def vaccine_fever_flag(block: Block) -> str:
    temp = block["temp_col"]
    return (
        f"Set to '{block['flag_value']}' when {temp} is "
        f"{'at or above' if block['inclusive'] else 'above'} {_num(block['threshold'])} °C; null "
        f"otherwise, and when {temp} is missing or outside 25 to 45 °C."
    )


def vaccine_seroconversion_flag(block: Block) -> str:
    aval, base, lloq = block["aval_col"], block["base_col"], block["lloq_col"]
    fold = _num(block["fold_rise"])
    if lloq is None:
        return (
            f"Set to '{block['flag_value']}' when {aval} / {base} is {fold} or more; null "
            f"otherwise, and when {base} is missing or 0."
        )
    negative = block["seronegative_fold"]
    negative = fold if negative is None else _num(negative)
    return (
        f"Set to '{block['flag_value']}' when {base} is below {lloq} and {aval} is at least "
        f"{negative} * {lloq}, or when {base} is at or above {lloq} and {aval} is at least "
        f"{fold} * {base}; null otherwise, and when one of the three is missing."
    )


def vaccine_seroresponse_flag(block: Block) -> str:
    return (
        f"Set to '{block['flag_value']}' when {block['aval_col']} is at or above "
        f"{_num(block['threshold'])}; null otherwise."
    )


def vaccine_aval_adis(block: Block) -> str:
    result, lloq, uloq, text = (
        block[k] for k in ("stresn_col", "lloq_col", "uloq_col", "orres_col")
    )
    low = f"{lloq} / 2" if block["lloq_rule"] == "half" else lloq
    out = f"{result}, or {low} when it is below {lloq}"
    if uloq:
        out += f", or {uloq} when it is above {uloq}"
    if text:
        high = uloq or "the number after '>'"
        out += (
            f". When {result} is missing: {low} when {text} contains '<', else {high} when "
            f"{text} contains '>', else null"
        )
    else:
        out += f"; null when {result} is missing"
    return out + f"{_rounded(block['round_digits'])}."


def vaccine_event_flag(block: Block) -> str:
    aval, cutoff, severity = block["aval_col"], _num(block["cutoff"]), block["severity_col"]
    values = block["severity_values"]
    values = ["Y", "MILD", "MODERATE", "SEVERE"] if values is None else values
    event = f"{aval} above {cutoff}"
    no_event = f"{aval} is not above {cutoff}"
    if severity is not None:
        if values:
            event += f" or {severity} = {_any_of(values)}"
        no_event += f" or {severity} is N"
    return (
        f"Set to '{block['flag_value']}' on all records of a group ({', '.join(block['by'])}) "
        f"with at least one event ({event}). Else '{block['no_event_value']}' on a record where "
        f"{no_event}, and null on a record that cannot be assessed."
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
