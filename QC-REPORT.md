# Fleet verb QC report

Date: 2026-11-09. Commit: f9d546a, branch `perf/207-flag-ranked-sort`. Polars 1.44.2.

## 1. Method

- Independent double programming of every verb, in six parts: SDTM, ADaM BDS, dates with ADSL and OCCDS, therapeutic areas, custom derivations with lineage and spec, and the TLG namespace.
- `QC-FINDINGS.md` has one section for each finding: the issue, the code today, the proposed solution and the result once corrected.
- References: SDTMIG 3.4, ADaMIG 1.3, CTCAE v5.0, the published formulas, and R run locally (admiral 1.4.1, admiralonco 1.4.1, survival 3.8.6, cards 0.8.0). The repo tests were not used as a reference.
- Each verb was run on nulls, partial dates, ties, shuffled input, dtype changes, an empty frame, a LazyFrame, and 2 to 5 million rows.
- Every finding below was reproduced by running code. The 5 blockers and 6 of the 10 high findings (H1, H3, H5, H8, H9, H10) were run a second time by the lead. The other findings were run by one reviewer only.
- The repository was not changed.

Not run as R programs, because the packages are not installed: admiralvaccine, admiralophtha, admiralneuro, admiralmetabolic. Their source was read.

## 2. Result

| Part | Blocker | High | Medium | Low |
| --- | --- | --- | --- | --- |
| Custom derivations, lineage, spec | 2 | 2 | 3 | 1 |
| SDTM | 1 | 1 | 5 | 11 |
| ADaM BDS | 0 | 3 | 5 | 8 |
| Dates, ADSL, OCCDS, merges | 1 | 2 | 5 | 9 |
| Therapeutic areas | 1 | 1 | 6 | 8 |
| Tables, listings and graphs | 0 | 1 | 7 | 14 |
| Total | 5 | 10 | 31 | 51 |

One defect is counted twice (`flag_relative`, found by two reviewers), so there are 96 distinct findings.

Tests: 5117 passed, 1 failed. The failure is the local venv (pyreadstat 1.3.3, `pyproject.toml` requires 1.3.7). Run `uv sync --extra docs --extra all --extra dev`.

## 3. Blockers

A blocker is a wrong clinical value, or a wrong traceability statement, with no error and no warning, in a plausible study.

### B1 (SDTM-F01). `assign(ct_map=)` maps nothing on a Float source

- `SEXN = 1.0, 2.0` with `ct_map={"1": "M", "2": "F"}` gives SEX `"1.0"`, `"2.0"`. An Int source maps correctly.
- A SAS numeric is read as Float, so this is the usual case for a raw numeric code. No warning without `ct=`.
- Place: `src/fleet/core/_verb_mixin.py:1105`. Same cause in `ae_aerel`, which warns.
- Fix: build the text key with `fleet.sdtm.utils.to_char`, not `cast(pl.String)`.

### B2 (DATE-F01). `occds.treatment_emergent` flags a partial start date as treatment-emergent

- AESTDTC `"2023"`, `"2023-06"`, `"2025"`, `"10JAN2024"` with TRTSDT 2024-01-10 all give TRTEMFL = "Y". No warning.
- The text has no complete date, so the verb reads it as a missing start, and a missing start is "Y" (as admiral for a missing ASTDT). admiral users impute ASTDT first.
- Place: `src/fleet/adam/occds_namespace.py:125`.
- Fix: see question Q2.

### B3 (TA-F02). `metabolic.bmi_category_adult` puts BMI 25.0 and 30.0 in the lower class

- 64 kg at 160 cm prints BMI 25.0 and gives "Normal weight". 76.8 kg at 160 cm prints 30.0 and gives "Overweight".
- The stored float is 24.999999999999996. `nrind` rounds to 15 significant digits for this reason (ADR-0025).
- Place: `src/fleet/adam/metabolic_namespace.py:312`.
- Fix: compare `round_sig_figs(15)` with the bounds.
- The same comparison fails in `ophtha.bcva_criterion` at full precision: logMAR 0.40 is stored as 64.99999999999999 letters. The default rounding hides it today.

### B4 (LIN-F01). The frozen spec gives other values when an input column is rewritten

