# Four clinical rules after the FDA review of the method texts

A review of the 48 method texts of PR 250, done as a reviewer of an FDA submission reads them, asked if four of the rules were right. In each case the text said what the verb did, and the rule was the problem. Mahdi decided on 23 December 2026. The same review found that 18 verbs read a NaN as a number.

## The decision

- **`peds.corrected_age` corrects only a preterm child.** New keyword `preterm_weeks=37` (WHO: preterm is before 37 completed weeks). A child born at 38 weeks keeps the chronological age. Before, each birth before `term_weeks=40` was corrected: at day 100 this child was 0.24 years old and not 0.27. `term_weeks` stays the date from which the correction is counted. A SAP that corrects each birth before the due date gives `preterm_weeks=40`.
- **`vaccine.event_flag` counts the limit.** New keyword `inclusive=True`, as `fever_flag`. The FDA 2007 toxicity grading scale starts grade 1 erythema and swelling at 2.5 cm, so with `cutoff=2.5` a redness of 2.5 cm is an event. admiralvaccine has `AVAL > cutoff`: `inclusive=False` gives that rule. `cutoff=0` with `inclusive=True` raises, because a measurement of 0 would be an event.
- **`onco.best_overall_response` stops at the first PD.** New keyword `stop_at_pd=True`. RECIST 1.1 section 4.4: the best response is the best one up to progression. PD and then PR gives PD. An assessment on the date of the first PD is read, as in `filter_pd`. In a group with a dated PD, an assessment with no date is not read, and the verb warns. `date_col` is now always read, unless `stop_at_pd=False`.
- **`occds.onset_recovery` reads the outcome and not the end date.** An AE that ended with the death of the subject has an end date and is not recovered. `end_date` goes. `outcome_col` and `sequelae_recovered` are required.

| AEOUT (CDISC CT C66768) | Flag |
| --- | --- |
| RECOVERED/RESOLVED | Y |
| RECOVERED/RESOLVED WITH SEQUELAE | Y with `sequelae_recovered=True`, N with `False` |
| RECOVERING/RESOLVING, NOT RECOVERED/NOT RESOLVED, FATAL | N |
| UNKNOWN, or missing | missing |

`sequelae_recovered` has no default, as `lloq_col` of `seroconversion_flag` (ADR-0027): the endpoint definition decides, so the call must say it. A text that is not in the codelist raises. An event that started before the reference date stays missing.

- **Each sub-namespace verb reads NaN as missing.** ADR-0064 decided this for the BDS verbs. `NaN >= 40` is true in Polars, so a missing titre got `seroresponse_flag` Y, and one NaN size gave `event_flag` Y to the whole group. `test_a_nan_is_read_as_a_missing_value` checks each number column of each verb. `pk.anl_flag` reads a blank DTYPE as missing, as SAS.

## What this changes in older decisions

- **ADR-0031** rejected a cut at the first PD by default, because a SAP can count a later response, and left it to `filter_pd`. That option is now the default. The reason of ADR-0031 is kept by `stop_at_pd=False`.
- **ADR-0027** had `event_flag` follow admiralvaccine with AVAL > cutoff.
- **ADR-0074** corrected each child up to 3 years born before 40 weeks.

## Considered options

- **Say it in the documentation only.** Rejected: a response after PD gives a wrong BOR, and a programmer who does not read the note gets it with no message.
- **A default for `sequelae_recovered`.** Rejected: both answers are in use, and a default hides the choice from QC.
- **Keep `end_date` as a second condition.** Rejected: AEOUT is the collected answer. A resolved event with a missing end date is a data query, not an unresolved event.
- **`preterm_weeks` with no default.** Rejected: 37 weeks is the definition of the WHO, and `prematurity_flag` has it too.

## Consequences

- Data can change with the same call: `corrected_age` for births at 37 to 39 weeks, `event_flag` on a value equal to the cutoff, and BOR for a group with a response after PD.
- Each `onset_recovery` call stops with a `TypeError` until the programmer gives the outcome. The flag now holds N, so a count of Y does not change its meaning, but a count of not missing does.
- `best_overall_response` does not remove assessments after new anti-cancer therapy. The programmer filters them first, as before.
- Five questions of the review are open, because the SAP answers them: SD or NE between two responses, the MCI label of the MoCA, the site of the temperature, the assay of the seroconversion rule, and an MDV with one check.
