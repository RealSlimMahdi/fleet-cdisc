# BDS defaults for a missing value follow admiral

The QC report of 9 November 2026 (part 3, ADaM BDS) found three verbs whose result for a missing value was not stated and differed from admiral. `baseline` grouped by USUBJID and PARAMCD only, so a PERIOD 2 record with no PERIOD 2 baseline took the PERIOD 1 baseline (BDS-F04). `on_treatment` gave a null ONTRTFL to a record with no ADT (BDS-F06). `shift` gave a null SHIFT1 when one category was missing (BDS-F14). The three questions were not asked in section 8 of the report. Mahdi was not available, so the recommendation of each finding was taken on 27 November 2026, as for the questions of section 11. Each one can still change before the merge.

## The decision

- **`baseline` adds BASETYPE to the default group** when the column is in the dataset (BDS-F04). ADaMIG 1.3, section 3.3.4: BASE is the baseline value of the record within its BASETYPE. The admiral templates give `by_vars = exprs(STUDYID, USUBJID, PARAMCD, BASETYPE)`. A `by=` in the call is used as given.
- **`on_treatment` gives Y to a record with no ADT and a treatment start** (BDS-F06), as the first rule of admiral `derive_var_ontrtfl`: a record with no date cannot be shown to be off treatment. `missing_adt="null"` gives the previous result.
- **`shift` reads a missing category as `"NULL"`** (BDS-F14), as admiral `derive_var_shift(missing_value = "NULL")`, so the record stays in a shift table: `"NULL to LOW"`. `missing_value=None` gives the previous null shift.

## Considered options

- **Keep the previous results and only state them in the docstrings.** Rejected: a QC compare against admiral then shows a difference on each such record, and for `baseline` the value is wrong by ADaMIG.
- **SAS `CATX(" to ", BNRIND, ANRIND)` for `shift`.** Rejected: it drops the missing part, so `"LOW"` cannot be told apart from a complete shift.

## Consequences

- A dataset with BASETYPE and one baseline for all types must now give `by=["USUBJID", "PARAMCD"]`. A dataset with one baseline record for each BASETYPE, which stopped before, runs.
- `--DTC` text with a partial date reads as a null date, so `on_treatment` on `"2020-01"` gives Y by default. Impute the date first (`.date()`), or give `missing_adt="null"`.
- A record with two missing categories gets `"NULL to NULL"`.