- Chain: BASE and CHG read the input AVAL, then `derivation("AVAL", "pl.col('AVAL').round(1)")`.
- `to_spec_yaml()` gives no warning. The replay gives BASE 120.4 and CHG 10.1. The inline chain gives 120.44 and 10.02.
- The replay needs `overwrite=True` (or `fleet run --overwrite`), because AVAL is in the input. Without it `from_spec` stops.
- Cause: `_spec_order_hazards` (`_verb_mixin.py:328`) sees only a column that a verb wrote two times. An input column has no first write.
- Fix: count each input column as a first write at the start of the chain.

### B5 (LIN-F02). A frame `@derivation` with two targets cannot go through the spec

- `@derivation(targets=["SAFFL", "ITTFL"])` freezes to two `callable:` blocks. `from_spec` refuses the file ("would overwrite ITTFL").
- With `overwrite=True` the function runs two times. A function that converts WEIGHT from lb to kg gave 31.7, where the inline chain gives 69.9.
- `to_spec_yaml()` gives no warning. The pilot `CBOR` derivation has this shape.
- Fix: write the callable on the first target only, and give the other targets a spec key that names it (for example `from_callable:`). Run each frame callable one time per `from_spec`.

## 4. High

| ID | Verb | Finding | Place |
| --- | --- | --- | --- |
| H1 | `date` (SDTM, `--DTC`) | A number is accepted. SAS date 5000 becomes `"5000"`. ADR-0022 says a number raises. | `sdtm/namespace.py:284` |
| H2 | `flag_relative` | A missing `order_by` value sorts first. admiral and `flag_first` sort it last. A null-date record is "before PD". | `core/_flag_mixin.py:810` |
| H3 | `atoxgr` | A raw Polars error on a 0-row frame, or when no row has a term in the direction. ADR-0028 says all-null. | `adam/grading/_compiler.py:236` |
| H4 | `atoxgr` | CTCAE liver tests: abnormal BNRIND and missing BASE give grade 0 at any value. Equal to admiral. See Q1. | `grading/criteria/ctcae_v5.json` |
| H5 | `date(impute_time=)` | A column name that starts with "T" is read as a time literal. `impute_time="TIME"` gives null, `"XTIME"` works. | `adam/utils.py:719` |
| H6 | `first_date`, `last_date` | With a `*DTM` target, a value with no time is left out. TRTSDTM is later than TRTSDT, or null. The warning says "Pass impute=", which raises. | `adam/_mixins.py:1029` |
| H7 | `tte.param(create_datetime=True)` | An event with a time on the stop date is dropped and the subject is censored. ADR-0043 says it stays. | `adam/tte.py:90`, `:227` |
| H8 | frame `@derivation` | A change to an existing column, or a row change, leaves no lineage. The define says `Predecessor: DM.WEIGHT`, and the values differ. | `core/_verb_mixin.py:1746` |
| H10 | every TLG summary template | An analysis record with a null arm (TRTA) is left out of every column and of Total, with no warning. A fully null TRTA gives a table of zeros and a clean log. ADR-0038 warns for ADSL only. | `tlg/_ard.py:1586` |
| H9 | escape pattern | `to_frame()`, native Polars, back to `.adam`: the lineage is lost. With `predecessor="DM"`, derived BMIBL is written as `Predecessor: DM.BMIBL`. | `core/_verb_mixin.py:3247`, `docs/concepts/advanced.md` |

Detail IDs: H1 SDTM-F02, H2 BDS-F02, H3 BDS-F01, H4 BDS-F03, H5 DATE-F02, H6 DATE-F03, H7 TA-F01, H8 LIN-F03, H9 LIN-F04, H10 TLG-F01.

Fixes:

- H1: call `refuse_number` at the start of `_dtc`.
- H2: put `is_null()` before each key in the window order, as `_flag_ranked` does.
- H3: broadcast the null grade to the frame height.
- H5: test the literal with `^T\d{2}:\d{2}:\d{2}$`.
- H6: impute the time as `.date()` does, and write `*TMF`.
- H7: compare on the date part when the stop column is a Date.
- H8: compare the columns before and after a frame derivation. Record a lineage node for each changed column, and a row step for a row change.
- H10: warn with the count of records and subjects that have a null arm.
- H9: in `to_spec_yaml(predecessor=)`, give `Predecessor` only to a column that the predecessor dataset holds (take the frame, not the name). Add a warning in the doc for the escape pattern.

## 5. Medium

**SDTM**

- `visit_map(tolerance=)`: a misspelled key means no limit. A one-sided window is not documented.
- `baseline_flag`: a record with no time, or with the hour only, is read as 00:00, with no tie warning.
- `date` from a Datetime source writes `T10:30:05.000000`, and a time for a date-only value.
- `visit_map`: a pinned DM with a repeated subject takes the first RFSTDTC. `study_day` raises.

