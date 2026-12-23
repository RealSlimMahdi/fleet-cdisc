# Pediatric age is completed calendar months, and corrected only up to three years

**Status: partly superseded by ADR-0082.** `corrected_age` now corrects a child born before 37 weeks only; `preterm_weeks=40` gives the rule of this ADR. The rest stands.


The QC report of 9 November 2026 found two problems in `peds`. `age_months` gave floor(days / 30.4375), so a child born on 2021-03-01 was 23 months old on 2023-03-01, the second birthday, while `age_years` gave 2 (TA-F03). The CDC 2000 table starts at 24 months, so the child got no BMI class. `corrected_age` subtracted the weeks born before term at every age, so a child of 3.3 years born at 30 weeks was 3.09 years old (TA-F14). We decided to follow the proposed solutions of the report (27 November 2026).

## The decision

- **`age_months` gives completed calendar months.** The month difference, minus 1 when the day of the month of birth is not yet reached. This is the rule of `age_years` (ADR-0025) for months, SAS `INTCK('MONTH', BRTHDT, ADT, 'C')` and admiral `compute_duration(type = "interval")`. A child born on the 31st completes a month on the 1st of the next month when the month is short.
- **`corrected_age` corrects up to 3 years by default.** A new argument `max_age_years=3` gives the chronological age with no correction above it. `None` corrects at all ages. The American Academy of Pediatrics (Age terminology during the perinatal period, Pediatrics 2004;114:1362-1364) uses corrected age for children up to 3 years of age who were born preterm. A corrected age before the term date is negative, and stays so.

## Considered options

- **Keep the mean month of 30.4375 days (admiral `type = "duration"`).** Rejected: the child is one month too young on some birthdays, and the CDC row is "the row of the completed month" (ADR-0026).
- **An argument `unit="calendar"` that keeps the mean month as the default.** Rejected: the default would still be wrong on a birthday.
- **No age limit for the correction.** Rejected: an older preterm child gets an age that is some weeks too low and can fall into a lower age group.

## Consequences

- AGEMOS can be one month higher than before on some dates. It differs from admiral with the default `type = "duration"` and agrees with `type = "interval"` and SAS.
- CORAGE of each preterm child above 3 years is now the chronological age. A SAP that corrects up to 2 years, or with no limit, gives `max_age_years=`.
