# NaN is read as missing in each BDS verb

**Status: accepted.** ADR-0082 applies this rule to the verbs of the sub-namespaces.


The QC report of 9 November 2026 (BDS-F07) found that a Polars float column has two empty values. `null` is the missing value, as the SAS `.`. `NaN` ("not a number") is a float value: it comes from a CSV file with the text "NaN", from numpy data, or from 0/0. Polars orders NaN above each number, so `NaN > 100` is true. `nrind` and `atoxgr` already read NaN as missing. `baseline`, `chg`, `pchg`, `criterion`, `flag` and `derive_locf_records` did not: a NaN baseline gave CRIT1FL "Y", `flag_last(where=AVAL > 100)` took the NaN record, and LOCF did not impute it. ADaMIG has one missing value for a numeric variable, SAS has one, and R `is.na()` is true for NaN. ADR-0033 says that a criterion on a missing value is missing.

## The decision

- **A verb that reads the value itself reads NaN as null.** `baseline` (BASE), `chg`, `pchg`, `derive_summary_records` (each statistic) and `derive_locf_records` (the record is imputed, and its NaN is written as null). The result is null, never NaN.
- **A verb that takes a condition from the programmer stops on NaN.** `flag` (`where=`, an expression `criteria=` and the landmark `condition=`) and `criterion` cannot rewrite the condition. They count the records where the condition is true and a float column that it reads holds NaN, and stop with a `DerivationError` that names the columns, the counts and the fix (`pl.col('AVAL').fill_nan(None)`). A condition that handles NaN itself (`pl.col('AVAL').is_not_nan() & (pl.col('AVAL') > 100)`, or `pl.col('AVAL').fill_nan(None) > 100`) is not true on these records and runs. `criterion` also stops when the condition is false on such a record: false gives CRITyFL "N", and a criterion on a missing value is missing (ADR-0033), so there only `fill_nan(None)` is right.

## Considered options

- **Rewrite the condition with `fill_nan(None)` on each column.** Rejected: a condition can read a column through a function, a cast or a window, and a silent rewrite of the programmer's code is hard to review.
- **Warn and keep the Polars result.** Rejected: the result is wrong ("increase from baseline" with no baseline), and a warning in a long log is lost.

## Consequences

- `flag(where=)`, an expression `flag(criteria=)`, `flag(condition=)` and `criterion` read the float columns of the condition, and the condition itself, when the verb is called. This costs one scan of those columns on a large lazy frame, as `baseline` and `qtc` already do.
- A stored NaN in BASE, CHG, PCHG or in the AVAL of a LOCF record becomes null.