**ADaM BDS**

- `baseline`: the default `by` has no BASETYPE. A PERIOD 2 record with no baseline takes the PERIOD 1 BASE.
- `flag_extreme`: every tied record gets "Y", with no `order_by`. See Q3.
- `on_treatment`: a missing ADT gives null. The cited admiral function gives "Y".
- NaN: `baseline`, `chg`, `pchg`, `criterion` and `flag` do not read NaN as missing. `nrind` and `atoxgr` do.
- `atoxgr`, hypertriglyceridemia: exactly 150 mg/dL gives grade 0. Equal to admiral. See Q1.

**Dates, ADSL, OCCDS**

- `treatment_emergent` with date-times drops the time. An AE one hour before the first dose is flagged. admiral gives no flag.
- `date(impute="mid")` with a missing month gives 15 June. admiral gives 30 June. ADR-0045 lists it as open; the docstring does not.
- `onset_recovery`: a blank string end date counts as recovered.
- `date(time=<column>)` is slow: 188 s for 1 million rows, against 7 s when the text is joined first. Values are correct.
- `first_date` with a `*DTC` target: on a date tie the result changes with the input order.

**Therapeutic areas**

- `peds.age_months`: days / 30.4375 gives 23 months on the second birthday. The CDC class is then null.
- `vaccine.aval_adis`: `">1280"` with no ULOQ column, and `" <10"`, give null. admiralvaccine gives 1280 and LLOQ/2.
- Six verbs round by default (`logmar_to_etdrs`, `etdrs_to_logmar`, `centiloid`, two waist ratios, `body_fat_pct`). See Q4.
- `onco.aval_resp`, `tumor_response_flag`: `"PR "` gives null with no error. The other onco verbs raise.
- `metabolic.body_fat_pct`: the adult equation is applied to a child. The docstring cites an admiralmetabolic function that does not exist.
- No unit guard: 98.6 (Fahrenheit) is a fever, a waist in inches gives no flag, a gestational age in days gives no prematurity flag.

**Lineage and spec**

- `trail()` shows `(literal)` for a frame derivation, and for an expression with a selector or `pl.all()`.
- `fleet run --check` exits 0 when a variable of the define is absent from the dataset.
- `join_adsl` and `study_day` freeze to TODO stubs. `trail()` knows their origin.

**Tables, listings and graphs**

- `dtht01`: the cause-of-death percentages use the number of deaths as the denominator, under an (N=xx) header. The ARD does not hold that denominator.
- `TLGBuilder.template`: `adsl.tlg.ds.template("dmt01")` makes the disposition table, and the spec says dmt01.
- `label_col`: two PARAMCD with one PARAM label merge. The table shows only the last parameter.
- `n_pct` with continuous statistics: the percentage is values / N. 5 values of 2 subjects with N=4 print 125.0%.
- `lbt03`: a subject with a null BNRIND is dropped, with no "Missing" row and no warning.
- Listings: `Column.format` uses Python rounding (0.125 prints 0.12). Tables print 0.13 (ADR-0037).
- `adsl_group_col`: a subject whose TRTA is not its ADSL arm gives n > N (150.0%), with no message. ADR-0046 and ADR-0016 disagree on this case.

## 6. Low (51)

The main groups:

- **Raw Polars or Python errors** for a wrong argument (missing column, wrong type, key dtype mismatch), in every part. Some show internal columns such as `__pin_RFSTDTC__`. `flag_first(by="USUBJID")` says "column 'D' not found".
- **Silent dtype changes**: `condition_add` turns an Int column into text, `derive_param` with a text constant changes PARAMN for all rows.
- **Missing checks**: `mmse_category` thresholds in the wrong order, `derive_param` with no PARAMCD, `derive_period` with an unknown key, trial-design values that `audit()` finds and the `add_*` verbs accept.
- **Docstrings**: `pk.avalcat` claims R `signif` rounding, 19 verbs have no `References:` section (12 of the 14 PK verbs), several examples use `.otherwise(">=65")`, which puts a missing AGE in the upper group.
- **TLG (14)**: severity rows sort as text in `aet03` to `aet05`, `lbl01` sorts AVISIT as text (Week 12 before Week 2), a blank term is not uncoded, 2999/3000 prints 100.0% while 1/3000 prints <0.1%, no descending-frequency sort for AE tables, no decimal alignment, raw Polars error for a filter on an absent column, `examples/tlg_ae_example.py` fails on a new clone.
- **Others**: `export_supp` on a 0-row domain raises, a trailing blank in a `--DTC` gives a null study day, `recode` gives null for an unmapped value with no warning, `shift` with a null side, `bmi` and `bsa` with height in metres, repeated identical warnings.

