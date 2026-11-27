# Body fat uses the child equation up to fifteen years

The QC report of 9 November 2026 (TA-F07) found that `metabolic.body_fat_pct` applied the adult Deurenberg equation at every age. The cited paper (Deurenberg, Weststrate and Seidell, Br J Nutr 1991;65:105-114) gives two equations, and its abstract says that for children aged 15 years and younger the relationship differs. A girl of 10 years with BMI 18.5 got 19.1 % in place of 22.3 %. The docstring also said that admiralmetabolic ships the same rule, but admiralmetabolic exports only `derive_param_waisthgt` and `derive_param_waisthip`. We decided to take the recommended option of the report (27 November 2026).

## The decision

- **An age of 15 or less takes the child equation of the same paper:** BF% = 1.51 × BMI − 0.70 × age − 3.6 × sex + 1.4. An age above 15 keeps the adult equation: BF% = 1.20 × BMI + 0.23 × age − 10.8 × sex − 5.4.
- **The age is in completed years.** A decimal age of 15.5 takes the adult equation.
- **The sentence on admiralmetabolic is removed** from `References:`.

## Considered options

- **Null for an age of 15 or less.** Rejected: the paper gives a valid equation for children, so a null value loses data that the source supports.
- **Keep the adult equation and state it.** Rejected: the value of each subject aged 15 or less is 3 to 6 points too low, with no message.

## Consequences

- BFPCT of each subject aged 15 years or less changes.
- A study that has no child keeps the same values.
