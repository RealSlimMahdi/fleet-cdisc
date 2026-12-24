# Fleet checks one-to-one pairs inside CORE, and leaves calculations out

ADR 0084 left many one-to-one rules open, because CORE counts a null as a value. Example: AVALC is `20` on one record and null on the next, both with AVAL 20. The ADaMIG allows this, but CORE reports two values.

## The decision

- **Fleet writes a one-to-one check in a form that leaves the null out.** The rule file keeps the CORE operator. Fleet changes it when it sees the data.
    - Numeric variable: the minimum and the maximum of the group are different.
    - Character variable: the group and the pair have a different record count. A group with a blank is not judged.
- **A null date goes to CORE as an empty text.** One null date stops `min` and `max` for every numeric variable of the dataset.
- **A check against another dataset runs only when that dataset is in the run.** Example: TRTP must be a value of TRT01P, TRT02P or another treatment variable of ADSL. `fleet validate data/adam` checks it. `adlb.adam.validate("ADLB")` has no ADSL, so it does not.
- **A codelist is checked only when CDISC allows no new term in it**, for example DATEFL (Y, M, D). The terms are those of every version since 2014.
- **Calculations stay out**, for example CHG = AVAL - BASE. CORE cannot calculate. The same holds for ADSL against DM, because CORE runs one standard at a time. Both stay `not_implemented`. If Fleet checks them later, it compares at the decimals of the stored value.
- **MedDRA and WHODrug stay out.** They need licensed files.

## Considered options

- **Calculate in Polars, next to CORE.** Rejected by Mahdi: two engines would then decide what a finding is.
- **Report a null as a second value.** Rejected: it reports correct ADaM data.
- **Judge a character group without its blank records.** Not possible: CORE cannot leave a blank out of a count.

## Consequences

- A wrong pair can stay hidden when its group has a blank. Example: AVISIT is `Day 1` and `Week 1` for AVISITN 1, and a third record has AVISIT null.
- TRTP is compared with the treatments of all subjects, not of the subject alone.
- Two statuses say more now. `in_fleet`: `DatasetChecker.check()` does it with the define.yaml. `not_checkable`: the data cannot show it, for example that ADT was imputed.
- Every open row in the register has its own reason.