The full list, with a repro and a proposed fix for each, is in `QC-FINDINGS.md`.

## 7. What holds

- **Flags**: `flag_first` and `flag_last` (the #207 rewrite) have 0 mismatches against a brute-force check over 9,600 random cases, and at 2 and 5 million rows.
- **Grading**: `atoxgr` and `combine_grades` equal admiral 1.4.1 on 21,300 random rows over the 8 grading systems.
- **Dates**: `date` equals admiral on the imputation grid, except `impute="mid"`. `study_day` has no day 0. `duration` equals `compute_duration`.
- **BDS**: `chg`, `pchg`, `nrind`, `map`, `qtc`, the `bsa` formulas, `pick`, `seq`, `nodup`, `criterion`, `derive_locf_records` (3 modes, equal to admiral).
- **ADSL and merges**: `age_years`, `age_from_dates` (29 February), `count_events`, `merge`, `merge_adsl`, `join_adsl`, `pin`, FK check.
- **Therapeutic areas**: `best_overall_response` and `confirmed_response_flag` equal admiralonco. `km_data` equals `survfit` to 1.7e-16. `bmi_percentile_category` has 0 mismatches against the CDC and WHO files.
- **Spec**: a string expression, a column `@derivation` and a clean chain give the same dataset inline and through the spec. A `pl.Expr` or lambda gives a TODO stub and a warning. `fleet define-xml --strict` refuses a callable with no docstring.
- **TLG**: on clean data every number of the 24 templates equals the independent result (by hand, plain Polars, R `cards`), also at 2 million ADAE rows and 5 million ADLB rows. Q1 and Q3 use SAS QNTLDEF=5 (R type 2), and this is documented. SD uses n-1. Printed ties round half away from zero: 0 mismatches on every n/N up to N=400. The RTF has balanced braces and loses no row over 10 pages. YAML spec and fluent builder give the same ARD.
- **Scale**: at 2 to 5 million rows every verb ran in under 5 seconds, except `date(time=<column>)`. No row loss, no duplication, no Python row loop. Two notes: `visit_map` does a cross join with TV, and `confirmed_response_flag` is quadratic in the assessments per `by` group.

## 8. Questions

### Q1 (domain). Grading where admiral differs from the CTCAE v5 text

Example: ALT 800 U/L, ULN 40, BNRIND "HIGH", BASE missing. Fleet and admiral give grade 0. Also triglycerides at exactly 150 mg/dL (grade 0, text says 1) and GGT at exactly 2.0 times baseline.

- Keep admiral: a QC programmer who grades from the CTCAE text gets a mismatch on these records.
- Follow the CTCAE text: a QC programmer who compares with admiral gets a mismatch on the same records.

**Decided on 2026-11-10: follow the CTCAE text, for the three cases.** Fleet aims at the clinically correct value. admiral is the QC reference, not the target. Not implemented yet.

- BDS-F03: abnormal BNRIND with a missing BASE gives a null grade.
- BDS-F08: triglycerides of exactly 150 mg/dL (1.71 mmol/L) give grade 1.
- BDS-F10: GGT at exactly 2.0 times baseline gives grade 1.
- Each one is an entry in `OVERRIDES` of `scripts/regen_grading_criteria.R`, a line in ADR-0014 with the CTCAE quote, and a row in an accepted-differences list of the admiral grid test.
- Checked on 2026-11-10 against the NCI CTCAE v5.0 PDF (published 27 November 2017, PDF pages 79, 82 and 86): the quotes for ALT, AST, ALP, GGT, bilirubin and hypertriglyceridemia are exact.
- The same check shows that CTCAE v5.0 has no rule for a missing baseline. The word "baseline" is not defined in the introduction, and no sentence covers a missing or unknown baseline. So BDS-F08 and BDS-F10 follow the text. BDS-F03 is an interpretation: a null grade, or the ULN rule as a fallback.

**BDS-F03 decided on 2026-11-27 (Mahdi).**

- Default: abnormal BNRIND with a missing BASE gives a **null grade**, with one warning that gives the count of records. A null grade says exactly what is known.
- An argument gives the **ULN rule as a fallback**, for a study whose SAP states it.
- The ULN fallback is not a silent default, because CTCAE makes no such assumption.
- Scope: the five liver terms (ALT, AST, ALP, GGT, blood bilirubin) in `ctcae_v5`, `ctcae_v5_uscv`, `ctcae_v6` and `ctcae_v6_uscv`.
- Argument: `missing_base="null"` (default) or `"uln"` (Q1-a).

### Q2 (domain). `treatment_emergent` on a text start date with no complete date

Example: ADAE row with AESTDTC `"2023-06"` and TRTSDT 2024-01-10.

- Warn with the count and keep "Y": a QC programmer who misses the warning keeps a wrong TRTEMFL.
- Refuse text and ask for ASTDT from `.date()`: a QC programmer must add one step, and each imputation is visible in ASTDTF.

**Answer of 2026-11-27 (Mahdi): a partial date is imputed, and the flag follows the imputed date.** A start imputes to the first day, but not before TRTSDT (Q2-a), and an end imputes to the last day. The grid uses the DATE-F01 frame: TRTSDT 2024-01-10, TRTEDT 2024-02-10, `end_window=30`.

| Case | AESTDTC | AEENDTC | Start used | End used | TRTEMFL | Comment |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | missing | missing | none | none | Y | Worst case |
| 2 | missing | 2023-12-01 | none | 2023-12-01 | null | Ended before treatment |
| 3 | missing | 2024-01-20 | none | 2024-01-20 | Y | Can be on treatment |
| 4 | 2023-06 | missing | 2023-06-01 | none | null | Started before treatment start |
| 5 | 2023-06 | 2023-07 | 2023-06-01 | 2023-07-31 | null | Wrong today (Y) |
| 6 | 2023-06 | 2023-07-15 | 2023-06-01 | 2023-07-15 | null | |
| 7 | 2023 | missing | 2023-01-01 | none | null | Started before treatment start |
| 8 | 2024-01 | missing | 2024-01-10 | none | Y | Same month as TRTSDT: not before TRTSDT (Q2-a) |
| 9 | 2025 | missing | 2025-01-01 | none | null | After TRTEDT + 30. Wrong today (Y) |

Q2-a to Q2-c are decided (see "Before implementation" below).

### Q3 (domain). `flag_extreme` on a tie

Example: ALT 80 at visits 1 and 2, worst-value ANL01FL.

- One record, with `order_by` (as admiral, as the title of ADR-0013): a QC programmer must state the tie-break.
- Every tied record (today): a QC programmer counts the subject twice in a table.

**Decided on 2026-11-27 (Mahdi): one record, with `order_by`.** The tied records compete on `order_by`, as `_flag_ranked` does for `first` and `last` (BDS-F05). With a tie and no `order_by`, every tied record keeps the flag, and the verb warns with the count of tied groups (Q3-a).

### Q4 (domain). Default rounding of the six therapeutic-area verbs

Example: logMAR 0.301 is 69.95 letters, stored as 70.0.

- Full precision by default (ADR-0025): a QC programmer who expects 1 decimal must pass `round_digits=1`.
- Keep the rounding: PROC COMPARE against admiral differs, and a threshold flag can change.

**Decided on 2026-11-27 (Mahdi): full precision by default (TA-F05, outcome A).** ADR-0025 extends to the six verbs.

- Mahdi asked for a tolerance in the compare step. It exists already: `fleet compare --abs-tol TOL --rel-tol TOL`, as PROC COMPARE `METHOD=ABSOLUTE` and `METHOD=PERCENT` with `CRITERION=`. The audit checked these formulas against PROC COMPARE (ALPHA-AUDIT section 7).
- Implementation adds one line in each of the six docstrings: a QC program that rounds compares with `--abs-tol`.

### Q5 (engineering). Multi-target frame derivation in a define.yaml

I recommend: `callable:` on the first target, and `from_callable: <first target>` on the others, with one run per `from_spec`. "ok" accepts.

**Accepted on 2026-11-27 (Mahdi).** An ADR records it when LIN-F02 is implemented.

### Before implementation

**All decided on 2026-11-27 (Mahdi).** Q2-a is **domain**. The others are **engineering**.

- Q2-a: first day, but not before TRTSDT, as admiral (`min_dates = exprs(TRTSDT)`).
- Q2-b: `treatment_emergent` refuses partial text and names `.date()`.
- Q2-c: unreadable text is refused in the same way.
- Q1-a: `missing_base="null"` (default) or `"uln"`.
- Q3-a: with no `order_by`, every tied record keeps the flag, with a warning (not the recommendation, which was to raise).

The options that were asked:

**Q2-a (domain). Partial start in the month or year of TRTSDT (case 8).** AESTDTC `2024-01`, TRTSDT 2024-01-10.

- First day, as in the table (2024-01-01, TRTEMFL null): a QC program that uses the admiral ADAE template gets Y, because the template imputes with `min_dates = exprs(TRTSDT)` (2024-01-10). The AE leaves the TEAE table, and the record may have started on or after the first dose.
- First day, but not before TRTSDT (2024-01-10, TRTEMFL Y), as admiral and most SAS imputation macros: the AE counts as a TEAE when the data cannot exclude it. A QC programmer who imputes the plain first day gets null.
- The same choice applies to AESTDTC `2024` (year of TRTSDT).

**Q2-b (engineering). Where the imputation happens.** The table can be built in two ways.

- Recommended: `treatment_emergent` refuses a partial or unreadable text start or end, and the error names `.date(impute="first")` for ASTDT and `.date(impute="last")` for AENDT. Each imputation is then visible in ASTDTF and AENDTF, as ADaMIG asks. The table becomes a test grid of `.date()` followed by `treatment_emergent`.
- Other way: the verb imputes inside, and warns with the count. Then ADAE has no ASTDTF for these records.

**Q2-c (engineering). Unreadable text, for example AESTDTC `10JAN2024`.** Recommended: the same rule as Q2-b (refuse, and name `.date()`). Today the verb reads it as a missing start and gives Y.

**Q1-a (engineering). Argument name for the ULN fallback.** Recommended: `atoxgr(..., missing_base="null")` as the default, and `missing_base="uln"` for the SAP fallback.

**Q3-a (engineering). `flag_extreme` with a tie and no `order_by`.** Recommended: raise `DerivationError` at `.to_frame()`, with the count of tied groups and the hint "pass order_by=". The BDS-F05 proposal (flag all tied records and warn) keeps the behaviour that Q3 rejected.

## 9. Evidence

Note of 2026-11-27: this folder no longer exists. Each finding in `QC-FINDINGS.md` holds its own repro code and output, so the evidence is still complete.

Scripts and outputs were in the session scratchpad, which is temporary:

`/private/tmp/claude-501/-Users-aboutm-Code-Python-Fleet/19c31ba3-2c61-4ef4-b590-87ac49ee4cc1/scratchpad/`

| Folder | Part | Main file |
| --- | --- | --- |
| `lineage/` | Custom derivations, lineage, spec | `p1.py` to `p6.py` |
| `sdtm/` | SDTM | `t11_followup.py`, `t12_ctmap_float.py` |
| `bds/` | ADaM BDS | `f01` to `f08`, `r01_oracle.R` |
| `adsl_occds/` | Dates, ADSL, OCCDS | `repro_findings.py`, `oracle1.R` |
| `ta/` | Therapeutic areas | `findings_repro.py` |
| `tlg/` | TLG | `findings/f01.py` to `f22.py` |

Each folder also holds `DETAIL.md`, the source of its part of `QC-FINDINGS.md`.

Run each with `cd /Users/aboutm/Code/Python/Fleet && uv run python <script>`.

## 10. Decisions taken on your behalf

- The report is this file at the repo root, not committed.
- No code was changed and no issue was filed.
- A behaviour that an ADR decided was not reported as a defect. Where the ADR follows admiral and admiral differs from the standard, it is a question (Q1).
- Not checked: `from_mermaid`, `from_usdm`, `to_mermaid`, `group_by`, the CDISC Library path of `fetch_structure`, the `flag` criteria `exists_after` and `exists_before` (one case only), `validate`, `compare`. In TLG: the PDF and PPTX content, the explorer variants, and the page fit in Word.

## 11. ADR questions decided on 2026-11-27 (on Mahdi's behalf)

Four findings were ADR questions that section 8 did not ask. Mahdi was not available, so the recommendation was taken. Each one can still change before the merge.

- **DATE-F09:** a literal `time=` sets the time imputation flag to `H` (ADaMIG 1.3, section 3.3.3).
- **DATE-F16:** on `df.adam.adsl`, `merge` raises when the result repeats a subject, as `merge_adsl` does (ADaMIG 1.3, section 3.2: one record per subject).
- **TLG-F08:** a table warns with the count of subjects whose analysis arm is not their ADSL arm.
- **TLG-F17:** an opt-in sort by descending frequency for SOC and PT rows. The default stays by name (ADR-0049).
