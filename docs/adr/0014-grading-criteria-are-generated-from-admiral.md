# Grading criteria are generated from admiral, with their provenance

The alpha audit of 2 November 2026 (package D) found that the bundled CTCAE and DAIDS criteria gave wrong grades with no message: a null BNRIND gave grade 0 for ALT at 22 x ULN, a unit in lower case gave null, a term with several subgroups or units took the cut-offs of the last entry, CTCAE v5 INR had no absolute cut-offs, and v4 Hemoglobin increased raised an error. Only 4 of 399 entries had a test. The cause was the format: grade-level rules, written by hand, that could not state an AND, a null arm or an addition. We decided that the criteria files are generated from the admiral metadata by a kept script, keep the admiral text of each term, and are tested against a frozen admiral grid.

## The decision

- **One source, generated** (Mahdi, Q2 A). `scripts/regen_grading_criteria.R` parses each admiral `GRADE_CRITERIA_CODE` and `FILTER` with R's own parser and writes them as expression trees (schema version 2). Each term is the ordered arms of the R `case_when`: the first arm that holds gives the grade, a null condition counts as false, and no arm gives null. Nobody edits the JSON by hand; a Fleet rule that must differ from admiral goes in the script's `OVERRIDES`, with its reason.
- **Provenance in the file.** Each file names the admiral version, the dataset and the generator. Each term keeps the admiral GRADE_1 to GRADE_5 text, COMMENT and the R code, so a reviewer compares an arm with its source without R.
- **admiral rules for the dataset.** The term and the unit match without case. Of a term's entries, the first population filter that holds is used (a null filter gives a null grade), then the entry of the row's unit. A row with another unit, a null unit or no entry gets null, and every row stays in its order (admiral drops a row whose filter is NA; Fleet keeps it with null). With several units for a term, `unit_var=` is required.
- **INR takes the worst case** (Mahdi, Q1 A). CTCAE v5 and v6 INR increased apply the absolute cut-offs and the baseline multiples, and the higher grade wins, as the admiral COMMENT says ("assume on anticoagulation"). A SAP with another rule uses a custom criteria file.
- **`signif_dig` defaults to 15**, as admiral `signif_digits`.
- **Fleet follows the CTCAE text where admiral differs** (QC report of 9 November 2026; Mahdi, Q1, 10 and 27 November 2026). admiral is the QC reference, not the target. Each rule is one `OVERRIDES` entry of the script, and its rows are in the accepted-differences list (`ACCEPTED`) of the admiral grid test:
  - **BDS-F03, abnormal baseline and no BASE.** CTCAE v5.0, Alanine aminotransferase increased: "Grade 1: >ULN - 3.0 x ULN if baseline was normal; 1.5 - 3.0 x baseline if baseline was abnormal". The same structure holds for AST, ALP, GGT and blood bilirubin, in v5.0 and v6.0. With BNRIND abnormal and BASE missing the grade cannot be derived, so it is null (admiral: "0"), and `atoxgr` warns once with the count. CTCAE has no rule for a missing baseline, so `atoxgr(missing_base="uln")` grades these rows against ULN for a study whose SAP states it. Scope: `ctcae_v5`, `ctcae_v5_uscv`, `ctcae_v6`, `ctcae_v6_uscv`; v6.0 Alkaline phosphatase increased has no BNRIND rule and admiral already gives NA. That term reads the baseline value only (grade 1: ">Baseline and ULN"), so `missing_base="uln"` has no ULN rule to apply: a record with no BASE and a null grade gets its own warning with the count (Mahdi, 29 November 2026).
  - **BDS-F08, triglycerides at the lower limit.** CTCAE v5.0, Hypertriglyceridemia: "Grade 1: 150 mg/dL - 300 mg/dL; 1.71 mmol/L - 3.42 mmol/L". The lower limit has no ">" sign, so 150 mg/dL (1.71 mmol/L) is grade 1 (admiral: `AVAL > 150`). CTCAE v4.03 and v6.0 have the same words, so the rule applies to the six CTCAE files.
  - **BDS-F10, GGT at 2.0 x baseline.** CTCAE v5.0, GGT increased: "Grade 1: >ULN - 2.5 x ULN if baseline was normal; 2.0 - 2.5 x baseline if baseline was abnormal", the same words as Alkaline phosphatase increased, where admiral uses `>=`. So exactly 2.0 x baseline is grade 1 (admiral: `AVAL > 2 * BASE`). v5.0 only: v6.0 has no 2.0 x baseline rule.
  - **BDS-F11, the indicator values match without case**, as the term and the unit: BNRIND "High" is abnormal, as "HIGH". admiral matches with case, but there `high_indicator` is a required argument; Fleet has a default, so the programmer does not look at the values. This is in the compiler, not in `OVERRIDES`.
- **The old format is dropped** (Mahdi, Q3 A). A file without `schema_version` stops with a message that says how to rewrite it. Fleet has no release yet.
- **The oracle is a frozen admiral grid.** `scripts/regen_admiral_grading_grid.R` grades 34,146 seeded rows (every entry, every cut-off, BNRIND, SEX, age band and unit spelling) with admiral 1.4.1 into `tests/fixtures/goldens/grading/admiral_grid.parquet`. CI compares Fleet with it and needs no R.

## Considered options

- **Keep the grade-level format and correct the known terms by hand** (Q2 B). Rejected: the other entries stay hand-made, and the next admiral change is found only by chance.
- **Store the admiral R code and translate it at load.** Rejected: Fleet would need an R parser at run time. R's own parser, run once by the script, is exact.
- **Convert old-format files at load** (Q3 B). Rejected: that format cannot state AND or null arms, so a converted file can still grade wrongly.

## Consequences

- Grades change for null BNRIND, unit case, DAIDS subgroups, multi-unit terms, CTCAE v5/v6 INR and the terms the old files had wrong.
- A custom criteria file must be rewritten in schema version 2.
- Updating to a new admiral version is: run the two scripts, read the JSON diff with its `source` text, run the tests. An override checks the arm it changes and stops the script when admiral moves it.
- A QC program with admiral differs on the rows of `ACCEPTED`. A study that keeps admiral on them uses a custom criteria file.
