# Fleet verb QC: detail of each finding

Date: 2026-11-09. Commit: f9d546a, branch `perf/207-flag-ranked-sort`. Polars 1.44.2.

This file goes with `QC-REPORT.md`. It has one section for each finding, in six parts.

Each section has four items:

- **The issue**: what the programmer writes, what Fleet gives, and why it is wrong.
- **Code today**: the user-facing call and its real output at this commit.
- **Proposed solution**: the place in the source, the change, and its weakness.
- **Result once corrected**: the same call and the output after the change.

Read this before you use it:

- No fix was applied. The repository is unchanged.
- An output under "Result once corrected" is expected, not run, unless the text says it is a run.
- A code sketch under "Proposed solution" is a sketch. It was not run.
- Four statements are from memory and were not checked against the source: the ADaMIG 1.3 section numbers in BDS-F04 and BDS-F05, the AAP limit of 3 years in TA-F14, and the PANSS citation in TA-F16.
- SDTM-F05 and BDS-F02 are one defect (`flag_relative`), found by two reviewers.
- Each part was written by the reviewer of that part. The lead ran the blockers and most high findings a second time.

Findings: 97. 5 blocker, 10 high, 31 medium, 51 low.

## Index

| ID | Severity | Finding |
| --- | --- | --- |
| LIN-F01 | Blocker | `to_spec_yaml`: the frozen spec gives other values when an input column is rewritten |
| LIN-F02 | Blocker | `derivation(<frame @derivation>)`: two targets cannot go through the spec, and `overwrite=True` runs the function two times |
| SDTM-F01 | Blocker | `assign`: `ct_map=` does not map a Float source, and gives no warning |
| DATE-F01 | Blocker | `occds.treatment_emergent`: a partial or unreadable `--DTC` start date gives TRTEMFL = Y with no message |
| TA-F02 | Blocker | `metabolic.bmi_category_adult`: a BMI of exactly 25 or 30 gets the lower class |
| LIN-F03 | High | `derivation(<frame @derivation>)`: a change to an existing column, or a row change, leaves no lineage |
| LIN-F04 | High | `to_spec_yaml(predecessor=)`: after `to_frame()` and a return to `.adam`, a derived variable is written as Predecessor |
| SDTM-F02 | High | `date`: a numeric SAS date becomes a year in `--DTC`, with no error |
| BDS-F01 | High | `atoxgr`: stops when no row has a term to grade |
| BDS-F02 | High | `flag_relative`: a missing sort value sorts first, not last |
| BDS-F03 | High | `atoxgr`: abnormal baseline and missing BASE give grade 0 |
| DATE-F02 | High | `date`: `impute_time=` with a column name that starts with T gives a null date-time |
| DATE-F03 | High | `first_date / last_date`: a `*DTM` target leaves out each dose that has a date and no time |
| TA-F01 | High | `tte.param`: `create_datetime=True` drops an event on the stop date |
| TLG-F01 | High | `every summary template`: an analysis record with a null arm is left out of every column, with no message |
| LIN-F05 | Medium | `trail`: origin `(literal)` for a variable that reads columns |
| LIN-F06 | Medium | `fleet run --check`: exit 0 when a variable of the define is absent from the dataset |
| LIN-F07 | Medium | `to_spec_yaml`: `join_adsl` and `study_day` freeze to TODO stubs |
| SDTM-F03 | Medium | `visit_map`: a wrong key in `tolerance=` means no limit, with no error |
| SDTM-F04 | Medium | `baseline_flag`: a record with no time, or with the hour only, is read as 00:00 |
| SDTM-F05 | Medium | `flag_relative`: a missing `order_by` value sorts first; `flag_first` and `flag_last` sort it last |
| SDTM-F06 | Medium | `date`: a date-time source gives six fraction digits in `--DTC` |
| SDTM-F07 | Medium | `visit_map`: two DM rows for one subject: the first `RFSTDTC` is used, with no message |
| BDS-F04 | Medium | `baseline`: the default group ignores BASETYPE |
| BDS-F05 | Medium | `flag_extreme`: each tied record gets the flag |
| BDS-F06 | Medium | `on_treatment`: a missing ADT gives null, admiral gives Y |
| BDS-F07 | Medium | `baseline`, `chg`, `pchg`, `criterion`, `flag`, `derive_locf_records`: NaN is not read as missing |
| BDS-F08 | Medium | `atoxgr`: triglycerides of exactly 150 mg/dL give grade 0 |
| DATE-F04 | Medium | `occds.treatment_emergent`: the time of date-time inputs is dropped |
| DATE-F05 | Medium | `date`: `impute="mid"` gives 15 June for a missing month; admiral gives 30 June |
| DATE-F06 | Medium | `occds.onset_recovery`: a blank end date counts as recovered |
| DATE-F07 | Medium | `date`: `time=` with a column is many times slower than the same work in two steps |
| DATE-F08 | Medium | `first_date / last_date`: a `*DTC` target takes the text of an arbitrary record of the first day |
| TA-F03 | Medium | `peds.age_months`: one month too few on a birthday |
| TA-F04 | Medium | `vaccine.aval_adis`: `>1280` with no ULOQ column gives a null AVAL |
| TA-F05 | Medium | Six verbs: the stored value is rounded by default |
| TA-F06 | Medium | `onco.aval_resp`, `onco.tumor_response_flag`: an unknown response text gives null with no error |
| TA-F07 | Medium | `metabolic.body_fat_pct`: the adult equation is applied to a child |
| TA-F08 | Medium | Five verbs: a value in the wrong unit gives a result with no message |
| TLG-F02 | Medium | `dtht01 / df.tlg.ds.t_deaths`: the cause-of-death percentages use a denominator that the table does not show |
| TLG-F03 | Medium | `TLGBuilder.template`: a template id of another namespace is accepted, and a different table is made |
| TLG-F04 | Medium | `label_col (vst01, lbt01, lbt02, egt01, egt03, ext01)`: two parameter codes with one label are merged, and the rendered table shows only the last one |
| TLG-F05 | Medium | `statistics n_pct with continuous statistics`: the percentage divides the number of values by N, and can be more than 100 |
| TLG-F06 | Medium | `lbt03 / df.tlg.lb.t_shift`: a subject with no baseline range indicator is left out, with no row and no message |
| TLG-F07 | Medium | `listings, Column.format`: a number in a listing rounds by the Python rule, not half away from zero |
| TLG-F08 | Medium | `adsl_group_col (event and findings templates)`: a subject counted in an arm that is not its ADSL arm gives n larger than N, with no message |
| LIN-F08 | Low | Documentation: age-group examples put a missing AGE in the upper group |
| SDTM-F08 | Low | `date`: the warning for an unreadable date is given several times when `time=` is used |
| SDTM-F09 | Low | `export_supp`: a domain with 0 records stops with "RDOMAIN is unknown" |
| SDTM-F10 | Low | `export_supp`: records that a SUPP-- dataset cannot hold are written with no message |
| SDTM-F11 | Low | `study_day`: a `--DTC` value with a trailing blank gives a null study day, with no warning |
| SDTM-F12 | Low | `date, study_day, baseline_flag and 8 more`: a wrong argument gives a raw Polars or Python error |
| SDTM-F13 | Low | `baseline_flag`: the reference date comes from the frame first; `study_day` takes the pin first |
| SDTM-F14 | Low | `baseline_flag`: each call gives a Polars deprecation warning |
| SDTM-F15 | Low | `duration`: the fraction of a second is cut |
| SDTM-F16 | Low | `add_arms, add_visits, add_parameters`: the trial design models accept values that SDTMIG 3.4 does not allow |
| SDTM-F17 | Low | `epoch_assign`: a partial date in `epoch_ranges=` gives a null EPOCH on each row, with no message |
| SDTM-F18 | Low | `condition_add, notsubmitted, element_boundaries`: the type of a column changes with no message |
| BDS-F09 | Low | `flag_relative`: a tie on the sort value follows the input row order |
| BDS-F10 | Low | `atoxgr`: GGT at exactly 2.0 x baseline gives grade 0 |
| BDS-F11 | Low | `atoxgr`: BNRIND is matched with case |
| BDS-F12 | Low | `recode`: a value that is not in the map becomes null with no message |
| BDS-F13 | Low | `derive_param`, `derive_summary_records`: `set_values_to` changes a column type or leaves PARAMCD null |
| BDS-F14 | Low | `shift`: a missing category gives a null shift |
| BDS-F15 | Low | Several verbs: a wrong argument gives a raw Polars or Python error |
| BDS-F16 | Low | `bmi`, `bsa`: no unit guard, and NaN or 0 for impossible inputs |
| DATE-F09 | Low | `date`: a literal `time=` gives an imputed time with no time imputation flag |
| DATE-F10 | Low | `merge`: `how=` is not checked, and a whole-number key against a decimal key stops late |
| DATE-F11 | Low | `first_date / last_date`: a numeric date column gives a number, and a date column gives a date named `*DTM` |
| DATE-F12 | Low | `adsl.age_from_dates`: a reference date before the birth date gives -2; admiral gives -1 |
| DATE-F13 | Low | `adsl.derive_period`: the period entries are not checked |
| DATE-F14 | Low | `first_date, last_date, count_events, merge_adsl, join_adsl, study_day, flag_first, date`: a wrong argument gives a raw Polars or Python error |
| DATE-F15 | Low | `merge_adsl, merge, date, first_date, adsl.age_years`: small inconsistencies between verbs and in messages |
| DATE-F16 | Low | `merge (on `df.adam.adsl`)`: a merge with a frame that repeats the subject makes two ADSL records, with no message |
| DATE-F17 | Low | `duration`: hours from a date column read the date as midnight, with no warning |
| TA-F09 | Low | `onco.confirmed_response_flag`, `onco.filter_pd`: a record with no date is dropped with no warning |
| TA-F10 | Low | `pk.avalcat`: `digits` does not round as R `signif()` |
| TA-F11 | Low | PK verbs: NaN and a missing LLOQ pass with no message |
| TA-F12 | Low | Four verbs: a wrong argument is accepted |
| TA-F13 | Low | `peds.bmi_percentile_category`: a BMI of zero or below gets a class |
| TA-F14 | Low | `peds.corrected_age`: the correction has no age limit |
| TA-F15 | Low | `onco.best_overall_response`: text dates give a Polars deprecation warning |
| TA-F16 | Low | 20 verbs: no `References:` section in the docstring |
| TLG-F09 | Low | `aet03, aet04, aet05 (worst-case tables)`: the intensity rows sort as text, not in the order that the spec gives |
| TLG-F10 | Low | `lbt03 / df.tlg.lb.t_shift`: a subject with a low value and a high value after baseline counts as high only, with no note |
| TLG-F11 | Low | `dst01 / df.tlg.ds.t_summary`: the status rows and the reason rows print as one list with no headings |
| TLG-F12 | Low | `lbl01 / df.tlg.lb.l_listing`: the default sort puts Week 12 before Week 2 |
| TLG-F13 | Low | `uncoded rule (aet01 to aet05, cmt01a, cmt02, mht01)`: a blank coding term is not treated as a null term |
| TLG-F14 | Low | `pools`: a pool label that is equal to an arm name replaces the arm column |
| TLG-F15 | Low | `population filter (every template with ADSL)`: an arm that the population filter empties keeps a column with N=0 |
| TLG-F16 | Low | `rendered count cells`: a percentage below 100 prints as 100.0% |
| TLG-F17 | Low | `aet02, cmt01a, cmt02, mht01`: SOC and PT rows sort by name only; a sort by descending frequency is not available |
| TLG-F18 | Low | `render_rtf, render_html`: the cells are centred; the numbers are not aligned |
| TLG-F19 | Low | `dataset_filter, adsl_filter, header-row filter`: a filter that names an absent column stops with a Polars error that does not name the spec field |
| TLG-F20 | Low | `row order (AVISITN, Row.order_by)`: an order column that is text sorts as text, with no message |
| TLG-F21 | Low | `lbt04 / df.tlg.lb.t_abnormal`: an ANRIND code that is in no list is ignored when another code is in a list |
| TLG-F22 | Low | `examples/tlg_ae_example.py`: the example stops when the folder outputs/cdiscpilot01 is not there |

## Part 1. Custom derivations, lineage and spec (LIN)


Every "Code today" output below is a real run at commit f9d546a. Script: `lineage/d1.py`, output `lineage/d1.out`. The mini study for LIN-F06 is `lineage/study2/`.

### LIN-F01. Blocker. `to_spec_yaml`: the frozen spec gives other values when an input column is rewritten

**The issue.**

1. The input frame already holds AVAL. This is usual when ADVS starts from a pre-ADaM frame.
2. The programmer derives BASE and CHG from AVAL, then rounds AVAL as the last step.
3. Inline, BASE and CHG read the unrounded AVAL: BASE is 120.44 and CHG is 10.02.
4. `to_spec_yaml()` writes one block per variable, in the column order of the frame. AVAL is before BASE and CHG in the frame, so the spec rounds AVAL first.
5. `from_spec` then gives BASE 120.4 and CHG 10.1. No warning at freeze, no warning at replay.
6. Fleet has a check for this hazard (`_spec_order_hazards`). It works when a verb wrote the column two times. It does not see a column that came with the input, because the input is not a lineage node.

Downstream: the production program (inline) and the frozen define.yaml give two datasets. A PROC COMPARE of the two gives unequal BASE and CHG. The Define-XML documents the spec, not the data.

The replay needs `overwrite=True` (or `fleet run --overwrite`), because AVAL is in the input. Without it `from_spec` stops with "would overwrite the existing column 'AVAL'". So the programmer gets one stop, passes the flag that the message names, and then gets the wrong values.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

advs = pl.from_repr("""
┌─────────┬─────────┬─────────┬────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL   ┆ ABLFL │
│ ---     ┆ ---     ┆ ---     ┆ ---    ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64    ┆ str   │
╞═════════╪═════════╪═════════╪════════╪═══════╡
│ 1       ┆ SYSBP   ┆ 0       ┆ 120.44 ┆ Y     │
│ 1       ┆ SYSBP   ┆ 1       ┆ 130.46 ┆ null  │
└─────────┴─────────┴─────────┴────────┴───────┘
""")

ns = (
    advs.adam.baseline("BASE", aval="AVAL", baseline_flag="ABLFL", by=["USUBJID", "PARAMCD"])
    .chg("CHG", aval="AVAL", base="BASE")
    .derivation("AVAL", expression="pl.col('AVAL').round(1)")
)
print(ns.to_frame())  # inline

ns.to_spec_yaml(dataset="ADVS", path="f01.yaml")  # freeze: no warning
print(advs.adam.from_spec("f01.yaml", dataset="ADVS", overwrite=True).to_frame())  # replay
```

```text
inline
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  ┆ ABLFL ┆ BASE   ┆ CHG   │
│ 1       ┆ SYSBP   ┆ 0       ┆ 120.4 ┆ Y     ┆ 120.44 ┆ 0.0   │
│ 1       ┆ SYSBP   ┆ 1       ┆ 130.5 ┆ null  ┆ 120.44 ┆ 10.02 │

replay of the frozen spec
│ 1       ┆ SYSBP   ┆ 0       ┆ 120.4 ┆ Y     ┆ 120.4  ┆ 0.0   │
│ 1       ┆ SYSBP   ┆ 1       ┆ 130.5 ┆ null  ┆ 120.4  ┆ 10.1  │
```

**Proposed solution.**

Place: `src/fleet/core/_verb_mixin.py:328` (`_spec_order_hazards`) and its call at line 3167.

Give the function the input columns. Count each input column as a write at position -1, before the first node. Then the existing rule ("changed after another step read it") covers this case.

```python
# before
def _spec_order_hazards(nodes):
    writes = {}
    for i, node in enumerate(nodes):
        writes.setdefault(node.name, []).append(i)

# after
def _spec_order_hazards(nodes, root_cols=frozenset()):
    writes = {name: [-1] for name in root_cols}  # the input is the first write
    for i, node in enumerate(nodes):
        writes.setdefault(node.name, []).append(i)
```

The reader loop already starts at `idx[0] + 1`, which becomes node 0. The second rule ("the last step reads the target, which an earlier step wrote") must stay limited to verb writes, or a plain `AVAL = AVAL.round(1)` on an input column becomes a stub with no reason.

Weakness: a chain that today freezes with no message now gives a TODO stub for AVAL. That is the correct result, but it is a visible change for existing users.

**Result once corrected.** Expected, not run.

```python
ns.to_spec_yaml(dataset="ADVS", path="f01.yaml")
```

```text
UserWarning: to_spec_yaml: the spec cannot give the inline values of AVAL
(AVAL is changed after BASE, CHG read it). Their blocks are TODO stubs.

      - name: AVAL
        # TODO: AVAL is changed after BASE, CHG read it, so a block run in order
        # gives another value than the inline chain ...
        derivation:
          algorithm: derivation
          callable: TODO_AVAL
```

`from_spec` refuses the file until the programmer decides. The clean way to write the chain, which freezes and replays with equal values today:

```python
ns = (
    advs.adam.derivation("AVALR", expression="pl.col('AVAL').round(1)")  # a new column
    .baseline("BASE", aval="AVAL", baseline_flag="ABLFL", by=["USUBJID", "PARAMCD"])
    .chg("CHG", aval="AVAL", base="BASE")
)
```

### LIN-F02. Blocker. `derivation(<frame @derivation>)`: two targets cannot go through the spec, and `overwrite=True` runs the function two times

**Decision (2026-11-27, QC-REPORT Q5).** Accepted: `callable:` on the first target, `from_callable: <first target>` on the others, one run per `from_spec`.

**The issue.**

1. A frame `@derivation` can declare several targets. The Fleet documentation and the pilot study (`CBOR`, `CBORDT`) use this form.
2. `to_spec_yaml()` writes the same `callable:` on each target. No warning.
3. `from_spec` runs the callable for SAFFL. The callable also adds ITTFL. Then `from_spec` reaches the ITTFL block and stops: "would overwrite the existing column 'ITTFL'".
4. The message names `overwrite=True`. With it, the callable runs a second time on its own result.
5. A function that is not idempotent then gives a wrong value. Here WEIGHT is divided by 2.2046 two times.

Downstream: `fleet run --overwrite` writes ADSL with WEIGHT 31.7 kg for a 154 lb subject. No message.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401
from fleet.core.derivation import derivation

dm = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ WEIGHT │
│ ---     ┆ ---    │
│ str     ┆ f64    │
╞═════════╪════════╡
│ 1       ┆ 154.0  │
│ 2       ┆ 176.0  │
└─────────┴────────┘
""")


@derivation(targets=["SAFFL", "ITTFL"])
def pop_flags(df: pl.DataFrame) -> pl.DataFrame:
    """Population flags. WEIGHT is converted from lb to kg."""
    return df.with_columns(
        SAFFL=pl.lit("Y"), ITTFL=pl.lit("Y"), WEIGHT=pl.col("WEIGHT") / 2.2046
    )


ns = dm.adam.adsl.derivation(pop_flags)
print(ns.to_frame())  # inline
ns.to_spec_yaml(dataset="ADSL", path="f02.yaml")
dm.adam.from_spec("f02.yaml", dataset="ADSL").to_frame()  # stops
print(dm.adam.from_spec("f02.yaml", dataset="ADSL", overwrite=True).to_frame())
```

```text
inline
│ USUBJID ┆ WEIGHT    ┆ SAFFL ┆ ITTFL │
│ 1       ┆ 69.853942 ┆ Y     ┆ Y     │
│ 2       ┆ 79.833076 ┆ Y     ┆ Y     │

frozen spec
      - name: SAFFL
        derivation: {algorithm: derivation, callable: __main__.pop_flags}
      - name: ITTFL
        derivation: {algorithm: derivation, callable: __main__.pop_flags}

from_spec
SpecError: variable ITTFL: would overwrite the existing column 'ITTFL'.
Pass overwrite=True to allow spec overwrites, or omit=['ITTFL'] ...

from_spec(overwrite=True)
│ 1       ┆ 31.68554  ┆ Y     ┆ Y     │
│ 2       ┆ 36.212046 ┆ Y     ┆ Y     │
```

**Proposed solution.**

Two changes.

1. Run each frame callable one time per `from_spec`. Place: `src/fleet/core/spec_registry.py:1199` (`_dispatch_derivation`). Keep the set of frame callables that already ran on the namespace. On a second block with the same callable, check that the target is in the frame and add the lineage node, but do not call the function.

```python
# after, in _dispatch_derivation
if hasattr(fn, "kind") and fn.kind == "frame":
    ran = getattr(ns, "_ran_callables", frozenset())
    if fn.dotted_path in ran:
        return _attach_callable_node(ns, fn, var.target)  # lineage only, no second run
    ns = ns.derivation(fn)
    ns._ran_callables = ran | {fn.dotted_path}
    return ns
```

2. The overwrite guard at `_verb_mixin.py:3024` must not fire for a target that the same callable already wrote in this `from_spec` call.

This is question Q5 of `QC-REPORT.md`. The other option is a new key (`from_callable: SAFFL` on ITTFL). The option above needs no new key and keeps the file that `to_spec_yaml()` writes today.

Weakness: a study that wants the callable to run two times on purpose cannot do it with one name. That use has no clinical reason.

**Result once corrected.** Expected, not run. The values are the inline values above.

```python
dm.adam.from_spec("f02.yaml", dataset="ADSL").to_frame()  # no overwrite flag needed
```

```text
│ USUBJID ┆ WEIGHT    ┆ SAFFL ┆ ITTFL │
│ 1       ┆ 69.853942 ┆ Y     ┆ Y     │
│ 2       ┆ 79.833076 ┆ Y     ┆ Y     │
```

The Define-XML gets one MethodDef for SAFFL and one for ITTFL, with the same docstring text and the same FormalExpression.

### LIN-F03. High. `derivation(<frame @derivation>)`: a change to an existing column, or a row change, leaves no lineage

**The issue.**

1. A frame `@derivation` receives the full frame and returns a full frame. It can change any column and any row.
2. Fleet records a lineage node only for the declared targets, or for the new columns when no target is declared.
3. Here the function adds SAFFL, converts WEIGHT, and drops the subject with no AGE.
4. `trail()` shows one line: SAFFL, origin `(literal)`. WEIGHT is not in the trail. The dropped row is a log NOTE only, and it is not in the spec `row_steps`.
5. `to_spec_yaml(predecessor="DM")` writes WEIGHT as `origin: Predecessor`, `predecessor: DM.WEIGHT`.

Downstream: the Define-XML says ADSL.WEIGHT is a copy of DM.WEIGHT. The values differ by a factor 2.2. A reviewer who checks traceability finds a false statement. A QC programmer who reads the trail does not see where the subject went.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401
from fleet.core.derivation import derivation

dm = pl.from_repr("""
┌─────────┬──────┬────────┐
│ USUBJID ┆ AGE  ┆ WEIGHT │
│ ---     ┆ ---  ┆ ---    │
│ str     ┆ i64  ┆ f64    │
╞═════════╪══════╪════════╡
│ 1       ┆ 30   ┆ 154.0  │
│ 2       ┆ 70   ┆ 176.0  │
│ 3       ┆ null ┆ 132.0  │
└─────────┴──────┴────────┘
""")


@derivation
def safety_pop(df: pl.DataFrame) -> pl.DataFrame:
    """Safety flag. Also converts WEIGHT to kg and drops a subject with no AGE."""
    return df.with_columns(SAFFL=pl.lit("Y"), WEIGHT=pl.col("WEIGHT") / 2.2046).filter(
        pl.col("AGE").is_not_null()
    )


ns = dm.adam.adsl.derivation(safety_pop)
print(ns.to_frame())
ns.trail()
print(ns.to_spec_yaml(dataset="ADSL", predecessor="DM"))
```

```text
NOTE: derivation safety_pop: 3 -> 2 rows
│ USUBJID ┆ AGE ┆ WEIGHT    ┆ SAFFL │
│ 1       ┆ 30  ┆ 69.853942 ┆ Y     │
│ 2       ┆ 70  ┆ 79.833076 ┆ Y     │

Variable trail (1 derivation(s)):
│ # ┆ Variable ┆ Verb       ┆ Origin    ┆ Domain │
│ 1 ┆ SAFFL    ┆ derivation ┆ (literal) ┆ ADSL   │

      - name: WEIGHT
        type: float
        origin: Predecessor
        predecessor: DM.WEIGHT
      - name: SAFFL
        derivation: {algorithm: derivation, callable: __main__.safety_pop}
```

**Proposed solution.**

Place: `src/fleet/core/_verb_mixin.py:1746` to `1769` (`_apply_derivation`, frame branch). Fleet holds the frame before (`df`) and after (`result`). Compare them.

```python
# after the call result = drv(df)
same_rows = result.height == df.height
changed = [
    c for c in df.columns
    if c in result.columns
    and c not in drv.targets
    and not (same_rows and result[c].equals(df[c]))
]
dropped = [c for c in df.columns if c not in result.columns]
if changed or dropped:
    warnings.warn(
        f"derivation '{drv.name}': changed {changed}, dropped {dropped}, "
        "not declared in targets=. Lineage records them as written by this derivation."
    )
targets = [*targets, *changed]              # each gets a lineage node
if not same_rows:
    record_row_step(ns, "derivation", {"callable": drv.dotted_path})  # ADR-0034
```

When the row count changes, a column cannot be compared value by value, so every column that is not a target counts as "may be changed". For that case I propose a required declaration: `@derivation(targets=[...], changes_rows=True)`. Without it, a row change raises.

Also set the trail origin of a frame derivation with no `sources=` to `(not declared)`, not `(literal)`. See LIN-F05.

Weakness: the column compare costs one pass over the frame for each frame derivation. On 5 million rows and 50 columns this is under one second, but it is not zero.

**Result once corrected.** Expected, not run.

```python
ns = dm.adam.adsl.derivation(safety_pop)
```

```text
VerbUsageError: derivation 'safety_pop' changed the number of rows (3 -> 2).
Declare it: @derivation(targets=[...], changes_rows=True), or filter with .whereclauses().
```

With the row filter moved to a `whereclauses` step, and the function left to change WEIGHT:

```text
UserWarning: derivation 'safety_pop': changed ['WEIGHT'], not declared in targets=.
Lineage records them as written by this derivation.

Variable trail (2 derivation(s)):
│ # ┆ Variable ┆ Verb       ┆ Origin         ┆ Domain │
│ 1 ┆ SAFFL    ┆ derivation ┆ (not declared) ┆ ADSL   │
│ 2 ┆ WEIGHT   ┆ derivation ┆ (not declared) ┆ ADSL   │

      - name: WEIGHT
        derivation: {algorithm: derivation, callable: __main__.safety_pop}
```

WEIGHT is now `Derived` with a method, not `Predecessor`.

### LIN-F04. High. `to_spec_yaml(predecessor=)`: after `to_frame()` and a return to `.adam`, a derived variable is written as Predecessor

**The issue.**

1. `docs/concepts/advanced.md` ("Escaping the Pipeline") and `docs/concepts/pipeline.md` ("Hybrid Escape Hatch") recommend this pattern: build with Fleet, call `to_frame()`, add columns with native Polars, go back to `.adam`.
2. `to_frame()` returns a plain Polars frame. The lineage stays on the old namespace object.
3. The new `.adam` namespace sees BMIBL and CUSTFL as columns "present at the start of the chain".
4. `to_spec_yaml(predecessor="DM")` writes each start column as `origin: Predecessor`, `predecessor: DM.<name>`. It does not check that DM holds the column.
5. No warning.

Downstream: the define states `ADSL.BMIBL` is a copy of `DM.BMIBL`. DM has no BMIBL. Pinnacle 21 or a reviewer finds a Predecessor that does not exist. The method for BMIBL is lost from the define.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401
from fleet.core.derivation import derivation

dm = pl.from_repr("""
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1       ┆ 70.0   ┆ 170.0  │
└─────────┴────────┴────────┘
""")


@derivation
def BMIBL() -> pl.Expr:
    """Baseline BMI."""
    return pl.col("WEIGHT") / (pl.col("HEIGHT") / 100) ** 2


base_adsl = dm.adam.adsl.derivation(BMIBL).to_frame()  # step 1: Fleet
custom = base_adsl.with_columns(CUSTFL=pl.lit("Y"))  # step 2: native Polars
ns = custom.adam.adsl.derivation(  # step 3: back to Fleet
    "OBESEFL", expression="pl.when(pl.col('BMIBL') >= 30).then(pl.lit('Y'))"
)
ns.trail()
print(ns.to_spec_yaml(dataset="ADSL", predecessor="DM"))
```

```text
Variable trail (1 derivation(s)):
│ 1 ┆ OBESEFL  ┆ derivation ┆ BMIBL  ┆ ADSL   │

      - name: BMIBL
        type: float
        origin: Predecessor
        predecessor: DM.BMIBL
      - name: CUSTFL
        type: text
        origin: Predecessor
        predecessor: DM.CUSTFL
      - name: OBESEFL
        derivation:
          algorithm: derivation
          expression: pl.when(pl.col('BMIBL') >= 30).then(pl.lit('Y'))
```

**Proposed solution.**

Two changes.

1. `to_spec_yaml(predecessor=)` must know the columns of the predecessor. Place: `_verb_mixin.py:3148` and `3247`. Take the columns from the pin of that name, or accept a frame: `predecessor=("DM", dm)`. A start column that the predecessor does not hold gets a TODO stub and the existing stub warning, not `Predecessor`.

```python
# before (line 3247)
elif pred_ds:
    entry["origin"] = "Predecessor"
    entry["predecessor"] = f"{pred_ds}.{col}"

# after
elif pred_ds and (pred_cols is None or col in pred_cols):
    entry["origin"] = "Predecessor"
    entry["predecessor"] = f"{pred_ds}.{col}"
elif pred_ds:
    comment = f"TODO: {col} is not a column of {pred_ds}. Give its derivation."
    entry["derivation"] = {"algorithm": "derivation", "callable": f"TODO_{col}"}
```

When no pin and no frame is given, `pred_cols` is `None` and a warning says that the Predecessor origins were not checked.

2. Keep the lineage across the escape. `fleet.frame()` already wraps a frame for typing. Let `to_frame()` attach the lineage list to the frame it returns (a private attribute on the Fleet frame wrapper), and let `.adam` on such a frame start from that list. Native Polars calls return a plain frame and drop the attribute, so this helps only when the programmer goes back with no step between. For the general case, give an explicit verb: `custom.adam.adsl.resume(from_=old_ns)`.

Change the two documentation pages: show `callable:` in the spec as the first choice, and the escape pattern with its limit.

Weakness: change 2 is an API addition and needs an ADR. Change 1 alone removes the false statement and is small.

**Result once corrected.** Expected, not run.

```python
ns = custom.adam.adsl.pin("DM", dm).derivation(
    "OBESEFL", expression="pl.when(pl.col('BMIBL') >= 30).then(pl.lit('Y'))"
)
print(ns.to_spec_yaml(dataset="ADSL", predecessor="DM"))
```

```text
UserWarning: to_spec_yaml: 2 variable(s) are TODO stubs (BMIBL, CUSTFL) ...

      - name: WEIGHT
        origin: Predecessor
        predecessor: DM.WEIGHT
      - name: BMIBL
        # TODO: BMIBL is not a column of DM. Give its derivation.
        derivation: {algorithm: derivation, callable: TODO_BMIBL}
      - name: CUSTFL
        # TODO: CUSTFL is not a column of DM. Give its derivation.
        derivation: {algorithm: derivation, callable: TODO_CUSTFL}
```

### LIN-F05. Medium. `trail`: origin `(literal)` for a variable that reads columns

**The issue.**

1. `trail()` shows `(literal)` when the lineage node has no source column. The documentation says `(literal)` means a hard-coded constant.
2. Fleet reads the sources from `expr.meta.root_names()`. For a selector (`cs.numeric()`) or `pl.all()` Polars gives an empty list, because the columns are known only with a schema.
3. A frame `@derivation` with no `sources=` also has an empty list (LIN-F03).
4. So a variable that reads every numeric column is shown as a constant.

Downstream: a QC programmer reads the trail to find which variables depend on WEIGHT. TOTAL depends on it and the trail says it does not. The DAG and the `to_spec_yaml` order check (`late` list) use the same sources and miss the dependency.

**Code today.**

```python
import polars as pl
import polars.selectors as cs
import fleet  # noqa: F401

dm = pl.from_repr("""
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1       ┆ 70.0   ┆ 170.0  │
└─────────┴────────┴────────┘
""")

ns = dm.adam.derivation("TOTAL", expression=pl.sum_horizontal(cs.numeric())).derivation(
    "KEY", expression=pl.concat_str(pl.all())
)
print(ns.to_frame())
ns.trail()
```

```text
│ USUBJID ┆ WEIGHT ┆ HEIGHT ┆ TOTAL ┆ KEY             │
│ 1       ┆ 70.0   ┆ 170.0  ┆ 240.0 ┆ 170.0170.0240.0 │

Variable trail (2 derivation(s)):
│ 1 ┆ TOTAL    ┆ derivation ┆ (literal) │
│ 2 ┆ KEY      ┆ derivation ┆ (literal) │
```

**Proposed solution.**

Place: `src/fleet/core/lineage.py:73` (`_expr_sources`) and its caller `record_lineage`. `_chain` holds the lazy frame, so the schema is available. Expand the expression against the schema before the names are read.

```python
# after
def _expr_sources(expr, schema=None):
    try:
        names = list(dict.fromkeys(expr.meta.root_names()))
        if names or schema is None:
            return names
        # A selector, a regex or pl.all(): Polars expands it only against a schema.
        plan = pl.LazyFrame(schema=schema).select(expr).explain(optimized=False)
        return [c for c in schema if f'col("{c}")' in plan]
    except Exception:
        return []
```

I tested the plan text on Polars 1.44.2: `pl.sum_horizontal(cs.numeric())` gives `['WEIGHT', 'HEIGHT']` and `pl.concat_str(pl.all())` gives all three columns. A plan text is not a stable interface, so a test must pin it for each Polars version. In `trail()`, print `(not declared)` when a node comes from a frame derivation with no `sources=`, and keep `(literal)` for an expression with no column.

Weakness: the expansion of a selector depends on the schema at that step. A later change of the input columns changes the sources. That is correct, but it means the lineage of a selector is not a fixed text.

**Result once corrected.** Expected, not run.

```text
Variable trail (2 derivation(s)):
│ 1 ┆ TOTAL    ┆ derivation ┆ WEIGHT, HEIGHT                 │
│ 2 ┆ KEY      ┆ derivation ┆ USUBJID, WEIGHT, HEIGHT, TOTAL │
```

### LIN-F06. Medium. `fleet run --check`: exit 0 when a variable of the define is absent from the dataset

**The issue.**

1. The define.yaml declares CUSTFL with `origin: Derived` and no derivation. The programmer plans to add it in Python after the run.
2. ADR-0006 says a variable with no derivation is a carry-through column from an input. No input holds CUSTFL.
3. `fleet run` gives a Python `UserWarning` and writes ADSL with 10 of the 11 declared variables.
4. `fleet run --check` is the CI form. It checks the types only. It exits 0.

Downstream: the dataset is shorter than its define. The define-XML lists CUSTFL. CI is green.

**Code today.** Study in `lineage/study2/`. The define declares 11 variables for ADSL.

```bash
uv run fleet run -c study2/study_config.yaml --check ; echo "exit=$?"
```

```text
UserWarning: select(spec=...): 1 spec-declared column(s) are absent from the frame
and were skipped: ['CUSTFL']
[1/1] ADSL: 3 rows x 10 cols -> study2/data/adam/adsl.parquet
Done - 1 dataset(s) written.
exit=0
```

The same from Python:

```python
import fleet
import fleet.run

plan = fleet.run.plan_study(fleet.load_study_context("study2/study_config.yaml"))
for built in fleet.run.run_study(plan):
    print(built.step.dataset, built.frame.columns)  # CUSTFL is not there, a warning only
```

```text
ADSL ['STUDYID', 'USUBJID', 'AGE', 'WEIGHT', 'HEIGHT', 'BMIBL', 'NODOC', 'AGEGR1', 'SAFFL', 'ITTFL']
```

**Proposed solution.**

Place: `src/fleet/run.py:327` and `src/fleet/cli.py:1213` (`_check_built`).

- In `run_study`, collect the missing declared columns of each step on the `BuiltDataset` (a new field `missing: list[str]`, next to `step`, `frame`, `inputs`, `supp`), so every caller can read it.
- In the CLI, print them as a NOTE in the run log, not as a Python warning.
- With `--check`, a missing declared column stops the write and exits 1, as a type mismatch does.

```python
# cli.py, _check_built
if check and built.missing:
    raise StudyRunError(
        f"{dataset}: {len(built.missing)} variable(s) of the define are not in the "
        f"dataset: {built.missing}. Give each a derivation, or remove it from the define."
    )
```

Weakness: a study that today relies on a later Python step to add the column gets a red CI. The fix for the study is a `callable:` block, which is the documented way.

**Result once corrected.** Expected, not run.

```bash
uv run fleet run -c study2/study_config.yaml --check ; echo "exit=$?"
```

```text
Error: ADSL: 1 variable(s) of the define are not in the dataset: ['CUSTFL'].
Give each a derivation, or remove it from the define. The old file is kept.
exit=1
```

### LIN-F07. Medium. `to_spec_yaml`: `join_adsl` and `study_day` freeze to TODO stubs

**The issue.**

1. The documented ADaM pattern is `.pin("ADSL", adsl).join_adsl(...).study_day(...)`.
2. `trail()` knows both origins: `ADSL.TRTSDT [carry_forward]` and `ASTDT, ADSL.TRTSDT`.
3. `to_spec_yaml()` writes a TODO stub for both. The stub text for TRTSDT says "added by a verb that records no lineage (for example merge)", which is not true here.
4. A define.yaml can hold both. TRTSDT is a carry-through column (ADR-0006: no derivation, origin Predecessor). ASTDY is `algorithm: duration` (ADR-0008 says a `study_day` block is written as `duration`).

Downstream: the "prototype inline, then freeze" workflow stops at the two most common ADaM steps. The programmer writes by hand what Fleet already knows. This is a maintainability gap, not a wrong value: Fleet warns, and `from_spec` refuses the stubs.

**Code today.**

```python
from datetime import date

import polars as pl
import fleet  # noqa: F401

adsl = pl.DataFrame({"USUBJID": ["1"], "TRTSDT": [date(2024, 1, 10)]})
ae = pl.DataFrame({"USUBJID": ["1"], "ASTDT": [date(2024, 1, 12)]})

ns = (
    ae.adam.pin("ADSL", adsl)
    .join_adsl("TRTSDT")
    .study_day("ASTDY", date_col="ASTDT", ref_col="TRTSDT")
)
print(ns.to_frame())
ns.trail()
print(ns.to_spec_yaml(dataset="ADAE"))
```

```text
│ USUBJID ┆ ASTDT      ┆ TRTSDT     ┆ ASTDY │
│ 1       ┆ 2024-01-12 ┆ 2024-01-10 ┆ 3     │

│ 1 ┆ ASTDY    ┆ study_day ┆ ASTDT, ADSL.TRTSDT          │
│ 2 ┆ TRTSDT   ┆ join_adsl ┆ ADSL.TRTSDT [carry_forward] │

UserWarning: to_spec_yaml: 2 variable(s) are TODO stubs (TRTSDT, ASTDY) ...
      - name: TRTSDT
        # TODO: column TRTSDT was added by a verb that records no lineage (for example merge) ...
        derivation: {algorithm: derivation, callable: TODO_TRTSDT}
      - name: ASTDY
        # TODO: verb 'study_day' (sources: ASTDT, TRTSDT) is not spec-expressible ...
        derivation: {algorithm: derivation, callable: TODO_ASTDY}
```

**Proposed solution.**

Place: `_verb_mixin.py:3188` (the stub branch of `to_spec_yaml`) and `spec_registry.py:964` (`derivation_from_lineage`).

- For a column with a pin lineage record of relationship `carry_forward`: write no derivation, `origin: Predecessor`, `predecessor: <PIN>.<COLUMN>`, and add the pin name to the dataset `inputs:`.
- For a `study_day` node whose reference is in the frame after `join_adsl`: write `algorithm: duration`, `start: <ref_col>`, `end: <date_col>`. The target ends in `DY`, so `duration` applies the no-day-0 rule.

```python
# to_spec_yaml, before the "no lineage" stub
carried = {p.target_col: p for p in pin_lineage_of(self) if p.relationship == "carry_forward"}
if node is None and col in carried:
    p = carried[col]
    entry["origin"] = "Predecessor"
    entry["predecessor"] = f"{p.source_domain}.{p.source_cols[0]}"
    inputs.add(p.source_domain)
```

Weakness: a `study_day` that reads the reference from the pin, with no `join_adsl`, has no frame column to name in `duration`. That case keeps the stub, with a text that says "add join_adsl(<ref_col>) first".

**Result once corrected.** Expected, not run.

```text
    inputs:
      - {name: ADSL, type: dataset}
    variables:
      - name: TRTSDT
        type: date
        origin: Predecessor
        predecessor: ADSL.TRTSDT
      - name: ASTDY
        type: integer
        derivation:
          algorithm: duration
          start: TRTSDT
          end: ASTDT
```

`from_spec` on this file, with ADSL pinned, gives ASTDY = 3, equal to the inline chain.

### LIN-F08. Low. Documentation: age-group examples put a missing AGE in the upper group

**The issue.**

1. In SAS, `if AGE < 65 then AGEGR1 = "<65 yrs"; else AGEGR1 = ">=65 yrs";` puts a missing AGE in "<65 yrs", because a missing value is lower than any number.
2. In Polars, a comparison with a null is null, and `.otherwise()` takes it. The same logic puts a missing AGE in ">=65 yrs".
3. Both are wrong for a study. The correct result is a missing AGEGR1.
4. `docs/concepts/advanced.md` has the correct form in two examples ("a missing AGE stays missing"). Five other places still show `.otherwise(">=65")`:
   - `src/fleet/core/derivation.py:27` and `:231` (module and decorator docstrings)
   - `src/fleet/adam/namespace.py:1381`
   - `docs/concepts/advanced.md:20` (the string-expression example)
   - `examples/tlg_vs_example.py:205`

Downstream: the reader is a SAS programmer who learns Polars from these examples. A copied example gives a subject with no age in the ">=65" row of the demographics table.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

dm = pl.from_repr("""
┌─────────┬──────┐
│ USUBJID ┆ AGE  │
│ ---     ┆ ---  │
│ str     ┆ i64  │
╞═════════╪══════╡
│ 1       ┆ 30   │
│ 2       ┆ 70   │
│ 3       ┆ null │
└─────────┴──────┘
""")

expr = "pl.when(pl.col('AGE') < 65).then(pl.lit('<65 yrs')).otherwise(pl.lit('>=65 yrs'))"
print(dm.adam.derivation("AGEGR1", expression=expr).to_frame())
```

```text
│ USUBJID ┆ AGE  ┆ AGEGR1   │
│ 1       ┆ 30   ┆ <65 yrs  │
│ 2       ┆ 70   ┆ >=65 yrs │
│ 3       ┆ null ┆ >=65 yrs │
```

**Proposed solution.**

Change the five places to the two-branch form, with the comment that `advanced.md` already uses. Prefer `case_when` in the examples, because it has no `otherwise` trap and it freezes to the spec.

```python
# before
pl.when(pl.col("AGE") < 65).then(pl.lit("<65 yrs")).otherwise(pl.lit(">=65 yrs"))

# after
pl.when(pl.col("AGE") < 65)
.then(pl.lit("<65 yrs"))
.when(pl.col("AGE") >= 65)
.then(pl.lit(">=65 yrs"))  # a missing AGE stays missing
```

Add one line to `docs/getting-started/from-sas.md`: "A missing value is not lower than a number. A comparison with a missing value is missing."

Weakness: none for the code. `examples/tlg_vs_example.py` output changes only if its data has a null AGE.

**Result once corrected.** Run today, with the verb that the examples should show.

```python
print(
    dm.adam.case_when(
        "AGEGR1",
        when=[
            {"condition": "AGE < 65", "value": "<65 yrs"},
            {"condition": "AGE >= 65", "value": ">=65 yrs"},
        ],
    ).to_frame()
)
```

```text
│ USUBJID ┆ AGE  ┆ AGEGR1   │
│ 1       ┆ 30   ┆ <65 yrs  │
│ 2       ┆ 70   ┆ >=65 yrs │
│ 3       ┆ null ┆ null     │
```

## Part 2. SDTM verbs (SDTM)


Scope: the SDTM namespace verbs of Fleet at commit f9d546a (branch perf/207-flag-ranked-sort), Polars 1.44.2.

Each section has four parts: the issue, the code today with its real output, the proposed solution, and the result once corrected.

- Each "Code today" block was run again when this file was built. The output is the real text. Only the path of the script is replaced by `repro.py`.
- An output that is marked "expected" was not run through Fleet. Where it says "built with plain Polars", the frame was printed by Polars from hand-written values.
- The repository was not changed.


### SDTM-F01. Blocker. `assign`: `ct_map=` does not map a Float source, and gives no warning

**The issue.**

1. The raw data come from SAS. A SAS numeric is an 8-byte float, so the Fleet loader
   (`io/loaders.py`, pyreadstat) gives `Float64` for a coded column such as `SEXN` = 1, 2.
2. The programmer writes `assign("SEX", source="SEXN", ct_map={"1": "M", "2": "F"})`.
3. Fleet changes the source to text before the lookup. A Float `1.0` becomes the text `"1.0"`.
   The map key is `"1"`. The two texts are not equal, so no row is mapped.
4. Fleet keeps the unmapped text. `SEX` holds `"1.0"` and `"2.0"`. No error and no warning
   appear when `ct=` is not given.
5. This is wrong. The docstring of `assign` says: keys match the text form of the value, so
   `{"1": "M"}` and `{1: "M"}` "both map a numeric 1". SAS `PUT(SEXN, SEXF.)` also maps 1.
   An `Int64` source maps correctly; only Float fails.
6. Downstream: `DM.SEX` is not in codelist C66731. Each demographic table counts 0 subjects
   for M and F. A QC compare against a SAS program differs on each row. With `ct=` given,
   a codelist warning appears, but the values stay wrong.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

raw = pl.from_repr("""\
┌────────┬──────┐
│ SUBJID ┆ SEXN │
│ ---    ┆ ---  │
│ str    ┆ f64  │
╞════════╪══════╡
│ 001    ┆ 1.0  │
│ 002    ┆ 2.0  │
│ 003    ┆ null │
└────────┴──────┘
""")

dm = raw.sdtm.assign("SEX", source="SEXN", ct_map={"1": "M", "2": "F"}).to_frame()
print(dm)
```

Output today (run at f9d546a):

```text
shape: (3, 3)
┌────────┬──────┬──────┐
│ SUBJID ┆ SEXN ┆ SEX  │
│ ---    ┆ ---  ┆ ---  │
│ str    ┆ f64  ┆ str  │
╞════════╪══════╪══════╡
│ 001    ┆ 1.0  ┆ 1.0  │
│ 002    ┆ 2.0  ┆ 2.0  │
│ 003    ┆ null ┆ null │
└────────┴──────┴──────┘
```

**Proposed solution.** The change goes in `src/fleet/core/_verb_mixin.py:1105` (the mapping) and `:1196-1197`
(the codelist check). Write a Float as SAS `BEST.` does: no `.0` end. The helper
`fleet.sdtm.utils.to_char` does this already for `IDVARVAL`.

```diff
 # _verb_mixin.py, _assign_impl, source path
 if ct_map:
-    text = pl.col(source).cast(pl.String)
+    dtype = self._lazy.collect_schema()[source]
+    text = to_char(pl.col(source), dtype)          # 1.0 -> "1", 1.5 -> "1.5"
     mapped = text.replace_strict(
-        {str(k): v for k, v in ct_map.items()}, default=text, return_dtype=pl.String
+        {_key_text(k): v for k, v in ct_map.items()}, default=text, return_dtype=pl.String
     )

+def _key_text(key: object) -> str:
+    # the same rule for a map key: 1.0 -> "1"
+    return str(int(key)) if isinstance(key, float) and key.is_integer() else str(key)
```

Use `_key_text` in `_warn_invalid_values` (line 1196-1197) too. `ae_aerel`
(`sdtm/namespace.py:783`) has the same cast and needs the same line.

Weakness: an unmapped Float value is now kept as `"9"`, not `"9.0"`. A study that wrote the
key `"1.0"` on purpose must change it to `"1"`. One line in the docstring must say so.

**Result once corrected.** The same call:

```python
dm = raw.sdtm.assign("SEX", source="SEXN", ct_map={"1": "M", "2": "F"}).to_frame()
```

Expected output (not run through Fleet; the frame is built with plain Polars):

```text
shape: (3, 3)
┌────────┬──────┬──────┐
│ SUBJID ┆ SEXN ┆ SEX  │
│ ---    ┆ ---  ┆ ---  │
│ str    ┆ f64  ┆ str  │
╞════════╪══════╪══════╡
│ 001    ┆ 1.0  ┆ M    │
│ 002    ┆ 2.0  ┆ F    │
│ 003    ┆ null ┆ null │
└────────┴──────┴──────┘
```

### SDTM-F02. High. `date`: a numeric SAS date becomes a year in `--DTC`, with no error

**The issue.**

1. A raw file holds the birth date as a SAS date number, for example `BRTHDT` = 5000
   (9 September 1973). The column has no SAS format, so the loader gives a number.
2. The programmer writes `date("BRTHDTC", source="BRTHDT")`.
3. Fleet reads the number as text. `"5000"` has four digits, so it is a valid ISO 8601 year.
   Fleet writes `BRTHDTC` = `"5000"`. No warning appears.
4. A five-digit number such as 12000 gives null with a warning. So only the SAS dates from
   1000 to 9999 pass with no message. These are the dates from 27 September 1962 to
   18 May 1987: the birth dates of most adult subjects.
5. This is wrong. ADR-0022 says: "A number raises. Every verb that reads a date (`.date()`,
   `duration`, `study_day`, ...)" stops with the SAS conversion. `study_day` and `duration`
   do stop on the same column. The `--DTC` path of `date()` does not.
6. Downstream: `BRTHDTC` is a year in the future. AGE from `BRTHDTC` is negative or null.
   Pinnacle 21 does not flag `"5000"`, because it is valid ISO 8601.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

raw = pl.from_repr("""\
┌────────┬────────┐
│ SUBJID ┆ BRTHDT │
│ ---    ┆ ---    │
│ str    ┆ i64    │
╞════════╪════════╡
│ 001    ┆ 5000   │
│ 002    ┆ 9000   │
│ 003    ┆ 12000  │
└────────┴────────┘
""")

dm = raw.sdtm.date("BRTHDTC", source="BRTHDT").to_frame()
print(dm)
```

Output today (run at f9d546a):

```text
shape: (3, 3)
┌────────┬────────┬─────────┐
│ SUBJID ┆ BRTHDT ┆ BRTHDTC │
│ ---    ┆ ---    ┆ ---     │
│ str    ┆ i64    ┆ str     │
╞════════╪════════╪═════════╡
│ 001    ┆ 5000   ┆ 5000    │
│ 002    ┆ 9000   ┆ 9000    │
│ 003    ┆ 12000  ┆ null    │
└────────┴────────┴─────────┘
/Users/aboutm/Code/Python/Fleet/.venv/lib/python3.12/site-packages/polars/expr/expr.py:5246: UserWarning: date('BRTHDTC'): 1 value(s) of BRTHDT are not ISO 8601 and could not be converted, so BRTHDTC is null for them (SDTMIG 3.4 section 4.4.1). Name the layout with format=. Values: ['12000']
  return function(sl[0], *args, **kwargs)
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:284` (start of `_dtc`). Call the check that
the other date verbs use, `fleet.core.dtc.refuse_number`.

```diff
 def _dtc(self, target: str, source: str, *, time: str | None, format: str | None) -> Self:
+    refuse_number(source, self._lazy.collect_schema().get(source), verb=f"date('{target}')")
     raw = pl.col(source)
```

Weakness: a raw column that holds dates as the integer `20240315` now stops too. The
programmer must cast it to text first (`pl.col("X").cast(pl.String)`). The docstring of
`date()` needs one line: a number raises for every target, `--DTC` included.

**Result once corrected.** The same call stops:

```text
DerivationError: date('BRTHDTC'): BRTHDT is a number (Int64), not a date, and Fleet does not guess
its origin. A SAS date counts days from 1960-01-01: convert it with
pl.date(1960, 1, 1) + pl.duration(days=pl.col('BRTHDT')). ...
```

This text is expected, not run. It is the text that `study_day` gives today for a number.

The programmer then states the origin. This call runs today:

```python
import polars as pl

import fleet  # noqa: F401

raw = pl.from_repr("""\
┌────────┬────────┐
│ SUBJID ┆ BRTHDT │
│ ---    ┆ ---    │
│ str    ┆ i64    │
╞════════╪════════╡
│ 001    ┆ 5000   │
│ 002    ┆ 9000   │
│ 003    ┆ 12000  │
└────────┴────────┘
""")

days = pl.duration(days=pl.col("BRTHDT"))
dm = (
    raw.with_columns((pl.date(1960, 1, 1) + days).alias("BRTHDT"))
    .sdtm.date("BRTHDTC", source="BRTHDT")
    .to_frame()
)
print(dm)
```

Output (run today):

```text
shape: (3, 3)
┌────────┬────────────┬────────────┐
│ SUBJID ┆ BRTHDT     ┆ BRTHDTC    │
│ ---    ┆ ---        ┆ ---        │
│ str    ┆ date       ┆ str        │
╞════════╪════════════╪════════════╡
│ 001    ┆ 1973-09-09 ┆ 1973-09-09 │
│ 002    ┆ 1984-08-22 ┆ 1984-08-22 │
│ 003    ┆ 1992-11-08 ┆ 1992-11-08 │
└────────┴────────────┴────────────┘
```

### SDTM-F03. Medium. `visit_map`: a wrong key in `tolerance=` means no limit, with no error

**The issue.**

1. TV has BASELINE on Day 1 and WEEK 4 on Day 29. The SAP window is 3 days before and after.
2. The programmer writes `tolerance={"before": 3, "afer": 3}`. The key `after` has a typo.
3. Fleet reads the keys with `tolerance.get("after", 999999)`. The key `afer` is not read.
   The limit after the planned day becomes 999999 days.
4. A visit on Day 10 is 9 days after BASELINE. It must be an unscheduled visit. Fleet gives
   `VISITNUM` 1, `VISIT` BASELINE. The warning for "no tolerance" does not appear, because a
   tolerance was given.
5. The same occurs with one key only: `tolerance={"before": 3}` has no upper limit. The
   docstring does not say so. `tolerance=3` stops with a Python `AttributeError`.
6. This is wrong because a wrong argument must stop the verb. SAS stops on an unknown option.
7. Downstream: the subject has two BASELINE records in SV. The SV key USUBJID + VISITNUM
   repeats (SDTMIG 3.4, SV). Each by-visit table counts the Day 10 record at BASELINE.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

sv = pl.from_repr("""\
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ SVSTDTC    ┆ RFSTDTC    │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ str        │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-10 ┆ 2024-01-01 │
└─────────┴────────────┴────────────┘
""")
tv = pl.from_repr("""\
┌──────────┬──────────┬─────────┐
│ VISITNUM ┆ VISIT    ┆ VISITDY │
│ ---      ┆ ---      ┆ ---     │
│ i64      ┆ str      ┆ i64     │
╞══════════╪══════════╪═════════╡
│ 1        ┆ BASELINE ┆ 1       │
│ 2        ┆ WEEK 4   ┆ 29      │
└──────────┴──────────┴─────────┘
""")

out = sv.sdtm.visit_map(
    "VISITNUM",
    "VISIT",
    date_col="SVSTDTC",
    planned_visits=tv,
    ref_date="RFSTDTC",
    tolerance={"before": 3, "afer": 3},
).to_frame()
print(out)
```

Output today (run at f9d546a):

```text
shape: (1, 5)
┌─────────┬────────────┬────────────┬──────────┬──────────┐
│ USUBJID ┆ SVSTDTC    ┆ RFSTDTC    ┆ VISITNUM ┆ VISIT    │
│ ---     ┆ ---        ┆ ---        ┆ ---      ┆ ---      │
│ str     ┆ str        ┆ str        ┆ i64      ┆ str      │
╞═════════╪════════════╪════════════╪══════════╪══════════╡
│ S1      ┆ 2024-01-10 ┆ 2024-01-01 ┆ 1        ┆ BASELINE │
└─────────┴────────────┴────────────┴──────────┴──────────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/_tdd_mixin.py:768-771`. Check the argument before use.

```diff
 if tolerance:
-    before = tolerance.get("before", 999999)
-    after = tolerance.get("after", 999999)
+    if not isinstance(tolerance, dict) or set(tolerance) - {"before", "after"}:
+        raise DerivationError(
+            f"{verb}: tolerance= is a dict with the keys 'before' and 'after' "
+            f"(study days), got {tolerance!r}."
+        )
+    before = tolerance.get("before", 999999)
+    after = tolerance.get("after", 999999)
```

Move the check to the start of the verb, so that it runs before the data are read.

Weakness: a one-sided window (`{"before": 3}`) stays legal and stays unlimited on the other
side. The docstring must say so. If the maintainer wants both keys to be necessary, each
existing call with one key stops.

**Result once corrected.** The call with the typo stops (expected, not run):

```text
DerivationError: visit_map(VISITNUM): tolerance= is a dict with the keys 'before' and 'after'
(study days), got {'before': 3, 'afer': 3}.
```

The correct call gives the unscheduled visit. This call runs today:

```python
import polars as pl

import fleet  # noqa: F401

sv = pl.from_repr("""\
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ SVSTDTC    ┆ RFSTDTC    │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ str        │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-10 ┆ 2024-01-01 │
└─────────┴────────────┴────────────┘
""")
tv = pl.from_repr("""\
┌──────────┬──────────┬─────────┐
│ VISITNUM ┆ VISIT    ┆ VISITDY │
│ ---      ┆ ---      ┆ ---     │
│ i64      ┆ str      ┆ i64     │
╞══════════╪══════════╪═════════╡
│ 1        ┆ BASELINE ┆ 1       │
│ 2        ┆ WEEK 4   ┆ 29      │
└──────────┴──────────┴─────────┘
""")

out = sv.sdtm.visit_map(
    "VISITNUM",
    "VISIT",
    date_col="SVSTDTC",
    planned_visits=tv,
    ref_date="RFSTDTC",
    tolerance={"before": 3, "after": 3},
).to_frame()
print(out)
```

Output (run today):

```text
shape: (1, 5)
┌─────────┬────────────┬────────────┬──────────┬─────────────────┐
│ USUBJID ┆ SVSTDTC    ┆ RFSTDTC    ┆ VISITNUM ┆ VISIT           │
│ ---     ┆ ---        ┆ ---        ┆ ---      ┆ ---             │
│ str     ┆ str        ┆ str        ┆ f64      ┆ str             │
╞═════════╪════════════╪════════════╪══════════╪═════════════════╡
│ S1      ┆ 2024-01-10 ┆ 2024-01-01 ┆ 1.1      ┆ UNSCHEDULED 1.1 │
└─────────┴────────────┴────────────┴──────────┴─────────────────┘
repro.py:25: UserWarning: visit_map(VISITNUM): 1 row(s) are outside every window and get an unscheduled number.
  out = sv.sdtm.visit_map(
```

### SDTM-F04. Medium. `baseline_flag`: a record with no time, or with the hour only, is read as 00:00

**The issue.**

1. The reference is `RFXSTDTC` = 2024-03-15. The last day before it is 2024-03-14.
2. Test SYSBP has two records on that day: VSSEQ 1 at `2024-03-14T06:00` and VSSEQ 2 with the
   date only (`2024-03-14`). Test PULSE has VSSEQ 1 at `2024-03-14T09:00` and VSSEQ 2 at
   `2024-03-14T10` (the hour only, which ISO 8601 and SDTMIG 3.4 section 4.4.1 allow).
3. Fleet builds one sort key: the date-time when the value has hours and minutes, else the
   date at 00:00. So the date-only record and the hour-only record are at midnight.
4. Fleet flags VSSEQ 1 for both tests. No tie warning appears.
5. This is wrong for PULSE: 10 o'clock is after 09:00, so VSSEQ 2 is the last value.
   It is not supported for SYSBP: the order of a timed record and an untimed record on one
   day is not known. ADR-0013 gives the rule for this case: a tie goes to the last record by
   `order_by`, default `--SEQ`, with a warning. `core/dtc.py` says that "nothing is invented"
   for a value with no time; here a time of 00:00 is invented.
6. Downstream: `VSLOBXFL` is on a different record than in a SAS program with
   `PROC SORT; BY USUBJID VSTESTCD VSDTC VSSEQ` and `LAST.`. ADaM BASE and CHG follow the
   flag, so the change-from-baseline tables differ.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ RFXSTDTC   │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-03-15 │
└─────────┴────────────┘
""")
vs = pl.from_repr("""\
┌─────────┬──────────┬───────┬──────────────────┬─────────┐
│ USUBJID ┆ VSTESTCD ┆ VSSEQ ┆ VSDTC            ┆ VSORRES │
│ ---     ┆ ---      ┆ ---   ┆ ---              ┆ ---     │
│ str     ┆ str      ┆ i64   ┆ str              ┆ str     │
╞═════════╪══════════╪═══════╪══════════════════╪═════════╡
│ S1      ┆ SYSBP    ┆ 1     ┆ 2024-03-14T06:00 ┆ 120     │
│ S1      ┆ SYSBP    ┆ 2     ┆ 2024-03-14       ┆ 122     │
│ S1      ┆ PULSE    ┆ 1     ┆ 2024-03-14T09:00 ┆ 60      │
│ S1      ┆ PULSE    ┆ 2     ┆ 2024-03-14T10    ┆ 64      │
└─────────┴──────────┴───────┴──────────────────┴─────────┘
""")

out = (
    vs.sdtm.pin("DM", dm)
    .baseline_flag("VSLOBXFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
    .to_frame()
)
print(out)
```

Output today (run at f9d546a):

```text
shape: (4, 6)
┌─────────┬──────────┬───────┬──────────────────┬─────────┬──────────┐
│ USUBJID ┆ VSTESTCD ┆ VSSEQ ┆ VSDTC            ┆ VSORRES ┆ VSLOBXFL │
│ ---     ┆ ---      ┆ ---   ┆ ---              ┆ ---     ┆ ---      │
│ str     ┆ str      ┆ i64   ┆ str              ┆ str     ┆ str      │
╞═════════╪══════════╪═══════╪══════════════════╪═════════╪══════════╡
│ S1      ┆ SYSBP    ┆ 1     ┆ 2024-03-14T06:00 ┆ 120     ┆ Y        │
│ S1      ┆ SYSBP    ┆ 2     ┆ 2024-03-14       ┆ 122     ┆ null     │
│ S1      ┆ PULSE    ┆ 1     ┆ 2024-03-14T09:00 ┆ 60      ┆ Y        │
│ S1      ┆ PULSE    ┆ 2     ┆ 2024-03-14T10    ┆ 64      ┆ null     │
└─────────┴──────────┴───────┴──────────────────┴─────────┴──────────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:590-622`. Select in two steps: the last
date first, then the time, and use the time only when each record of that date has one.

```diff
-key = pl.coalesce(time, day.cast(pl.Datetime("us")))
+# hour-only text ("T10") is read as 10:00 for the order only
+clock = pl.coalesce(time, hour_only_part(pl.col(date_col)))
 df = df.with_row_index("__bl_row__").with_columns(
-    pl.when(eligible).then(key).alias("__bl_key__"),
+    pl.when(eligible).then(day).alias("__bl_day__"),
+    pl.when(eligible).then(clock).alias("__bl_clock__"),
 )
 last_day = (
-    df.filter(pl.col("__bl_key__").is_not_null())
-    .filter(pl.col("__bl_key__") == pl.col("__bl_key__").max().over(grp_keys))
-    .sort(["__bl_key__", *tie_cols, "__bl_row__"], descending=True, nulls_last=True)
+    df.filter(pl.col("__bl_day__") == pl.col("__bl_day__").max().over(grp_keys))
+    # a group where one record of the last day has no time: the time is not used
+    .with_columns(
+        pl.when(pl.col("__bl_clock__").is_not_null().all().over(grp_keys))
+        .then(pl.col("__bl_clock__"))
+        .alias("__bl_clock__")
+    )
+    .filter(pl.col("__bl_clock__").eq_missing(pl.col("__bl_clock__").max().over(grp_keys)))
+    .sort([*tie_cols, "__bl_row__"], descending=True, nulls_last=True)
     .group_by(grp_keys, maintain_order=True)
```

`hour_only_part` is a new small reader in `core/dtc.py` (date plus the hour of `time_groups`).

Weakness: a group with mixed precision on the last day now gets the tie warning and the
`--SEQ` rule, so some flags move from the timed record to the last `--SEQ`. ADR-0013 needs
one line for mixed precision.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars):

```text
shape: (4, 6)
┌─────────┬──────────┬───────┬──────────────────┬─────────┬──────────┐
│ USUBJID ┆ VSTESTCD ┆ VSSEQ ┆ VSDTC            ┆ VSORRES ┆ VSLOBXFL │
│ ---     ┆ ---      ┆ ---   ┆ ---              ┆ ---     ┆ ---      │
│ str     ┆ str      ┆ i64   ┆ str              ┆ str     ┆ str      │
╞═════════╪══════════╪═══════╪══════════════════╪═════════╪══════════╡
│ S1      ┆ SYSBP    ┆ 1     ┆ 2024-03-14T06:00 ┆ 120     ┆ null     │
│ S1      ┆ SYSBP    ┆ 2     ┆ 2024-03-14       ┆ 122     ┆ Y        │
│ S1      ┆ PULSE    ┆ 1     ┆ 2024-03-14T09:00 ┆ 60      ┆ null     │
│ S1      ┆ PULSE    ┆ 2     ┆ 2024-03-14T10    ┆ 64      ┆ Y        │
└─────────┴──────────┴───────┴──────────────────┴─────────┴──────────┘
```

Expected warning for SYSBP (the text that the verb gives today for a tie):

```text
UserWarning: baseline_flag('VSLOBXFL'): 1 group(s) have more than one record with a result on the
last date and time before the reference. The flag goes to the last VSSEQ; pass order_by= to state
the SAP rule.
```

### SDTM-F05. Medium. `flag_relative`: a missing `order_by` value sorts first; `flag_first` and `flag_last` sort it last

**The issue.**

1. A response dataset has three records for one subject: SD on 2024-01-01, PD on 2024-02-01,
   and SD with a missing date.
2. The programmer flags the records up to the first PD:
   `flag_relative("ANL02FL", when="before", condition=AVALC == "PD", order_by="ADT")`.
3. Fleet sorts with a Polars window. Polars puts a missing value first. So the record with
   no date is "before PD" and gets `Y`.
4. In the same chain, `flag_last("LASTFL", order_by="ADT")` puts the missing date last and
   flags that record as the last one. The two verbs use two orders on the same column.
5. This is wrong by the rules that Fleet cites. The docstring of `flag_relative` cites admiral
   `derive_var_relative_flag`. admiral sorts with `dplyr::arrange`, which puts NA last.
   ADR-0020 decided "a missing value sorts last" and ADR-0023 says: "The flag verbs follow
   admiral (ADR-0020)". The docstring of `flag_relative` does not state another rule.
6. A second point: when two records tie on `order_by`, the result follows the input order.
   The docstring says so for `first`/`last`, not for this mode.
7. Downstream: a record with no date is in the "up to progression" analysis set. An admiral
   QC program leaves it out. In SDTM use, a record with a missing `--DTC` gets a flag that a
   reviewer cannot explain.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

rs = pl.from_repr("""\
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ S1      ┆ 2024-01-01 ┆ SD    │
│ S1      ┆ 2024-02-01 ┆ PD    │
│ S1      ┆ null       ┆ SD    │
└─────────┴────────────┴───────┘
""")

out = (
    rs.sdtm.flag_relative(
        "ANL02FL", when="before", condition=pl.col("AVALC") == "PD", order_by="ADT"
    )
    .flag_last("LASTFL", order_by="ADT")
    .to_frame()
)
print(out)
```

Output today (run at f9d546a):

```text
shape: (3, 5)
┌─────────┬────────────┬───────┬─────────┬────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ ANL02FL ┆ LASTFL │
│ ---     ┆ ---        ┆ ---   ┆ ---     ┆ ---    │
│ str     ┆ date       ┆ str   ┆ str     ┆ str    │
╞═════════╪════════════╪═══════╪═════════╪════════╡
│ S1      ┆ 2024-01-01 ┆ SD    ┆ Y       ┆ null   │
│ S1      ┆ 2024-02-01 ┆ PD    ┆ Y       ┆ null   │
│ S1      ┆ null       ┆ SD    ┆ Y       ┆ Y      │
└─────────┴────────────┴───────┴─────────┴────────┘
```

**Proposed solution.** The change goes in `src/fleet/core/_flag_mixin.py:800-818` (`_flag_relative`). Use the order
that `_flag_ranked` uses at line 674-678: `is_null()` before each key, then the row position.

```diff
+null_keys = [
+    k for c in order_cols for k in (pl.col(c).is_null(), pl.col(c))
+]
 expr = (
     pl.when(landmark.is_null())
     ...
-    .over(grps, order_by=[pl.col(c) for c in order_cols])
+    .over(grps, order_by=[*null_keys, pl.int_range(pl.len())])
     .alias(target)
 )
```

Add one sentence to the docstring: a missing value sorts last, and a tie keeps input order.

Weakness: a study that used the SAS order (missing first) on purpose gets other flags on
records with a missing key. `where=`-style control does not exist in this mode, so the
release note must name the change.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars):

```text
shape: (3, 5)
┌─────────┬────────────┬───────┬─────────┬────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ ANL02FL ┆ LASTFL │
│ ---     ┆ ---        ┆ ---   ┆ ---     ┆ ---    │
│ str     ┆ date       ┆ str   ┆ str     ┆ str    │
╞═════════╪════════════╪═══════╪═════════╪════════╡
│ S1      ┆ 2024-01-01 ┆ SD    ┆ Y       ┆ null   │
│ S1      ┆ 2024-02-01 ┆ PD    ┆ Y       ┆ null   │
│ S1      ┆ null       ┆ SD    ┆ null    ┆ Y      │
└─────────┴────────────┴───────┴─────────┴────────┘
```

### SDTM-F06. Medium. `date`: a date-time source gives six fraction digits in `--DTC`

**The issue.**

1. A raw Excel or Parquet file gives the dose date-time as a Polars `Datetime` column.
2. The programmer writes `date("EXSTDTC", source="EXSTDTM")`.
3. Fleet casts the column to text. Polars writes microseconds, so 10:30:05 becomes
   `2024-03-15T10:30:05.000000`. A value at midnight becomes `2024-03-15T00:00:00.000000`.
4. This is wrong. SDTMIG 3.4 section 4.4.1 says that a `--DTC` value holds only the
   precision that was collected. The EDC collected seconds, not microseconds. ADR-0022 says
   that a `pl.Datetime` source is read "as its ISO 8601 text"; the six zeros are not part of
   that decision. `fleet.sdtm.utils.to_char` writes `%Y-%m-%dT%H:%M:%S` for the same type.
5. Downstream: the value has 26 characters, not 19. A QC compare against a SAS program
   (`PUT(dtm, E8601DT.)`) differs on each row. The define length of `EXSTDTC` grows.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

raw = pl.from_repr("""\
┌─────────┬─────────────────────┐
│ USUBJID ┆ EXSTDTM             │
│ ---     ┆ ---                 │
│ str     ┆ datetime[μs]        │
╞═════════╪═════════════════════╡
│ S1      ┆ 2024-03-15 10:30:05 │
│ S2      ┆ 2024-03-15 00:00:00 │
└─────────┴─────────────────────┘
""")

ex = raw.sdtm.date("EXSTDTC", source="EXSTDTM").to_frame()
print(ex)
```

Output today (run at f9d546a):

```text
shape: (2, 3)
┌─────────┬─────────────────────┬────────────────────────────┐
│ USUBJID ┆ EXSTDTM             ┆ EXSTDTC                    │
│ ---     ┆ ---                 ┆ ---                        │
│ str     ┆ datetime[μs]        ┆ str                        │
╞═════════╪═════════════════════╪════════════════════════════╡
│ S1      ┆ 2024-03-15 10:30:05 ┆ 2024-03-15T10:30:05.000000 │
│ S2      ┆ 2024-03-15 00:00:00 ┆ 2024-03-15T00:00:00.000000 │
└─────────┴─────────────────────┴────────────────────────────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:286` (`_dtc`). Format a temporal source
before the text rules run.

```diff
-raw = pl.col(source)
+dtype = self._lazy.collect_schema().get(source)
+raw = pl.col(source)
+if isinstance(dtype, pl.Datetime):
+    raw = raw.dt.strftime("%Y-%m-%dT%H:%M:%S")
+elif dtype == pl.Date:
+    raw = raw.dt.strftime("%Y-%m-%d")
```

Weakness: a real fraction of a second is cut, and the offset of a time-zone-aware column is
not written. A date-only value stored as a date-time still shows `T00:00:00`, because Fleet
cannot know that the time was not collected. Add one line to ADR-0022 for these three points.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars `dt.strftime`):

```text
shape: (2, 3)
┌─────────┬─────────────────────┬─────────────────────┐
│ USUBJID ┆ EXSTDTM             ┆ EXSTDTC             │
│ ---     ┆ ---                 ┆ ---                 │
│ str     ┆ datetime[μs]        ┆ str                 │
╞═════════╪═════════════════════╪═════════════════════╡
│ S1      ┆ 2024-03-15 10:30:05 ┆ 2024-03-15T10:30:05 │
│ S2      ┆ 2024-03-15 00:00:00 ┆ 2024-03-15T00:00:00 │
└─────────┴─────────────────────┴─────────────────────┘
```

### SDTM-F07. Medium. `visit_map`: two DM rows for one subject: the first `RFSTDTC` is used, with no message

**The issue.**

1. The pinned DM has two rows for subject S1, with `RFSTDTC` 2024-01-10 and 2024-02-01.
   This is a data error (for example a screen failure that was enrolled again).
2. The programmer writes `pin("DM", dm)` and `visit_map(..., ref_date="RFSTDTC")`.
3. Fleet keeps the first DM row of each subject (`unique(subset=key, keep="first")`) and
   computes the study day from 2024-01-10. No message appears.
4. This is wrong by ADR-0032: a reference frame with two different values for one key stops
   the verb. `study_day` and `baseline_flag` stop on the same pin with the text
   "DM has more than one row for 1 value(s) of USUBJID".
5. Downstream: `VISITNUM` depends on the row order of DM. If DM is sorted in another way,
   each visit of the subject moves. `--DY` from `study_day` stops while `VISITNUM` passes, so
   the two variables do not come from the same rule.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ RFSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-10 │
│ S1      ┆ 2024-02-01 │
└─────────┴────────────┘
""")
sv = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ SVSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-10 │
│ S1      ┆ 2024-02-07 │
└─────────┴────────────┘
""")
tv = pl.from_repr("""\
┌──────────┬──────────┬─────────┐
│ VISITNUM ┆ VISIT    ┆ VISITDY │
│ ---      ┆ ---      ┆ ---     │
│ i64      ┆ str      ┆ i64     │
╞══════════╪══════════╪═════════╡
│ 1        ┆ BASELINE ┆ 1       │
│ 2        ┆ WEEK 4   ┆ 29      │
└──────────┴──────────┴─────────┘
""")

out = (
    sv.sdtm.pin("DM", dm)
    .visit_map(
        "VISITNUM",
        "VISIT",
        date_col="SVSTDTC",
        planned_visits=tv,
        ref_date="RFSTDTC",
        tolerance={"before": 3, "after": 3},
    )
    .to_frame()
)
print(out)
```

Output today (run at f9d546a):

```text
shape: (2, 4)
┌─────────┬────────────┬──────────┬──────────┐
│ USUBJID ┆ SVSTDTC    ┆ VISITNUM ┆ VISIT    │
│ ---     ┆ ---        ┆ ---      ┆ ---      │
│ str     ┆ str        ┆ i64      ┆ str      │
╞═════════╪════════════╪══════════╪══════════╡
│ S1      ┆ 2024-01-10 ┆ 1        ┆ BASELINE │
│ S1      ┆ 2024-02-07 ┆ 2        ┆ WEEK 4   │
└─────────┴────────────┴──────────┴──────────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/_tdd_mixin.py:824-829` (`_visit_map_study_day`). Use the
helper that `study_day` uses, `fleet.core.joins.refuse_repeated_keys`.

```diff
-ref = df.join(
-    source.select(*key, ref_date).unique(subset=key, keep="first"),
+slim = refuse_repeated_keys("visit_map()", source.select(*key, ref_date), key, source=pin)
+ref = df.join(
+    slim,
     on=key,
     how="left",
     nulls_equal=True,
 ).sort("__row_idx__")
```

Weakness: a study that passed with a duplicate DM now stops until DM is corrected. Rows
that repeat with the same `RFSTDTC` still pass, as in `study_day`.

**Result once corrected.** The same call stops (expected, not run; the text that `study_day` gives today):

```text
DerivationError: visit_map(): DM has more than one row for 1 value(s) of USUBJID (USUBJID=S1).
DM must hold one row per USUBJID.
```

### SDTM-F08. Low. `date`: the warning for an unreadable date is given several times when `time=` is used

**The issue.**

1. The docstring of `date()` says that a value that is not ISO 8601 becomes null "with one
   warning at collect".
2. The programmer writes `date("EXSTDTC", source="EXSTDAT", time="EXSTTIM")`. One raw date
   is `UNK`.
3. Fleet puts the check of the date text inside the expression. The time step uses that
   expression at several places, so Polars runs the check several times.
4. With all warnings recorded (`warnings.simplefilter("always")`, which `pytest` and a
   logging setup use), the same warning comes 6 times for one value. Two chained `date()`
   calls with `time=` gave 17 in my first run.
5. With the default Python filter the user sees the text once, because Python hides a
   repeated warning from one code line. So the defect shows in test logs and run logs, not
   on a plain console.
6. Downstream: a run log that counts warnings shows 6 problems for 1 value. A reviewer
   cannot compare the count with the data.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

import warnings

raw = pl.from_repr("""\
┌─────────┬────────────┬─────────┐
│ USUBJID ┆ EXSTDAT    ┆ EXSTTIM │
│ ---     ┆ ---        ┆ ---     │
│ str     ┆ str        ┆ str     │
╞═════════╪════════════╪═════════╡
│ S1      ┆ UNK        ┆ 08:00   │
│ S2      ┆ 2024-01-01 ┆ 09:00   │
└─────────┴────────────┴─────────┘
""")

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    ex = raw.sdtm.date("EXSTDTC", source="EXSTDAT", time="EXSTTIM").to_frame()
print(ex)
print("number of warnings:", len(caught))
print("different texts:", len({str(w.message) for w in caught}))
```

Output today (run at f9d546a):

```text
shape: (2, 4)
┌─────────┬────────────┬─────────┬──────────────────┐
│ USUBJID ┆ EXSTDAT    ┆ EXSTTIM ┆ EXSTDTC          │
│ ---     ┆ ---        ┆ ---     ┆ ---              │
│ str     ┆ str        ┆ str     ┆ str              │
╞═════════╪════════════╪═════════╪══════════════════╡
│ S1      ┆ UNK        ┆ 08:00   ┆ null             │
│ S2      ┆ 2024-01-01 ┆ 09:00   ┆ 2024-01-01T09:00 │
└─────────┴────────────┴─────────┴──────────────────┘
number of warnings: 6
different texts: 1
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:309-334` (`_dtc`). Compute the date text
once in a scratch column, and let the time step read that column.

```diff
 value = warn_on_collect(text, given & text.is_null(), ..., dtype=pl.String, shown=...)
 if time is not None:
+    staged = self._with_lazy(self._lazy.with_columns(value.alias("__dtc_date__")))
+    date_text = pl.col("__dtc_date__")
     raw_time = pl.lit(time) if TIME_LITERAL.match(time) else pl.col(time)
     value = warn_on_collect(
-        dtc_with_time(value, raw, raw_time),
+        dtc_with_time(date_text, raw, raw_time),
         bad_time(raw_time),
         ...
     )
+    out = staged._chain(value.alias(target), verb="date")
+    return out._with_lazy(out._lazy.drop("__dtc_date__"))
 return self._chain(value.alias(target), verb="date")
```

Weakness: the lineage node of the target then names the scratch column as a source. The
same repair as in `_flag_relative` (replace the scratch name with the real roots) is
necessary.

**Result once corrected.** The same call. Expected last lines (not run):

```text
number of warnings: 1
different texts: 1
```

The frame does not change.

### SDTM-F09. Low. `export_supp`: a domain with 0 records stops with "RDOMAIN is unknown"

**The issue.**

1. A study has no adverse event yet (an early data cut), so the AE frame has 0 rows.
2. The program is the same as for each cut: `nsv(...)` and then `export_supp(idvar="AESEQ")`.
3. Fleet reads RDOMAIN from the values of the `DOMAIN` column. A frame with 0 rows has no
   value, so Fleet stops: "RDOMAIN is unknown, because the frame has no DOMAIN value".
4. This is wrong. The frame has a `DOMAIN` column, and an empty SUPPAE is a legal result.
   The verb already returns an empty SUPP frame for `qualifiers={}`. All other SDTM verbs
   that I ran pass a 0-row frame.
5. Downstream: the study run stops at the first data cut with an empty domain. The
   programmer must add `domain="AE"` to a call that worked on the previous cut.

Note: `export_supp` is a terminal verb. It returns the SUPP frame, so the chain has no
`.to_frame()`.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.DataFrame(
    schema={
        "STUDYID": pl.String,
        "DOMAIN": pl.String,
        "USUBJID": pl.String,
        "AESEQ": pl.Int64,
        "AETRTEM": pl.String,
    }
)

try:
    suppae = ae.sdtm.nsv(
        "AETRTEM", source="AETRTEM", label="Treatment Emergent Flag"
    ).export_supp(idvar="AESEQ")
    print(suppae)
except Exception as err:
    print(type(err).__name__ + ":", err)
```

Output today (run at f9d546a):

```text
DerivationError: export_supp(): RDOMAIN is unknown, because the frame has no DOMAIN value. Pass domain=.
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:1121-1139`. Return the empty SUPP frame
when the frame has no row, after the metadata checks.

```diff
 df = self._lazy.collect()
+_check_supp_meta(meta)
+if df.height == 0:
+    # no parent record, so no SUPP record: a legal empty SUPP--
+    return pl.DataFrame(schema=dict.fromkeys(_SUPP_COLUMNS, pl.String))
 domains = (
     df["DOMAIN"].drop_nulls().unique().sort().to_list() if "DOMAIN" in df.columns else []
 )
```

Weakness: with 0 rows, a wrong `idvar` name or a qualifier that is not a column is not
reported on that cut. Keep the column checks (lines 1146-1154) before the new return to
prevent this.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars):

```text
shape: (0, 10)
┌─────────┬─────────┬─────────┬───────┬──────────┬──────┬────────┬──────┬───────┬───────┐
│ STUDYID ┆ RDOMAIN ┆ USUBJID ┆ IDVAR ┆ IDVARVAL ┆ QNAM ┆ QLABEL ┆ QVAL ┆ QORIG ┆ QEVAL │
│ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---      ┆ ---  ┆ ---    ┆ ---  ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ str     ┆ str   ┆ str      ┆ str  ┆ str    ┆ str  ┆ str   ┆ str   │
╞═════════╪═════════╪═════════╪═══════╪══════════╪══════╪════════╪══════╪═══════╪═══════╡
└─────────┴─────────┴─────────┴───────┴──────────┴──────┴────────┴──────┴───────┴───────┘
```

### SDTM-F10. Low. `export_supp`: records that a SUPP-- dataset cannot hold are written with no message

**The issue.**

The verb checks QNAM and QLABEL, but not the values. Five sub-cases give a SUPP record that
is wrong, with no error and no warning.

1. **Missing IDVARVAL.** A parent record has a null `AESEQ`. Fleet writes a SUPP record
   with `IDVAR` = AESEQ and a null `IDVARVAL`. SDTMIG 3.4 section 8.4: IDVARVAL is the value
   of IDVAR in the parent record. A SUPP record with no IDVARVAL cannot be merged back.
2. **Repeated parent key.** Two parent records have the same USUBJID and AESEQ. Fleet writes
   two SUPP records with the same key and QNAM. The SUPPQUAL key (STUDYID, RDOMAIN, USUBJID,
   IDVAR, IDVARVAL, QNAM) must be unique.
3. **Boolean qualifier.** A `pl.Boolean` column gives QVAL `true` or `false`. SAS has no
   Boolean type, and a flag in SDTM is `Y` or `N` (codelist NY).
4. **Date-time qualifier.** The fraction of a second is cut.
5. **Very large or small Float.** QVAL is in e-notation with a sign (`1e+16`, `1e-7`). SAS
   `BEST.` writes `1E16`.

Downstream: sub-cases 1 and 2 give Pinnacle 21 findings on SUPPAE and a merge in ADaM that
loses or doubles the qualifier. Sub-case 3 gives a QC difference on each record.

Note: `export_supp` is a terminal verb. It returns the SUPP frame, so the chain has no
`.to_frame()`.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌─────────┬────────┬─────────┬───────┬─────────┬───────┐
│ STUDYID ┆ DOMAIN ┆ USUBJID ┆ AESEQ ┆ AETOXGR ┆ AESI  │
│ ---     ┆ ---    ┆ ---     ┆ ---   ┆ ---     ┆ ---   │
│ str     ┆ str    ┆ str     ┆ i64   ┆ str     ┆ bool  │
╞═════════╪════════╪═════════╪═══════╪═════════╪═══════╡
│ X       ┆ AE     ┆ S1      ┆ 1     ┆ 2       ┆ true  │
│ X       ┆ AE     ┆ S1      ┆ 1     ┆ 3       ┆ false │
│ X       ┆ AE     ┆ S2      ┆ null  ┆ 1       ┆ true  │
└─────────┴────────┴─────────┴───────┴─────────┴───────┘
""")

suppae = (
    ae.sdtm.nsv("AETOXGR", source="AETOXGR", label="Toxicity Grade")
    .nsv("AESI", source="AESI", label="AE of Special Interest")
    .export_supp(idvar="AESEQ")
)
print(suppae.select("USUBJID", "IDVAR", "IDVARVAL", "QNAM", "QVAL"))
```

Output today (run at f9d546a):

```text
shape: (6, 5)
┌─────────┬───────┬──────────┬─────────┬───────┐
│ USUBJID ┆ IDVAR ┆ IDVARVAL ┆ QNAM    ┆ QVAL  │
│ ---     ┆ ---   ┆ ---      ┆ ---     ┆ ---   │
│ str     ┆ str   ┆ str      ┆ str     ┆ str   │
╞═════════╪═══════╪══════════╪═════════╪═══════╡
│ S1      ┆ AESEQ ┆ 1        ┆ AETOXGR ┆ 2     │
│ S1      ┆ AESEQ ┆ 1        ┆ AETOXGR ┆ 3     │
│ S2      ┆ AESEQ ┆ null     ┆ AETOXGR ┆ 1     │
│ S1      ┆ AESEQ ┆ 1        ┆ AESI    ┆ true  │
│ S1      ┆ AESEQ ┆ 1        ┆ AESI    ┆ false │
│ S2      ┆ AESEQ ┆ null     ┆ AESI    ┆ true  │
└─────────┴───────┴──────────┴─────────┴───────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py`, after line 1159 (the `idvar` checks) and
in `fleet/sdtm/utils.py:60-66` (`to_char`).

```diff
+if idvar is not None:
+    used = df.filter(pl.any_horizontal(pl.col(c).is_not_null() for c in qual_cols))
+    if used[idvar].null_count():
+        raise DerivationError(
+            f"export_supp(): {used[idvar].null_count()} record(s) with a qualifier have "
+            f"no {idvar}. IDVARVAL is the value of IDVAR (SDTMIG 3.4 section 8.4)."
+        )
+    refuse_repeated_keys("export_supp()", used, ["USUBJID", idvar], source=rdomain)
+booleans = [c for c in qual_cols if df.schema[c] == pl.Boolean]
+if booleans:
+    raise DerivationError(
+        f"export_supp(): {booleans} are Boolean. A SUPP-- flag is text: map it to "
+        "'Y'/'N' with case_when first."
+    )
```

Other sub-cases (expected values are not run):

| Call | Today | Once corrected |
| --- | --- | --- |
| `nsv` on a `Datetime` 10:30:15.5 | QVAL `2024-01-01T10:30:15` | QVAL `2024-01-01T10:30:15.5` |
| `nsv` on a Float `1e16` | QVAL `1e+16` | QVAL `10000000000000000` |
| `nsv` on a Float `1e-7` | QVAL `1e-7` | QVAL `0.0000001` |

For these three, change `to_char`: write the fraction of a `Datetime` when it is not zero,
and write a Float in fixed notation up to 15 significant digits.

Weakness: a study that exported a Boolean qualifier before now stops. The check of the
repeated key reads the frame one more time.

**Result once corrected.** The same call stops on the first problem (expected, not run):

```text
DerivationError: export_supp(): 1 record(s) with a qualifier have no AESEQ. IDVARVAL is the value
of IDVAR (SDTMIG 3.4 section 8.4).
```

When AESEQ is 1, 2, 1 and AESI is `Y`/`N` text, the expected output is (not run through Fleet; built with plain Polars):

```text
shape: (6, 5)
┌─────────┬───────┬──────────┬─────────┬──────┐
│ USUBJID ┆ IDVAR ┆ IDVARVAL ┆ QNAM    ┆ QVAL │
│ ---     ┆ ---   ┆ ---      ┆ ---     ┆ ---  │
│ str     ┆ str   ┆ str      ┆ str     ┆ str  │
╞═════════╪═══════╪══════════╪═════════╪══════╡
│ S1      ┆ AESEQ ┆ 1        ┆ AETOXGR ┆ 2    │
│ S1      ┆ AESEQ ┆ 2        ┆ AETOXGR ┆ 3    │
│ S2      ┆ AESEQ ┆ 1        ┆ AETOXGR ┆ 1    │
│ S1      ┆ AESEQ ┆ 1        ┆ AESI    ┆ Y    │
│ S1      ┆ AESEQ ┆ 2        ┆ AESI    ┆ N    │
│ S2      ┆ AESEQ ┆ 1        ┆ AESI    ┆ Y    │
└─────────┴───────┴──────────┴─────────┴──────┘
```

### SDTM-F11. Low. `study_day`: a `--DTC` value with a trailing blank gives a null study day, with no warning

**The issue.**

1. A date column comes from a tool that pads character values with blanks (a fixed-width
   export, or a database CHAR column). `AESTDTC` holds `"2024-03-15 "` with one blank at the
   end.
2. The programmer writes `study_day("AESTDY", date_col="AESTDTC")`.
3. The reader in `core/dtc.py` wants the date at the start and then `T` or the end of the
   text. The blank is neither, so the date part is null. `AESTDY` is null. No warning.
4. This is wrong for a SAS programmer: SAS ignores trailing blanks in each character
   comparison and in `INPUT(AESTDTC, E8601DA.)`. The `date()` verb of Fleet also removes
   the blanks. Only the readers of existing `--DTC` text do not.
5. The same reader serves `duration`, `baseline_flag`, `epoch_assign` and `visit_map`, so
   each of them gives null for such a value.
6. Downstream: `--DY` is missing for each record of the padded column. P21 reports the
   missing study day (SD1086 family), but the cause is not visible in the data listing.

The input uses `pl.DataFrame`, because `pl.from_repr` cannot hold a trailing blank.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.DataFrame(
    {
        "USUBJID": ["S1", "S1"],
        "AESTDTC": ["2024-03-15 ", "2024-03-16"],
        "RFSTDTC": ["2024-03-15", "2024-03-15"],
    }
)

out = ae.sdtm.study_day("AESTDY", date_col="AESTDTC").to_frame()
print(out)
```

Output today (run at f9d546a):

```text
shape: (2, 4)
┌─────────┬─────────────┬────────────┬────────┐
│ USUBJID ┆ AESTDTC     ┆ RFSTDTC    ┆ AESTDY │
│ ---     ┆ ---         ┆ ---        ┆ ---    │
│ str     ┆ str         ┆ str        ┆ i64    │
╞═════════╪═════════════╪════════════╪════════╡
│ S1      ┆ 2024-03-15  ┆ 2024-03-15 ┆ null   │
│ S1      ┆ 2024-03-16  ┆ 2024-03-15 ┆ 2      │
└─────────┴─────────────┴────────────┴────────┘
```

**Proposed solution.** The change goes in `src/fleet/core/dtc.py:66` (`date_part`) and `:87` (`time_groups`).
Remove the blanks at both ends before the pattern.

```diff
 def date_part(dtc: pl.Expr) -> pl.Expr:
-    return dtc.str.extract(_DATE, 1).str.to_date("%Y-%m-%d", strict=False)
+    return dtc.str.strip_chars().str.extract(_DATE, 1).str.to_date("%Y-%m-%d", strict=False)

 def time_groups(dtc: pl.Expr) -> pl.Expr:
-    return dtc.str.extract_groups(_TIME).struct.rename_fields([...])
+    return dtc.str.strip_chars().str.extract_groups(_TIME).struct.rename_fields([...])
```

Weakness: the column itself keeps the blank, so `fleet.compare` and the define length still
see it. `is_iso8601` should keep its strict rule, so that validation still reports the value.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars):

```text
shape: (2, 4)
┌─────────┬─────────────┬────────────┬────────┐
│ USUBJID ┆ AESTDTC     ┆ RFSTDTC    ┆ AESTDY │
│ ---     ┆ ---         ┆ ---        ┆ ---    │
│ str     ┆ str         ┆ str        ┆ i64    │
╞═════════╪═════════════╪════════════╪════════╡
│ S1      ┆ 2024-03-15  ┆ 2024-03-15 ┆ 1      │
│ S1      ┆ 2024-03-16  ┆ 2024-03-15 ┆ 2      │
└─────────┴─────────────┴────────────┴────────┘
```

### SDTM-F12. Low. `date, study_day, baseline_flag and 8 more`: a wrong argument gives a raw Polars or Python error

**The issue.**

Most Fleet verbs check their arguments and stop with a `DerivationError` that names the
verb, the wrong column and the columns of the frame, with a "did you mean" hint. `assign`,
`seq`, `keep`, `merge` and `flag_first` do this. The calls below do not. The programmer gets
a Polars error, or a Python `KeyError`, that does not name the verb. Some messages show
scratch columns of Fleet (`__pin_RFSTDTC__`, `__bl_row__`) that are not in the user frame.

This is not a wrong value. It is a maintainability defect: a beginner in Python cannot find
the wrong argument from the message. SAS writes "ERROR: Variable ZZ not found" with the
step that failed.

The code shows the three most frequent cases: a typo in `source=` of `date()`, a pinned DM
that does not hold the reference column, and a typo in `date_col=` of `baseline_flag`.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌─────────┬────────────┬──────────┬────────────┐
│ USUBJID ┆ AESTDAT    ┆ AETERM   ┆ RFDT       │
│ ---     ┆ ---        ┆ ---      ┆ ---        │
│ str     ┆ str        ┆ str      ┆ str        │
╞═════════╪════════════╪══════════╪════════════╡
│ S1      ┆ 2024-03-20 ┆ HEADACHE ┆ 2024-03-15 │
└─────────┴────────────┴──────────┴────────────┘
""")
dm = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ RFXSTDTC   │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-03-15 │
└─────────┴────────────┘
""")

calls = {
    "date, wrong source": lambda: ae.sdtm.date("AESTDTC", source="AESTDAT_").to_frame(),
    "study_day, DM has no RFSTDTC": lambda: ae.sdtm.pin("DM", dm)
    .study_day("AESTDY", date_col="AESTDAT")
    .to_frame(),
    "baseline_flag, wrong date_col": lambda: ae.sdtm.baseline_flag(
        "AEBLFL", date_col="AESTDTC_", testcd_col=None, ref_col="RFDT", result_col="AETERM"
    ).to_frame(),
}
for name, call in calls.items():
    try:
        call()
    except Exception as err:
        print(name, "->", type(err).__name__ + ":", str(err).splitlines()[0])
```

Output today (run at f9d546a):

```text
date, wrong source -> ColumnNotFoundError: unable to find column "AESTDAT_"; valid columns: ["USUBJID", "AESTDAT", "AETERM", "RFDT"]
study_day, DM has no RFSTDTC -> ColumnNotFoundError: "RFSTDTC" not found
baseline_flag, wrong date_col -> KeyError: 'AESTDTC_'
```

**Proposed solution.** One pattern repairs each case: call `self._require_columns(...)` (it exists in
`core/_verb_mixin.py:560`) at the start of the verb, before a collect or a join.

```diff
 # sdtm/namespace.py:284, _dtc
+self._require_columns(f"date('{target}')", [source])
 raw = pl.col(source)

 # core/_verb_mixin.py:2120, study_day, join path
+self._require_columns(f"study_day('{target}')", [date_col, *join_key])
+require_columns(f"study_day('{target}')", [_ref_col], source_df.columns,
+                where=f"the pinned {ref_domain or 'reference frame'}")
 df = self._lazy.collect()

 # sdtm/namespace.py:521, baseline_flag
+self._require_columns(
+    f"baseline_flag('{target}')", [date_col, *([testcd_col] if testcd_col else []), *(by or [])]
+)
 df = self._lazy.collect()
```

Other sub-cases (the "today" column is from my runs; the corrected text is expected):

| Call | Today | Once corrected |
| --- | --- | --- |
| `study_day` with a pin and a wrong `date_col` | `ColumnNotFoundError`, shows `__pin_RFSTDTC__` | `DerivationError`: column not found in the frame |
| `study_day` on a Categorical date column | `InvalidOperationError: - not allowed on cat and date` | `DerivationError`: cast the column to text |
| `study_day`, USUBJID Int in the frame, text in DM | `SchemaError` on the join keys | `DerivationError`: key type differs, cast one side (as `merge`) |
| `baseline_flag(testcd_col="ZZ")` | `ColumnNotFoundError`, shows `__bl_row__` | `DerivationError`: column not found |
| `ae_aerel(source="zz")` | `ColumnNotFoundError` with the Polars plan | `DerivationError`: column not found |
| `flag_exists(on=["ZZ"])` | `ColumnNotFoundError` | `DerivationError`: not found in `from_dataset` |
| `element_boundaries` with a wrong milestone column | `ColumnNotFoundError`, shows `__row_idx__` | `DerivationError`: column not found |
| `visit_map` with a TV that has no `VISITDY` | `ColumnNotFoundError` | `DerivationError`: `planned_visits` needs VISITNUM, VISIT, VISITDY |
| `nodup(order_by=[a, b], descending=[True])` | `ValueError` from Polars | `DerivationError`: one flag for each `order_by` column |
| `epoch_assign(epoch_ranges=[{"start":.., "epoch":..}])` | `KeyError: 'end'` | `DerivationError`: each range needs start, end, epoch |
| `epoch_assign(date_col="ZZ", se=se)` | error about `same_day` | `DerivationError`: column not found |
| `merge(how="cross")` | `ValueError: cross join should not pass join keys` | `VerbUsageError`: `how` is left, inner, full, right, semi or anti |
| `merge` with an Int key and a Float key | passes the verb, then `SchemaError` at `to_frame()` | `DerivationError` at the `merge` call |

Weakness: each check resolves the lazy schema one more time. This reads no data. Tests
that expect the raw Polars error type must change.

**Result once corrected.** The same three calls. Expected output (not run; the texts follow the pattern that `assign` gives today):

```text
date, wrong source -> DerivationError: date('AESTDTC'): column 'AESTDAT_' not found in the frame.
  Did you mean 'AESTDAT'? Available columns: ['USUBJID', 'AESTDAT', 'AETERM', 'RFDT']
study_day, DM has no RFSTDTC -> DerivationError: study_day('AESTDY'): column(s) 'RFSTDTC' not found
  in the pinned DM. Available columns: ['USUBJID', 'RFXSTDTC']
baseline_flag, wrong date_col -> DerivationError: baseline_flag('AEBLFL'): column(s) 'AESTDTC_' not
  found in the frame. Available columns: ['USUBJID', 'AESTDAT', 'AETERM', 'RFDT']
```

### SDTM-F13. Low. `baseline_flag`: the reference date comes from the frame first; `study_day` takes the pin first

**The issue.**

1. A VS frame has its own `RFXSTDTC` column (2024-04-01, for example from an old merge).
   The pinned DM has `RFXSTDTC` = 2024-03-15 for the same subject.
2. The programmer derives the study day and the baseline flag in one chain, both with
   `ref_col="RFXSTDTC"`.
3. `study_day` takes the pinned DM first (its docstring states the order: `ref_df`, pin,
   frame column). The study days are -14 and 6: the reference is 2024-03-15.
4. `baseline_flag` takes the frame column first (`namespace.py:544`). The flag is on the
   record of 2024-03-20, which is study day 6: the reference is 2024-04-01.
5. This is not consistent. One chain uses two reference dates for one variable name, and a
   record after the first dose (Day 6) is the baseline. SDTMIG 3.4 defines `--LOBXFL` as the
   last value before `RFXSTDTC` of DM.
6. Downstream: a reviewer sees `VSLOBXFL` = Y on a record with `VSDY` = 6. BASE in ADVS is a
   post-dose value.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ RFXSTDTC   │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-03-15 │
└─────────┴────────────┘
""")
vs = pl.from_repr("""\
┌─────────┬──────────┬────────────┬─────────┬────────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES ┆ RFXSTDTC   │
│ ---     ┆ ---      ┆ ---        ┆ ---     ┆ ---        │
│ str     ┆ str      ┆ str        ┆ str     ┆ str        │
╞═════════╪══════════╪════════════╪═════════╪════════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     ┆ 2024-04-01 │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     ┆ 2024-04-01 │
└─────────┴──────────┴────────────┴─────────┴────────────┘
""")

out = (
    vs.sdtm.pin("DM", dm)
    .study_day("VSDY", date_col="VSDTC", ref_col="RFXSTDTC")
    .baseline_flag("VSLOBXFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
    .to_frame()
)
print(out)
```

Output today (run at f9d546a):

```text
shape: (2, 7)
┌─────────┬──────────┬────────────┬─────────┬────────────┬──────┬──────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES ┆ RFXSTDTC   ┆ VSDY ┆ VSLOBXFL │
│ ---     ┆ ---      ┆ ---        ┆ ---     ┆ ---        ┆ ---  ┆ ---      │
│ str     ┆ str      ┆ str        ┆ str     ┆ str        ┆ i64  ┆ str      │
╞═════════╪══════════╪════════════╪═════════╪════════════╪══════╪══════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     ┆ 2024-04-01 ┆ -14  ┆ null     │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     ┆ 2024-04-01 ┆ 6    ┆ Y        │
└─────────┴──────────┴────────────┴─────────┴────────────┴──────┴──────────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:540-549`. Use the order of `study_day`
(`core/_verb_mixin.py:2098-2118`): explicit `dm=`, then the pin, then the frame column.

```diff
 if dm is not None:
     ref_df = dm
     join_key = ["USUBJID"]
-elif ref_col in df.columns:
-    ref_df = None
-    join_key = []
-else:
+elif ref_pin.upper() in self._pinned:
     ref_df = self._require_pin(ref_pin.upper(), "baseline_flag", columns=[ref_col])
     join_key = self._pin_join_key(ref_pin.upper())
+elif ref_col in df.columns:
+    ref_df = None
+    join_key = []
+else:
+    ref_df = self._require_pin(ref_pin.upper(), "baseline_flag", columns=[ref_col])
+    join_key = self._pin_join_key(ref_pin.upper())
```

Weakness: a chain that pins DM and also holds the column in the frame changes its flags
when the two dates differ. A warning for that case (frame and pin both hold `ref_col`) in
both verbs makes the change visible. The docstring of `baseline_flag` must state the order.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars):

```text
shape: (2, 7)
┌─────────┬──────────┬────────────┬─────────┬────────────┬──────┬──────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES ┆ RFXSTDTC   ┆ VSDY ┆ VSLOBXFL │
│ ---     ┆ ---      ┆ ---        ┆ ---     ┆ ---        ┆ ---  ┆ ---      │
│ str     ┆ str      ┆ str        ┆ str     ┆ str        ┆ i64  ┆ str      │
╞═════════╪══════════╪════════════╪═════════╪════════════╪══════╪══════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     ┆ 2024-04-01 ┆ -14  ┆ Y        │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     ┆ 2024-04-01 ┆ 6    ┆ null     │
└─────────┴──────────┴────────────┴─────────┴────────────┴──────┴──────────┘
```

### SDTM-F14. Low. `baseline_flag`: each call gives a Polars deprecation warning

**The issue.**

1. The programmer calls `baseline_flag` with correct arguments on correct data.
2. Fleet marks the winning rows with `pl.col("__bl_row__").is_in(last_day["__bl_win__"])`.
   Polars 1.44 gives a `DeprecationWarning`: `is_in` with a collection of the same type "is
   ambiguous and deprecated".
3. The flag is correct today. The warning comes on each call.
4. Python hides a `DeprecationWarning` from library code by default, so a plain console
   does not show it. `pytest`, `python -W always` and a run that records all warnings show
   it. The code below records all warnings to make it visible.
5. This is a defect for two reasons. A test log with this warning on each baseline
   derivation hides the real warnings of the verb (the tie warning). And the call can stop
   or change when Polars removes the old behaviour; `pyproject` allows each Polars 1.x.
6. Downstream: no wrong value today. A study that runs its programs with warnings as
   errors (a usual setting for validated runs) stops at each `baseline_flag`.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

import warnings

dm = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ RFXSTDTC   │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-03-15 │
└─────────┴────────────┘
""")
vs = pl.from_repr("""\
┌─────────┬──────────┬────────────┬─────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES │
│ ---     ┆ ---      ┆ ---        ┆ ---     │
│ str     ┆ str      ┆ str        ┆ str     │
╞═════════╪══════════╪════════════╪═════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     │
└─────────┴──────────┴────────────┴─────────┘
""")

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    out = (
        vs.sdtm.pin("DM", dm)
        .baseline_flag("VSLOBXFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
        .to_frame()
    )
print(out)
for w in caught:
    print(w.category.__name__ + ":", str(w.message).splitlines()[0])
```

Output today (run at f9d546a):

```text
shape: (2, 5)
┌─────────┬──────────┬────────────┬─────────┬──────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES ┆ VSLOBXFL │
│ ---     ┆ ---      ┆ ---        ┆ ---     ┆ ---      │
│ str     ┆ str      ┆ str        ┆ str     ┆ str      │
╞═════════╪══════════╪════════════╪═════════╪══════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     ┆ Y        │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     ┆ null     │
└─────────┴──────────┴────────────┴─────────┴──────────┘
DeprecationWarning: `is_in` with a collection of the same datatype is ambiguous and deprecated.
```

**Proposed solution.** The change goes in `src/fleet/sdtm/namespace.py:634`. Give `is_in` one list, as
`_flag_exists` does in `core/_flag_mixin.py:763`.

```diff
 df = df.with_columns(
-    pl.when(pl.col("__bl_row__").is_in(last_day["__bl_win__"]))
+    pl.when(pl.col("__bl_row__").is_in(last_day["__bl_win__"].implode()))
     .then(pl.lit("Y"))
```

Weakness: none for the result. Add a test that fails on a `DeprecationWarning` from
Polars, so that the next case is found in CI.

**Result once corrected.** The same call. Expected output: the same frame, and no line after it (not run through Fleet; built with plain Polars):

```text
shape: (2, 5)
┌─────────┬──────────┬────────────┬─────────┬──────────┐
│ USUBJID ┆ VSTESTCD ┆ VSDTC      ┆ VSORRES ┆ VSLOBXFL │
│ ---     ┆ ---      ┆ ---        ┆ ---     ┆ ---      │
│ str     ┆ str      ┆ str        ┆ str     ┆ str      │
╞═════════╪══════════╪════════════╪═════════╪══════════╡
│ S1      ┆ SYSBP    ┆ 2024-03-01 ┆ 120     ┆ Y        │
│ S1      ┆ SYSBP    ┆ 2024-03-20 ┆ 125     ┆ null     │
└─────────┴──────────┴────────────┴─────────┴──────────┘
```

### SDTM-F15. Low. `duration`: the fraction of a second is cut

**The issue.**

1. A PK or ECG frame holds times with a fraction of a second, which SDTMIG 3.4
   section 4.4.1 allows (`2024-01-01T08:00:31.5`).
2. The programmer writes `duration("XXDUR", start=..., end=..., unit="seconds")`, and the
   same with `out="iso8601"`.
3. Fleet reads both values with the fraction. Then it takes `dt.total_seconds()`, which
   gives whole seconds. 1.5 seconds becomes 1, and the ISO 8601 text is `PT1S`.
4. This is wrong. ISO 8601 allows a decimal fraction in the smallest component (`PT1.5S`),
   and SAS gives 1.5 for the difference of two datetime values. The units `minutes` and
   `hours` use the same whole seconds, so 1.5 seconds gives 0.016667 minutes, not 0.025.
5. Downstream: small. Durations of infusion or of an ECG interval lose up to 1 second. A QC
   compare against SAS differs when the tolerance is zero.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

pc = pl.from_repr("""\
┌─────────────────────┬───────────────────────┐
│ PCSTDTC             ┆ PCENDTC               │
│ ---                 ┆ ---                   │
│ str                 ┆ str                   │
╞═════════════════════╪═══════════════════════╡
│ 2024-01-01T08:00:30 ┆ 2024-01-01T08:00:31.5 │
│ 2024-01-01T08:00:00 ┆ 2024-01-01T09:30:00   │
└─────────────────────┴───────────────────────┘
""")

out = (
    pc.sdtm.duration("SEC", start="PCSTDTC", end="PCENDTC", unit="seconds")
    .duration("PCDUR", start="PCSTDTC", end="PCENDTC", unit="seconds", out="iso8601")
    .to_frame()
)
print(out)
```

Output today (run at f9d546a):

```text
shape: (2, 4)
┌─────────────────────┬───────────────────────┬──────┬─────────┐
│ PCSTDTC             ┆ PCENDTC               ┆ SEC  ┆ PCDUR   │
│ ---                 ┆ ---                   ┆ ---  ┆ ---     │
│ str                 ┆ str                   ┆ i64  ┆ str     │
╞═════════════════════╪═══════════════════════╪══════╪═════════╡
│ 2024-01-01T08:00:30 ┆ 2024-01-01T08:00:31.5 ┆ 1    ┆ PT1S    │
│ 2024-01-01T08:00:00 ┆ 2024-01-01T09:30:00   ┆ 5400 ┆ PT1H30M │
└─────────────────────┴───────────────────────┴──────┴─────────┘
```

**Proposed solution.** The change goes in `src/fleet/core/_verb_mixin.py:1948-1951` and in `_iso_clock`
(`:143-157`). Count in milliseconds and divide.

```diff
-seconds = (e_dtm - s_dtm).dt.total_seconds()
-diff_s = seconds.cast(pl.Float64)
+diff_s = (e_dtm - s_dtm).dt.total_milliseconds().cast(pl.Float64) / 1000.0
+seconds = diff_s
 if unit == "seconds":
-    diff = diff_s.cast(pl.Int64)
+    diff = diff_s
```

In `_iso_clock`, write the seconds part with its fraction when it is not whole
(`PT1.5S`, `PT1H30M`).

Weakness: the numeric result for `unit="seconds"` changes from `Int64` to `Float64`
(`5400` becomes `5400.0`). To keep the type, cast to `Int64` when each value is whole, or
state the new type in the docstring and in ADR-0022.

**Result once corrected.** The same call. Expected output (not run through Fleet; built with plain Polars):

```text
shape: (2, 4)
┌─────────────────────┬───────────────────────┬────────┬─────────┐
│ PCSTDTC             ┆ PCENDTC               ┆ SEC    ┆ PCDUR   │
│ ---                 ┆ ---                   ┆ ---    ┆ ---     │
│ str                 ┆ str                   ┆ f64    ┆ str     │
╞═════════════════════╪═══════════════════════╪════════╪═════════╡
│ 2024-01-01T08:00:30 ┆ 2024-01-01T08:00:31.5 ┆ 1.5    ┆ PT1.5S  │
│ 2024-01-01T08:00:00 ┆ 2024-01-01T09:30:00   ┆ 5400.0 ┆ PT1H30M │
└─────────────────────┴───────────────────────┴────────┴─────────┘
```

### SDTM-F16. Low. `add_arms, add_visits, add_parameters`: the trial design models accept values that SDTMIG 3.4 does not allow

**The issue.**

The trial design verbs take typed collections (`TrialArms`, `TrialVisits`,
`TrialParameters`). The models check codes and lengths. Four rules of SDTMIG 3.4 are not
checked, so a wrong TA, TV or TS frame is built with no message.

1. **TA.ELEMENT and TA.EPOCH against TE.** `add_arms(arms, te=te)` checks that each ETCD
   is in TE. It does not check the element name. An arm row with ETCD SCRN, ELEMENT
   "Run-in" and EPOCH TREATMENT passes, when TE says that SCRN is "Screening".
   SDTMIG 3.4 section 7.2 (TA): ELEMENT is the name of the element in TE.
2. **Day 0.** `TrialVisit(visitdy=0)` passes. SDTMIG 3.4 section 4.4.4: a study day has no
   Day 0. `TrialVisits.from_schedule` writes Day 1 correctly; the direct model does not
   check.
3. **TSVAL and TSVALNF both blank.** `TrialParameter(tsparmcd="AGEMAX", ...)` with no
   `tsval` and no `tsvalnf` passes. SDTMIG 3.4 section 7.4 (TS): TSVALNF holds the null
   flavor when TSVAL is null.
4. **One ARMCD with two ARM names.** `TrialArms` accepts ARMCD A with ARM "Drug A" on one
   row and "Drug B" on the next.

`StudyDesign` (the YAML route) derives TA from TE, so sub-cases 1 and 4 cannot occur there.
The hand-written route through `add_*` has no such protection.

Downstream: P21 reports the TA and TS records (SD1055 family, SD1215 for TSVALNF).
`visit_map` reads VISITDY 0 as a real day, so a visit on Day 1 is 1 day from it.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

from fleet.sdtm.tdd import TrialArm, TrialArms, TrialElement, TrialElements
from fleet.sdtm.tdd import TrialParameter, TrialParameters, TrialVisit, TrialVisits

te = TrialElements(elements=[TrialElement(etcd="SCRN", element="Screening", epoch="SCREENING")])
arms = TrialArms(
    arms=[
        TrialArm(
            armcd="A", arm="Drug A", taetord=1, etcd="SCRN", element="Run-in", epoch="TREATMENT"
        )
    ]
)
ta = (
    pl.DataFrame()
    .sdtm.fetch_structure("TA")
    .study_header("ST1", "TA")
    .add_arms(arms, te=te)
    .to_frame()
)
print(ta.select("ARMCD", "ETCD", "ELEMENT", "EPOCH"))

visits = TrialVisits(visits=[TrialVisit(visitnum=1, visit="BASELINE", visitdy=0)])
tv = (
    pl.DataFrame()
    .sdtm.fetch_structure("TV")
    .study_header("ST1", "TV")
    .add_visits(visits)
    .to_frame()
)
print(tv.select("VISITNUM", "VISIT", "VISITDY"))

params = TrialParameters(
    parameters=[TrialParameter(tsparmcd="AGEMAX", tsparm="Planned Maximum Age of Subjects")]
)
ts = (
    pl.DataFrame()
    .sdtm.fetch_structure("TS")
    .study_header("ST1", "TS")
    .add_parameters(params)
    .to_frame()
)
print(ts.select("TSPARMCD", "TSVAL", "TSVALNF"))
```

Output today (run at f9d546a):

```text
shape: (1, 4)
┌───────┬──────┬─────────┬───────────┐
│ ARMCD ┆ ETCD ┆ ELEMENT ┆ EPOCH     │
│ ---   ┆ ---  ┆ ---     ┆ ---       │
│ str   ┆ str  ┆ str     ┆ str       │
╞═══════╪══════╪═════════╪═══════════╡
│ A     ┆ SCRN ┆ Run-in  ┆ TREATMENT │
└───────┴──────┴─────────┴───────────┘
shape: (1, 3)
┌──────────┬──────────┬─────────┐
│ VISITNUM ┆ VISIT    ┆ VISITDY │
│ ---      ┆ ---      ┆ ---     │
│ i64      ┆ str      ┆ i64     │
╞══════════╪══════════╪═════════╡
│ 1        ┆ BASELINE ┆ 0       │
└──────────┴──────────┴─────────┘
shape: (1, 3)
┌──────────┬───────┬─────────┐
│ TSPARMCD ┆ TSVAL ┆ TSVALNF │
│ ---      ┆ ---   ┆ ---     │
│ str      ┆ str   ┆ str     │
╞══════════╪═══════╪═════════╡
│ AGEMAX   ┆       ┆         │
└──────────┴───────┴─────────┘
```

**Proposed solution.** The changes go in `src/fleet/sdtm/_tdd_mixin.py:503-509` (`add_arms`) and in
`src/fleet/sdtm/tdd.py` (the row models at lines 146-196, `TrialArms` at 347).

```diff
 # _tdd_mixin.py, add_arms
 if te is not None:
-    valid_etcds = {e.etcd for e in te.elements}
+    names = {e.etcd: e.element for e in te.elements}
     for a in arms.arms:
-        if a.etcd not in valid_etcds:
+        if a.etcd not in names:
             raise ValueError(...)
+        if a.element != names[a.etcd]:
+            raise ValueError(
+                f"TA.ELEMENT '{a.element}' of ETCD {a.etcd} is not the TE name "
+                f"'{names[a.etcd]}'."
+            )

 # tdd.py, TrialVisit
+@model_validator(mode="after")
+def no_day_zero(self) -> TrialVisit:
+    if self.visitdy == 0:
+        raise ValueError("VISITDY 0: a study day has no Day 0 (SDTMIG 3.4 section 4.4.4).")
+    return self

 # tdd.py, TrialParameter
+@model_validator(mode="after")
+def value_or_null_flavor(self) -> TrialParameter:
+    if not self.tsval.strip() and not self.tsvalnf.strip():
+        raise ValueError(f"TS {self.tsparmcd}: give tsval=, or tsvalnf= when there is no value.")
+    return self
```

| Call | Today | Once corrected |
| --- | --- | --- |
| `TrialArms` with ARMCD A named "Drug A" and "Drug B" | accepted, 2 TA rows | `ValueError`: ARMCD A has two ARM names |

The EPOCH of an arm row can differ from the TE design epoch on purpose (ADR-0036), so
only ELEMENT is checked.

Weakness: a design that holds Day 0 or a blank TS value now stops when the model is built.
The example files and `from_ctgov` must be checked for blank TSVAL rows.

**Result once corrected.** The same three builds stop (expected, not run):

```text
ValueError: TA.ELEMENT 'Run-in' of ETCD SCRN is not the TE name 'Screening'.
ValidationError: 1 validation error for TrialVisit
  Value error, VISITDY 0: a study day has no Day 0 (SDTMIG 3.4 section 4.4.4).
ValidationError: 1 validation error for TrialParameter
  Value error, TS AGEMAX: give tsval=, or tsvalnf= when there is no value.
```

### SDTM-F17. Low. `epoch_assign`: a partial date in `epoch_ranges=` gives a null EPOCH on each row, with no message

**The issue.**

1. The programmer gives study-level epochs by month:
   `epoch_ranges=[{"start": "2024-01", "end": "2024-03", "epoch": "TREATMENT"}]`.
2. Fleet reads each bound with `date_part`, which gives null for a partial date.
3. A comparison with null is null, so no row matches. `EPOCH` is null on each row. No error
   and no warning appear.
4. This is wrong because the argument cannot work, and the verb knows it before it reads
   the data. The `se=` route of the same verb warns when an SE record has a partial date.
5. Downstream: EPOCH is missing in the whole domain. P21 reports it only as a missing
   Expected variable value; the cause (the range text) is not visible.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ AESTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-02-01 │
│ S1      ┆ 2024-02-20 │
└─────────┴────────────┘
""")

out = ae.sdtm.epoch_assign(
    "EPOCH",
    date_col="AESTDTC",
    epoch_ranges=[{"start": "2024-01", "end": "2024-03", "epoch": "TREATMENT"}],
).to_frame()
print(out)
```

Output today (run at f9d546a):

```text
shape: (2, 3)
┌─────────┬────────────┬───────┐
│ USUBJID ┆ AESTDTC    ┆ EPOCH │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ str        ┆ str   │
╞═════════╪════════════╪═══════╡
│ S1      ┆ 2024-02-01 ┆ null  │
│ S1      ┆ 2024-02-20 ┆ null  │
└─────────┴────────────┴───────┘
```

**Proposed solution.** The change goes in `src/fleet/sdtm/_tdd_mixin.py:988-996`. Check each range before the
expression is built.

```diff
 for r in ranges:
+    absent = [k for k in ("start", "end", "epoch") if k not in r]
+    if absent:
+        raise DerivationError(f"epoch_assign({target}): a range has no {absent}: {r}")
+    for k in ("start", "end"):
+        if pl.select(date_part(pl.lit(str(r[k])))).item() is None:
+            raise DerivationError(
+                f"epoch_assign({target}): {k} '{r[k]}' is not a complete date "
+                "(YYYY-MM-DD). Give the first or the last day of the range."
+            )
     start = date_part(pl.lit(str(r["start"])))
```

This also replaces the `KeyError: 'end'` of finding SDTM-F12.

Weakness: none for a correct call. A call with a partial bound, which gave nulls before,
now stops.

**Result once corrected.** The same call stops (expected, not run):

```text
DerivationError: epoch_assign(EPOCH): start '2024-01' is not a complete date (YYYY-MM-DD).
Give the first or the last day of the range.
```

With `"start": "2024-01-01", "end": "2024-03-31"` the expected output is (not run through Fleet; built with plain Polars):

```text
shape: (2, 3)
┌─────────┬────────────┬───────────┐
│ USUBJID ┆ AESTDTC    ┆ EPOCH     │
│ ---     ┆ ---        ┆ ---       │
│ str     ┆ str        ┆ str       │
╞═════════╪════════════╪═══════════╡
│ S1      ┆ 2024-02-01 ┆ TREATMENT │
│ S1      ┆ 2024-02-20 ┆ TREATMENT │
└─────────┴────────────┴───────────┘
```

### SDTM-F18. Low. `condition_add, notsubmitted, element_boundaries`: the type of a column changes with no message

**The issue.**

Three calls change a column type, or give a column with no type. No error and no warning
appear. There are three sub-cases, and the code shows each of them.

1. **`condition_add` with a text value on a numeric target.** `AGE` is `Int64`. The
   programmer writes `condition_add("AGE", condition="AGE > 89", then_value=">89")`. Polars
   looks for one common type and finds text. The whole column becomes text: 45 becomes
   `"45"`. In SAS, `if AGE > 89 then AGE = ">89";` on a numeric AGE gives a NOTE and a
   missing value, and the type of AGE does not change.
2. **`notsubmitted`.** The column becomes type `Null`. This is a Polars type with no SAS
   equal. The XPT writer and a Parquet reader in R cannot map it to character or numeric.
3. **`element_boundaries(milestones={})`.** The two target columns have type `Null` too,
   where the normal call gives text.

Downstream: sub-case 1 breaks each later numeric step on AGE (`AGE >= 65` stops or
compares text). Sub-cases 2 and 3 give a column whose define type is not known, and
`fleet.compare` reports a type difference against a SAS dataset.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬──────┬─────┬─────────┐
│ USUBJID ┆ ETCD ┆ AGE ┆ RACEOTH │
│ ---     ┆ ---  ┆ --- ┆ ---     │
│ str     ┆ str  ┆ i64 ┆ str     │
╞═════════╪══════╪═════╪═════════╡
│ S1      ┆ SCRN ┆ 45  ┆ x       │
│ S2      ┆ SCRN ┆ 91  ┆ y       │
└─────────┴──────┴─────┴─────────┘
""")

a = dm.sdtm.condition_add("AGE", condition="AGE > 89", then_value=">89").to_frame()
print(a)

b = dm.sdtm.notsubmitted("RACEOTH").to_frame()
print(b.schema)

c = dm.sdtm.element_boundaries("SESTDTC", "SEENDTC", milestones={}).to_frame()
print(c.schema)
```

Output today (run at f9d546a):

```text
shape: (2, 4)
┌─────────┬──────┬─────┬─────────┐
│ USUBJID ┆ ETCD ┆ AGE ┆ RACEOTH │
│ ---     ┆ ---  ┆ --- ┆ ---     │
│ str     ┆ str  ┆ str ┆ str     │
╞═════════╪══════╪═════╪═════════╡
│ S1      ┆ SCRN ┆ 45  ┆ x       │
│ S2      ┆ SCRN ┆ >89 ┆ y       │
└─────────┴──────┴─────┴─────────┘
Schema({'USUBJID': String, 'ETCD': String, 'AGE': Int64, 'RACEOTH': Null})
Schema({'USUBJID': String, 'ETCD': String, 'AGE': Int64, 'RACEOTH': String, 'SESTDTC': Null, 'SEENDTC': Null})
```

**Proposed solution.** The changes go in `src/fleet/sdtm/namespace.py:716-719` (`condition_add`), `:948`
(`notsubmitted`) and `src/fleet/sdtm/_tdd_mixin.py:878-881` (`element_boundaries`).

```diff
 # condition_add
 schema = self._lazy.collect_schema()
+if target in schema:
+    old, new = schema[target], pl.select(pl.lit(then_value)).dtypes[0]
+    if old.is_numeric() != new.is_numeric():
+        raise DerivationError(
+            f"condition_add('{target}'): {target} is {old} and then_value is "
+            f"{type(then_value).__name__}. Use a new target, or cast {target} first."
+        )

 # notsubmitted: keep the type of an existing column, text for a new one
-exprs = [pl.lit(None).alias(t) for t in targets]
+exprs = [pl.lit(None, dtype=schema.get(t, pl.String)).alias(t) for t in targets]

 # element_boundaries, no milestone
-    pl.lit(None).alias(target_start),
-    pl.lit(None).alias(target_end),
+    pl.lit(None, dtype=pl.String).alias(target_start),
+    pl.lit(None, dtype=pl.String).alias(target_end),
```

There is no other sub-case, so this section has no table.

Weakness: a chain that used `condition_add` to change a number column to text on purpose
now stops; it must use a new target name. `notsubmitted` on a new column gives text, which
is a guess when the variable is numeric in the define.

**Result once corrected.** The same three calls. The first one stops (expected, not run):

```text
DerivationError: condition_add('AGE'): AGE is Int64 and then_value is str. Use a new target, or
cast AGE first.
```

The second and the third give typed columns. Expected schemas (not run through Fleet; built with plain Polars):

```text
Schema({'USUBJID': String, 'ETCD': String, 'AGE': Int64, 'RACEOTH': String})
Schema({'USUBJID': String, 'ETCD': String, 'AGE': Int64, 'RACEOTH': String, 'SESTDTC': String, 'SEENDTC': String})
```

## Part 3. ADaM BDS verbs (BDS)


Scope: QC of the core ADaM BDS verbs of Fleet, branch `perf/207-flag-ranked-sort`, commit `f9d546a`.

How to read this file:

- Each section has four parts: the issue, the code today, the proposed solution, the result once corrected.
- The block "Output today" is the real output. Each block was run again when this file was built.
- In the output, the script path is shown as `example.py`. A Python traceback is cut to its last error lines.
- The block "Expected" is not a run. It shows what the programmer will get after the correction.
- "admiral" means admiral 1.4.1, run with Rscript on the same rows.

Severity order: 3 high (F01 to F03), 5 medium (F04 to F08), 8 low (F09 to F16).


---

### BDS-F01. High. `atoxgr`: stops when no row has a term to grade

**The issue.** 1. The programmer grades the low direction of an ADLB subset: `atoxgr("ATOXGRL", direction="L", ...)`.
2. In this subset, no record has a low term. ALT has no low criteria in CTCAE, so ATOXDSCL is null on each record.
3. Fleet stops with a Polars error about a Series of length 1. The message does not name `atoxgr`.
4. The same error occurs on a dataset with 0 records.
5. A dataset with exactly 1 record works, so a small unit test does not find the defect.

Why it is wrong: ADR-0028 says that an empty lookup "is still a valid all-null result". The docstring of `atoxgr` says that a row with no criteria gets a null grade. admiral `derive_var_atoxgr_dir` returns a missing ATOXGRL on these rows.

Downstream effect: the ADLB program stops. A study that runs `atoxgr` for each parameter category, or on a data cut with no lab records, cannot make the dataset.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adlb = pl.from_repr("""\
┌─────────┬─────────┬───────┬───────┬───────┬──────────┐
│ USUBJID ┆ PARAMCD ┆ AVAL  ┆ AVALU ┆ ANRLO ┆ ATOXDSCL │
│ ---     ┆ ---     ┆ ---   ┆ ---   ┆ ---   ┆ ---      │
│ str     ┆ str     ┆ f64   ┆ str   ┆ f64   ┆ str      │
╞═════════╪═════════╪═══════╪═══════╪═══════╪══════════╡
│ 1001    ┆ ALT     ┆ 30.0  ┆ U/L   ┆ 10.0  ┆ null     │
│ 1002    ┆ ALT     ┆ 500.0 ┆ U/L   ┆ 10.0  ┆ null     │
└─────────┴─────────┴───────┴───────┴───────┴──────────┘
""")

out = (
    adlb.adam
    .atoxgr("ATOXGRL", system="ctcae_v5", direction="L", term_var="ATOXDSCL", unit_var="AVALU")
    .to_frame()
)
print(out)
```

Output today (run now):

```text
polars.exceptions.InvalidOperationError: Series ATOXGRL, length 1 doesn't match the DataFrame height of 2

If you want expression: Series[ATOXGRL] to be broadcasted, ensure it is a scalar (for instance by adding '.first()').
```

**Proposed solution.** Where: `src/fleet/adam/grading/_compiler.py:236`, the last line of `grade_dataset`.

What: when no term of the data has criteria, the grade expression is one null literal. `select` on a literal returns 1 row, so the result does not fit a frame with 0 rows or with 2 or more rows. `with_columns` gives the literal the height of the frame.

```python
# before
filled = df.with_columns(cs.float().fill_nan(None))
return df.with_columns(filled.select(grade.alias(target)).get_column(target))

# after
filled = df.with_columns(cs.float().fill_nan(None))
return df.with_columns(filled.with_columns(grade.alias(target)).get_column(target))
```

Weakness: none on existing results, because the two forms are equal when at least one term has criteria. Add two tests: a frame with 0 records, and a frame of 2 records where the term column is all null.

**Result once corrected.** The same call. Expected (not run), equal to admiral `derive_var_atoxgr_dir`:

```text
shape: (2, 7)
┌─────────┬─────────┬───────┬───────┬───────┬──────────┬─────────┐
│ USUBJID ┆ PARAMCD ┆ AVAL  ┆ AVALU ┆ ANRLO ┆ ATOXDSCL ┆ ATOXGRL │
│ ---     ┆ ---     ┆ ---   ┆ ---   ┆ ---   ┆ ---      ┆ ---     │
│ str     ┆ str     ┆ f64   ┆ str   ┆ f64   ┆ str      ┆ str     │
╞═════════╪═════════╪═══════╪═══════╪═══════╪══════════╪═════════╡
│ 1001    ┆ ALT     ┆ 30.0  ┆ U/L   ┆ 10.0  ┆ null     ┆ null    │
│ 1002    ┆ ALT     ┆ 500.0 ┆ U/L   ┆ 10.0  ┆ null     ┆ null    │
└─────────┴─────────┴───────┴───────┴───────┴──────────┴─────────┘
```

A frame with 0 records gives 0 records with a String column ATOXGRL.

### BDS-F02. High. `flag_relative`: a missing sort value sorts first, not last

**The issue.** 1. The programmer flags the records up to the first progression (PD) and the records from the first PD: `flag_relative(..., when="before")` and `flag_relative(..., when="after")`, with `order_by="AVISITN"`.
2. One response record has no AVISITN (an unscheduled record that the visit map did not number).
3. Fleet puts this record before visit 1. So it gets the "before" flag and does not get the "after" flag.
4. No warning is shown.

Why it is wrong: admiral `derive_var_relative_flag` sorts with `dplyr::arrange`, which puts a missing value last. The record is then after the PD. ADR-0020 states the same rule for Fleet ("a missing sort key sorts last, as admiral"), but the code applies it only to `first` and `last`. In SAS, PROC SORT puts a missing value first, so a SAS QC program agrees with Fleet here and an admiral QC program does not. The docstring of `flag_relative` does not state which rule applies.

Downstream effect: an analysis flag "assessments before progression" includes a record that the reference puts after progression. A best response before PD or a count of post-progression assessments changes. A QC compare against admiral shows a difference on each such record.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adrs = pl.from_repr("""\
┌─────────┬─────────┬───────┐
│ USUBJID ┆ AVISITN ┆ AVALC │
│ ---     ┆ ---     ┆ ---   │
│ str     ┆ i64     ┆ str   │
╞═════════╪═════════╪═══════╡
│ 1001    ┆ 1       ┆ SD    │
│ 1001    ┆ 2       ┆ PD    │
│ 1001    ┆ null    ┆ SD    │
└─────────┴─────────┴───────┘
""")

is_pd = pl.col("AVALC") == "PD"
out = (
    adrs.adam
    .flag_relative("ANL01FL", when="before", condition=is_pd, order_by="AVISITN", by=["USUBJID"])
    .flag_relative("ANL02FL", when="after", condition=is_pd, order_by="AVISITN", by=["USUBJID"])
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (3, 5)
┌─────────┬─────────┬───────┬─────────┬─────────┐
│ USUBJID ┆ AVISITN ┆ AVALC ┆ ANL01FL ┆ ANL02FL │
│ ---     ┆ ---     ┆ ---   ┆ ---     ┆ ---     │
│ str     ┆ i64     ┆ str   ┆ str     ┆ str     │
╞═════════╪═════════╪═══════╪═════════╪═════════╡
│ 1001    ┆ 1       ┆ SD    ┆ Y       ┆ null    │
│ 1001    ┆ 2       ┆ PD    ┆ Y       ┆ Y       │
│ 1001    ┆ null    ┆ SD    ┆ Y       ┆ null    │
└─────────┴─────────┴───────┴─────────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/core/_flag_mixin.py:816`, in `_flag_relative`. The window is ordered by the columns only, and Polars puts a null first.

What: put `is_null()` before each key, as `_flag_ranked` already does for `first` and `last` (lines 674 to 678).

```python
# before
.over(grps, order_by=[pl.col(c) for c in order_cols])

# after
null_last = [
    k
    for i, c in enumerate(order_cols)
    for k in (pl.col(c).is_null().alias(f"__null_{i}"), pl.col(c))
]
...
.over(grps, order_by=null_last)
```

Also add one sentence to the docstrings of `flag` and `flag_relative`: "A missing value sorts last, as admiral (ADR-0020)."

Weakness: the result changes for each group that has a missing sort value, and it then differs from a SAS program with PROC SORT. ADR-0020 needs one line that extends the rule to `before` and `after`. This is a clinical rule, so Mahdi must confirm it.

**Result once corrected.** The same call. Expected (not run), equal to admiral `derive_var_relative_flag`:

```text
shape: (3, 5)
┌─────────┬─────────┬───────┬─────────┬─────────┐
│ USUBJID ┆ AVISITN ┆ AVALC ┆ ANL01FL ┆ ANL02FL │
│ ---     ┆ ---     ┆ ---   ┆ ---     ┆ ---     │
│ str     ┆ i64     ┆ str   ┆ str     ┆ str     │
╞═════════╪═════════╪═══════╪═════════╪═════════╡
│ 1001    ┆ 1       ┆ SD    ┆ Y       ┆ null    │
│ 1001    ┆ 2       ┆ PD    ┆ Y       ┆ Y       │
│ 1001    ┆ null    ┆ SD    ┆ null    ┆ Y       │
└─────────┴─────────┴───────┴─────────┴─────────┘
```

### BDS-F03. High (ADR question). `atoxgr`: abnormal baseline and missing BASE give grade 0

**Decision (2026-11-27, QC-REPORT Q1).** Outcome B is the default: a null grade, plus one warning with the count of records. The argument `missing_base="uln"` (default `"null"`) gives the ULN rule for a study whose SAP states it. The override in the proposed solution stays, and the argument switches it.

**The issue.** 1. The programmer grades ALT and bilirubin with CTCAE v5: `atoxgr("ATOXGRH", system="ctcae_v5", direction="H", ...)`.
2. On some records BNRIND is HIGH and BASE is missing. This occurs when the study fills BASE only on post-baseline records, or when BASE comes from a different derivation than BNRIND.
3. Fleet gives grade "0" on these records, for each value. ALT of 800 U/L with ULN 40 (20 x ULN) is grade 0.
4. No warning is shown.

Why it is in question: Fleet follows admiral exactly. The admiral code tests `BNRIND %in% high_indicator & AVAL > 20 * BASE`. With a missing BASE each of these tests is NA, and the last arm `TRUE ~ "0"` gives 0. ADR-0014 decided that the criteria are generated from admiral, so this is an "ADR question", not a Fleet defect. But the CTCAE text needs the baseline for a subject with an abnormal baseline. With no baseline value the grade cannot be derived, so the correct result is a missing grade, not "normal".

CTCAE v5.0, Alanine aminotransferase increased:

> Grade 1: >ULN - 3.0 x ULN if baseline was normal; 1.5 - 3.0 x baseline if baseline was abnormal.
> Grade 2: >3.0 - 5.0 x ULN if baseline was normal; >3.0 - 5.0 x baseline if baseline was abnormal.
> Grade 3: >5.0 - 20.0 x ULN if baseline was normal; >5.0 - 20.0 x baseline if baseline was abnormal.
> Grade 4: >20.0 x ULN if baseline was normal; >20.0 x baseline if baseline was abnormal.

The same structure applies to AST, ALP, GGT and blood bilirubin, in CTCAE v5 and v6.

Downstream effect: a shift table of toxicity grades counts a subject with a very high ALT as grade 0. A listing of grade 3 or 4 laboratory values does not show the record. A QC program with admiral gives the same 0, so a double program does not find it.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_fmt_str_lengths(40)

adlb = pl.from_repr("""\
┌─────────┬────────────────────────────────────┬───────┬────────┬───────┬──────┬────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU  ┆ ANRHI ┆ BASE ┆ BNRIND │
│ ---     ┆ ---                                ┆ ---   ┆ ---    ┆ ---   ┆ ---  ┆ ---    │
│ str     ┆ str                                ┆ f64   ┆ str    ┆ f64   ┆ f64  ┆ str    │
╞═════════╪════════════════════════════════════╪═══════╪════════╪═══════╪══════╪════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 800.0 ┆ U/L    ┆ 40.0  ┆ null ┆ HIGH   │
│ 1002    ┆ Blood bilirubin increased          ┆ 400.0 ┆ umol/L ┆ 21.0  ┆ null ┆ HIGH   │
└─────────┴────────────────────────────────────┴───────┴────────┴───────┴──────┴────────┘
""")

out = (
    adlb.adam
    .atoxgr("ATOXGRH", system="ctcae_v5", direction="H", term_var="ATOXDSCH", unit_var="AVALU")
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (2, 8)
┌─────────┬────────────────────────────────────┬───────┬────────┬───────┬──────┬────────┬─────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU  ┆ ANRHI ┆ BASE ┆ BNRIND ┆ ATOXGRH │
│ ---     ┆ ---                                ┆ ---   ┆ ---    ┆ ---   ┆ ---  ┆ ---    ┆ ---     │
│ str     ┆ str                                ┆ f64   ┆ str    ┆ f64   ┆ f64  ┆ str    ┆ str     │
╞═════════╪════════════════════════════════════╪═══════╪════════╪═══════╪══════╪════════╪═════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 800.0 ┆ U/L    ┆ 40.0  ┆ null ┆ HIGH   ┆ 0       │
│ 1002    ┆ Blood bilirubin increased          ┆ 400.0 ┆ umol/L ┆ 21.0  ┆ null ┆ HIGH   ┆ 0       │
└─────────┴────────────────────────────────────┴───────┴────────┴───────┴──────┴────────┴─────────┘
```

**Proposed solution.** Where: `scripts/regen_grading_criteria.R:40`, the list `OVERRIDES` (empty today). The JSON files in `src/fleet/adam/grading/criteria/` are generated, so nobody edits them by hand (ADR-0014). An override is a function that receives the term entry and returns it.

What: for the five terms, add one arm after the first arm (`is.na(AVAL) | is.na(ANRHI)`): abnormal baseline and missing BASE give a null grade.

```r
# before
OVERRIDES <- list()

# after
no_base_arm <- list(
  when = list(op = "and", args = list(
    list(op = "in", args = list(list(var = "BNRIND"), list(param = "high_indicator"))),
    list(op = "is_na", args = list(list(var = "BASE")))
  )),
  then = NULL
)
null_without_base <- function(entry) {
  # CTCAE: an abnormal baseline needs the baseline value. admiral gives "0".
  entry$arms <- append(entry$arms, list(no_base_arm), after = 1)
  entry
}
liver <- c(
  "Alanine aminotransferase increased", "Aspartate aminotransferase increased",
  "Alkaline phosphatase increased", "GGT increased", "Blood bilirubin increased"
)
OVERRIDES <- list(
  ctcae_v5 = setNames(rep(list(null_without_base), 5), liver),
  ctcae_v5_uscv = setNames(rep(list(null_without_base), 5), liver),
  ctcae_v6 = setNames(rep(list(null_without_base), 5), liver),
  ctcae_v6_uscv = setNames(rep(list(null_without_base), 5), liver)
)
```

Then run the script again and read the JSON diff.

Weakness: Fleet then differs from admiral on these rows. The frozen admiral grid (`tests/fixtures/goldens/grading/admiral_grid.parquet`) holds such rows, so its test needs a list of accepted differences. ADR-0014 needs one line with the reason. If the study keeps admiral, no code changes, but ADR-0014 must state that grade 0 with a missing BASE is accepted, and the docstring of `atoxgr` must warn about it.

**Result once corrected.** The same call. There are two possible outcomes. Mahdi decides (domain question).

Outcome A, the study keeps admiral (no code change). Expected (not run), equal to admiral `derive_var_atoxgr_dir`:

```text
┌─────────┬────────────────────────────────────┬───────┬────────┬───────┬──────┬────────┬─────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU  ┆ ANRHI ┆ BASE ┆ BNRIND ┆ ATOXGRH │
╞═════════╪════════════════════════════════════╪═══════╪════════╪═══════╪══════╪════════╪═════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 800.0 ┆ U/L    ┆ 40.0  ┆ null ┆ HIGH   ┆ 0       │
│ 1002    ┆ Blood bilirubin increased          ┆ 400.0 ┆ umol/L ┆ 21.0  ┆ null ┆ HIGH   ┆ 0       │
└─────────┴────────────────────────────────────┴───────┴────────┴───────┴──────┴────────┴─────────┘
```

Outcome B, Fleet follows the CTCAE text (override). Expected (not run):

```text
┌─────────┬────────────────────────────────────┬───────┬────────┬───────┬──────┬────────┬─────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU  ┆ ANRHI ┆ BASE ┆ BNRIND ┆ ATOXGRH │
╞═════════╪════════════════════════════════════╪═══════╪════════╪═══════╪══════╪════════╪═════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 800.0 ┆ U/L    ┆ 40.0  ┆ null ┆ HIGH   ┆ null    │
│ 1002    ┆ Blood bilirubin increased          ┆ 400.0 ┆ umol/L ┆ 21.0  ┆ null ┆ HIGH   ┆ null    │
└─────────┴────────────────────────────────────┴───────┴────────┴───────┴──────┴────────┴─────────┘
```

With outcome B, `combine_grades` gives a null ATOXGR on these records, because ATOXDSCH is present and the high grade is unknown.

### BDS-F04. Medium. `baseline`: the default group ignores BASETYPE

**The issue.** 1. The dataset has two baseline types (BASETYPE "PERIOD 1" and "PERIOD 2"), as in a cross-over study.
2. The programmer calls `baseline("BASE")` and gives no `by=`.
3. Fleet uses the default group USUBJID and PARAMCD. BASETYPE is not in the group.
4. PERIOD 2 has no baseline record for this subject. Its records take the baseline of PERIOD 1: BASE is 120, and CHG is 30 and 35.
5. No warning is shown.

Why it is wrong: ADaMIG 1.3, section 3.3.4, defines BASETYPE as the variable that tells the baseline definitions apart, and BASE as the baseline value for the record within its BASETYPE. A record of PERIOD 2 with no PERIOD 2 baseline has no BASE. admiral `derive_var_base` has no default for `by_vars`, and the admiral ADaM templates give `exprs(STUDYID, USUBJID, PARAMCD, BASETYPE)`.

When each BASETYPE has its own baseline record, Fleet stops with "more than one record flagged ABLFL='Y'". That message is good. The silent case is only the one above.

Downstream effect: CHG and PCHG of PERIOD 2 are computed from the wrong baseline. A change-from-baseline table for period 2 includes a subject that must be missing.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

advs = pl.from_repr("""\
┌─────────┬─────────┬──────────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ BASETYPE ┆ AVAL  ┆ ABLFL │
│ ---     ┆ ---     ┆ ---      ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ str      ┆ f64   ┆ str   │
╞═════════╪═════════╪══════════╪═══════╪═══════╡
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 120.0 ┆ Y     │
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 130.0 ┆ null  │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 150.0 ┆ null  │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 155.0 ┆ null  │
└─────────┴─────────┴──────────┴───────┴───────┘
""")

out = (
    advs.adam
    .baseline("BASE")
    .chg("CHG")
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (4, 7)
┌─────────┬─────────┬──────────┬───────┬───────┬───────┬──────┐
│ USUBJID ┆ PARAMCD ┆ BASETYPE ┆ AVAL  ┆ ABLFL ┆ BASE  ┆ CHG  │
│ ---     ┆ ---     ┆ ---      ┆ ---   ┆ ---   ┆ ---   ┆ ---  │
│ str     ┆ str     ┆ str      ┆ f64   ┆ str   ┆ f64   ┆ f64  │
╞═════════╪═════════╪══════════╪═══════╪═══════╪═══════╪══════╡
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 120.0 ┆ Y     ┆ 120.0 ┆ 0.0  │
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 130.0 ┆ null  ┆ 120.0 ┆ 10.0 │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 150.0 ┆ null  ┆ 120.0 ┆ 30.0 │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 155.0 ┆ null  ┆ 120.0 ┆ 35.0 │
└─────────┴─────────┴──────────┴───────┴───────┴───────┴──────┘
```

**Proposed solution.** Where: `src/fleet/adam/namespace.py:159`, the first line of the body of `baseline`.

What: when `by=` is not given and the frame has BASETYPE, add BASETYPE to the default group.

```python
# before
grps = [by] if isinstance(by, str) else list(by or ["USUBJID", "PARAMCD"])
schema_names = self._lazy.collect_schema().names()

# after
schema_names = self._lazy.collect_schema().names()
if by is None:
    grps = ["USUBJID", "PARAMCD"]
    if "BASETYPE" in schema_names:
        grps.append("BASETYPE")
else:
    grps = [by] if isinstance(by, str) else list(by)
```

Update the docstring: "by: Partition columns (default USUBJID and PARAMCD, and BASETYPE when the column is in the dataset)".

Weakness: a program that has BASETYPE in the frame and wants one baseline for all types must now write `by=["USUBJID", "PARAMCD"]`. A frame with one baseline record for each BASETYPE, which stops today, will run.

**Result once corrected.** The same call. Expected (not run), equal to admiral `derive_var_base(by_vars = exprs(USUBJID, PARAMCD, BASETYPE))`:

```text
shape: (4, 7)
┌─────────┬─────────┬──────────┬───────┬───────┬───────┬──────┐
│ USUBJID ┆ PARAMCD ┆ BASETYPE ┆ AVAL  ┆ ABLFL ┆ BASE  ┆ CHG  │
│ ---     ┆ ---     ┆ ---      ┆ ---   ┆ ---   ┆ ---   ┆ ---  │
│ str     ┆ str     ┆ str      ┆ f64   ┆ str   ┆ f64   ┆ f64  │
╞═════════╪═════════╪══════════╪═══════╪═══════╪═══════╪══════╡
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 120.0 ┆ Y     ┆ 120.0 ┆ 0.0  │
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 130.0 ┆ null  ┆ 120.0 ┆ 10.0 │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 150.0 ┆ null  ┆ null  ┆ null │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 155.0 ┆ null  ┆ null  ┆ null │
└─────────┴─────────┴──────────┴───────┴───────┴───────┴──────┘
```

### BDS-F05. Medium. `flag_extreme`: each tied record gets the flag

**Decision (2026-11-27, QC-REPORT Q3).** One record per group, with `order_by`. With a tie and no `order_by`, every tied record keeps the flag and the verb warns with the count of tied groups, as the proposed solution below (Q3-a).

**The issue.** 1. The programmer flags the worst (highest) ALT of each subject for a "worst post-baseline" analysis: `flag_extreme("ANL01FL", value_col="AVAL", by=["USUBJID", "PARAMCD"])`.
2. The subject has the same highest value at two visits (80 at visit 1 and at visit 2).
3. Fleet puts "Y" on the two records.
4. The verb has no `order_by` argument, so the programmer cannot say which record to keep.

Why it is wrong: an analysis flag such as ANLzzFL selects one record for each subject and parameter for an analysis (ADaMIG 1.3, section 3.3.8). ADR-0013 has the title "One flagged record per group" and applies that rule to `first` and `last`. admiral `derive_var_extreme_flag(order = exprs(AVAL, AVISITN), mode = "last")` flags exactly one record. The docstring of `flag_extreme` says "record(s)", so the behaviour is stated, but it gives no way to get one record.

Downstream effect: a table "worst value per subject" that reads `ANL01FL == "Y"` counts this subject twice. The denominator of a shift table from this flag is too high.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adlb = pl.from_repr("""\
┌─────────┬─────────┬─────────┬──────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL │
│ ---     ┆ ---     ┆ ---     ┆ ---  │
│ str     ┆ str     ┆ i64     ┆ f64  │
╞═════════╪═════════╪═════════╪══════╡
│ 1001    ┆ ALT     ┆ 1       ┆ 80.0 │
│ 1001    ┆ ALT     ┆ 2       ┆ 80.0 │
│ 1001    ┆ ALT     ┆ 3       ┆ 40.0 │
└─────────┴─────────┴─────────┴──────┘
""")

out = (
    adlb.adam
    .flag_extreme("ANL01FL", value_col="AVAL", mode="max", by=["USUBJID", "PARAMCD"])
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (3, 5)
┌─────────┬─────────┬─────────┬──────┬─────────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL ┆ ANL01FL │
│ ---     ┆ ---     ┆ ---     ┆ ---  ┆ ---     │
│ str     ┆ str     ┆ i64     ┆ f64  ┆ str     │
╞═════════╪═════════╪═════════╪══════╪═════════╡
│ 1001    ┆ ALT     ┆ 1       ┆ 80.0 ┆ Y       │
│ 1001    ┆ ALT     ┆ 2       ┆ 80.0 ┆ Y       │
│ 1001    ┆ ALT     ┆ 3       ┆ 40.0 ┆ null    │
└─────────┴─────────┴─────────┴──────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/core/_flag_mixin.py:443` (`flag_extreme`), `:706-736` (`_flag_extreme`) and the table `_FLAG_MODE_PARAMS` at `:42-57`.

What: add `order_by=` to the `max` and `min` modes. With `order_by`, the tied records compete on that order and the first one gets the flag. `_flag_ranked` already does this work, so `_flag_extreme` passes the tie to it. With no `order_by`, the result stays as today, and the verb warns with the number of groups that have a tie.

```python
# before (end of _flag_extreme)
expr = pl.when(row_cond).then(pl.lit(flag_value)).otherwise(false_lit).alias(target)
return self._chain(expr, verb="flag")

# after
if order_cols:
    # The tied extreme records compete on order_by: one record per group.
    return self._flag_ranked(
        target,
        criteria_lower="first",
        grps=grps,
        order_cols=order_cols,
        where_expr=row_cond,
        flag_all=False,
        flag_value=flag_value,
        false_lit=false_lit,
    )
expr = pl.when(row_cond).then(pl.lit(flag_value)).otherwise(false_lit).alias(target)
return self._chain(expr, verb="flag")
```

In `_FLAG_MODE_PARAMS`, add `"max"` and `"min"` to the entry `"order_by"`. `flag()` passes `order_cols` to `_flag_extreme`, and `flag_extreme` gets the new argument `order_by`.

Weakness: a call with no `order_by` still flags each tied record, now with a warning that needs a data read when the verb is called. To make one record the default is a behaviour change that needs an ADR line.

**Result once corrected.** The new call gives `order_by`:

```python
out = (
    adlb.adam
    .flag_extreme(
        "ANL01FL", value_col="AVAL", mode="max", by=["USUBJID", "PARAMCD"], order_by="AVISITN"
    )
    .to_frame()
)
```

Expected (not run). admiral `derive_var_extreme_flag(by_vars = exprs(USUBJID, PARAMCD), order = exprs(desc(AVAL), AVISITN), mode = "first")` flags the same record:

```text
shape: (3, 5)
┌─────────┬─────────┬─────────┬──────┬─────────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL ┆ ANL01FL │
│ ---     ┆ ---     ┆ ---     ┆ ---  ┆ ---     │
│ str     ┆ str     ┆ i64     ┆ f64  ┆ str     │
╞═════════╪═════════╪═════════╪══════╪═════════╡
│ 1001    ┆ ALT     ┆ 1       ┆ 80.0 ┆ Y       │
│ 1001    ┆ ALT     ┆ 2       ┆ 80.0 ┆ null    │
│ 1001    ┆ ALT     ┆ 3       ┆ 40.0 ┆ null    │
└─────────┴─────────┴─────────┴──────┴─────────┘
```

The call with no `order_by` gives the table of today and this warning (expected text): `flag('ANL01FL', criteria='max'): 1 group(s) have more than one record at the extreme value, and each one gets the flag. Give order_by= to flag one record.`

### BDS-F06. Medium. `on_treatment`: a missing ADT gives null, admiral gives Y

**The issue.** 1. The programmer derives ONTRTFL: `on_treatment("ONTRTFL", adt="ADT", trtsdt="TRTSDT", trtedt="TRTEDT")`.
2. One record has no ADT (the collection date is missing). The subject has a treatment start date.
3. Fleet gives a null ONTRTFL on this record.

Why it is in doubt: the docstring names admiral `derive_var_ontrtfl` as its reference. In admiral, the first rule is: "`start_date` is missing and `ref_start_date` is non-missing" gives "Y". The admiral reason is conservative: a record with no date cannot be shown to be off treatment. Fleet gives the opposite value and its docstring does not say so.

The other rules were checked and are correct: the two ends are inclusive, a null TRTEDT is open-ended, a null TRTSDT gives null, and the start comparison keeps the time when the two columns are date-times.

Downstream effect: a treatment-emergent or on-treatment summary from ONTRTFL leaves out the record that an admiral program includes. A QC compare shows a difference on each record with a missing date.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

advs = pl.from_repr("""\
┌─────────┬────────────┬────────────┬────────────┐
│ USUBJID ┆ ADT        ┆ TRTSDT     ┆ TRTEDT     │
│ ---     ┆ ---        ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════════╡
│ 1001    ┆ null       ┆ 2020-01-01 ┆ 2020-01-10 │
│ 1001    ┆ 2020-01-05 ┆ 2020-01-01 ┆ 2020-01-10 │
└─────────┴────────────┴────────────┴────────────┘
""")

out = (
    advs.adam
    .on_treatment("ONTRTFL", adt="ADT", trtsdt="TRTSDT", trtedt="TRTEDT")
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (2, 5)
┌─────────┬────────────┬────────────┬────────────┬─────────┐
│ USUBJID ┆ ADT        ┆ TRTSDT     ┆ TRTEDT     ┆ ONTRTFL │
│ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---     │
│ str     ┆ date       ┆ date       ┆ date       ┆ str     │
╞═════════╪════════════╪════════════╪════════════╪═════════╡
│ 1001    ┆ null       ┆ 2020-01-01 ┆ 2020-01-10 ┆ null    │
│ 1001    ┆ 2020-01-05 ┆ 2020-01-01 ┆ 2020-01-10 ┆ Y       │
└─────────┴────────────┴────────────┴────────────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/adam/utils.py:146-150` (function `on_treatment`) and the verb at `src/fleet/adam/namespace.py:365`.

What: add an argument `missing_adt`, with the admiral rule as the default, and state the rule in the docstring.

```python
# before
on_trt = started & (adt_d <= end_d)
if open_ended:
    on_trt = on_trt | (end_d.is_null() & started)

# after
on_trt = started & (adt_d <= end_d)
if open_ended:
    on_trt = on_trt | (end_d.is_null() & started)
if missing_adt == "Y":
    # admiral derive_var_ontrtfl: no date and a treatment start is on treatment.
    on_trt = on_trt | (adt_d.is_null() & start_d.is_not_null())
```

The verb gets `missing_adt: Literal["Y", "null"] = "Y"` and passes it on.

Weakness: `--DTC` text with a partial date reads as a null date, so a record with ADT "2020-01" also becomes "Y" with the admiral default. The default is a clinical rule, so it is a domain question for Mahdi. If Fleet keeps null, only the docstring changes: "A missing ADT gives null. admiral gives Y."

**Result once corrected.** The same call, with the admiral default. Expected (not run), equal to admiral `derive_var_ontrtfl`:

```text
shape: (2, 5)
┌─────────┬────────────┬────────────┬────────────┬─────────┐
│ USUBJID ┆ ADT        ┆ TRTSDT     ┆ TRTEDT     ┆ ONTRTFL │
│ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---     │
│ str     ┆ date       ┆ date       ┆ date       ┆ str     │
╞═════════╪════════════╪════════════╪════════════╪═════════╡
│ 1001    ┆ null       ┆ 2020-01-01 ┆ 2020-01-10 ┆ Y       │
│ 1001    ┆ 2020-01-05 ┆ 2020-01-01 ┆ 2020-01-10 ┆ Y       │
└─────────┴────────────┴────────────┴────────────┴─────────┘
```

With `missing_adt="null"` the first record keeps a null ONTRTFL, as today.

### BDS-F07. Medium. `baseline`, `chg`, `pchg`, `criterion`, `flag`, `derive_locf_records`: NaN is not read as missing

**The issue.** Background for a SAS programmer: a Polars float column has two "empty" values. `null` is the missing value, as the SAS `.`. `NaN` ("not a number") is a float value. It comes from a CSV file that holds the text "NaN", from numpy data, or from a calculation such as 0/0. In a comparison, Polars treats NaN as larger than each number, so `NaN > 100` is true.

1. `nrind` and `atoxgr` read NaN as missing. Their docstrings say so.
2. The other BDS verbs do not. Three sub-cases are shown below.
3. Sub-case A: the baseline AVAL is NaN. `baseline` gives BASE NaN, `chg` and `pchg` give NaN, and `criterion(CHG > 0)` gives CRIT1FL "Y" and CRIT1FN 1 on each record of the subject.
4. Sub-case B: `flag_last(where=AVAL > 100)` gives the flag to the NaN record of visit 16. The correct record is visit 0 (AVAL 150).
5. Sub-case C: `derive_locf_records` does not impute the NaN record of visit 16, because NaN is "not null".

Why it is wrong: ADR-0033 says that a criterion on a missing value is missing. ADaMIG has one missing value for a numeric variable. In a SAS dataset, each of these values is the missing value. R (admiral) treats NaN as NA in `is.na()`. So a QC program in SAS or admiral gives a missing result on these records, and Fleet gives a positive one.

Downstream effect: a responder table counts a subject with no baseline as "increase from baseline". An analysis flag falls on a record with no value. A LOCF analysis misses a record.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_cols(12)
by = ["USUBJID", "PARAMCD"]

# Sub-case A: the baseline value is NaN
nan_base = pl.from_repr("""\
┌─────────┬─────────┬─────────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  ┆ ABLFL │
│ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   ┆ str   │
╞═════════╪═════════╪═════════╪═══════╪═══════╡
│ 1001    ┆ SBP     ┆ 0       ┆ NaN   ┆ Y     │
│ 1001    ┆ SBP     ┆ 8       ┆ 130.0 ┆ null  │
└─────────┴─────────┴─────────┴───────┴───────┘
""")
a = (
    nan_base.adam
    .baseline("BASE")
    .chg("CHG")
    .pchg("PCHG")
    .criterion(1, condition=pl.col("CHG") > 0, description="Increase from baseline")
    .to_frame()
)
print(a.drop("PARAMCD", "CRIT1"))

# Sub-cases B and C: the last record is NaN
nan_last = pl.from_repr("""\
┌─────────┬─────────┬─────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  │
│ ---     ┆ ---     ┆ ---     ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   │
╞═════════╪═════════╪═════════╪═══════╡
│ 1002    ┆ SBP     ┆ 0       ┆ 150.0 │
│ 1002    ┆ SBP     ┆ 8       ┆ 90.0  │
│ 1002    ┆ SBP     ┆ 16      ┆ NaN   │
└─────────┴─────────┴─────────┴───────┘
""")
b = (
    nan_last.adam
    .flag_last("ANL01FL", order_by="AVISITN", by=by, where=pl.col("AVAL") > 100)
    .to_frame()
)
print(b)

visits = pl.from_repr("""\
┌─────────┐
│ AVISITN │
│ ---     │
│ i64     │
╞═════════╡
│ 0       │
│ 8       │
│ 16      │
└─────────┘
""")
c = (
    nan_last.adam
    .derive_locf_records(dataset_ref=visits, by=by, order_by="AVISITN")
    .to_frame()
)
print(c)
```

Output today (run now):

```text
shape: (2, 9)
┌─────────┬─────────┬───────┬───────┬──────┬─────┬──────┬─────────┬─────────┐
│ USUBJID ┆ AVISITN ┆ AVAL  ┆ ABLFL ┆ BASE ┆ CHG ┆ PCHG ┆ CRIT1FL ┆ CRIT1FN │
│ ---     ┆ ---     ┆ ---   ┆ ---   ┆ ---  ┆ --- ┆ ---  ┆ ---     ┆ ---     │
│ str     ┆ i64     ┆ f64   ┆ str   ┆ f64  ┆ f64 ┆ f64  ┆ str     ┆ i32     │
╞═════════╪═════════╪═══════╪═══════╪══════╪═════╪══════╪═════════╪═════════╡
│ 1001    ┆ 0       ┆ NaN   ┆ Y     ┆ NaN  ┆ NaN ┆ NaN  ┆ Y       ┆ 1       │
│ 1001    ┆ 8       ┆ 130.0 ┆ null  ┆ NaN  ┆ NaN ┆ NaN  ┆ Y       ┆ 1       │
└─────────┴─────────┴───────┴───────┴──────┴─────┴──────┴─────────┴─────────┘
shape: (3, 5)
┌─────────┬─────────┬─────────┬───────┬─────────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  ┆ ANL01FL │
│ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---     │
│ str     ┆ str     ┆ i64     ┆ f64   ┆ str     │
╞═════════╪═════════╪═════════╪═══════╪═════════╡
│ 1002    ┆ SBP     ┆ 0       ┆ 150.0 ┆ null    │
│ 1002    ┆ SBP     ┆ 8       ┆ 90.0  ┆ null    │
│ 1002    ┆ SBP     ┆ 16      ┆ NaN   ┆ Y       │
└─────────┴─────────┴─────────┴───────┴─────────┘
shape: (3, 5)
┌─────────┬─────────┬─────────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  ┆ DTYPE │
│ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   ┆ str   │
╞═════════╪═════════╪═════════╪═══════╪═══════╡
│ 1002    ┆ SBP     ┆ 0       ┆ 150.0 ┆ null  │
│ 1002    ┆ SBP     ┆ 8       ┆ 90.0  ┆ null  │
│ 1002    ┆ SBP     ┆ 16      ┆ NaN   ┆ null  │
└─────────┴─────────┴─────────┴───────┴───────┘
```

**Proposed solution.** Where and what, in two parts.

Part 1: the verbs that read AVAL and BASE themselves. `src/fleet/adam/utils.py:36-60` (`baseline`, `chg`, `pchg`) and `src/fleet/adam/namespace.py:842` (`derive_locf_records`). Read NaN as null, as `nrind` does at `utils.py:102`.

```python
# before (utils.py, chg)
return (pl.col(aval).cast(pl.Float64) - pl.col(base).cast(pl.Float64)).alias(target)

# after
def _num(name: str) -> pl.Expr:
    """A numeric column as Float64, with NaN read as missing (as SAS and R)."""
    return pl.col(name).cast(pl.Float64).fill_nan(None)

return (_num(aval) - _num(base)).alias(target)
```

`pchg` uses `_num` for `a` and `b`. `baseline` wraps its `.then(pl.col(aval))` value in the same way for a float column. `derive_locf_records` uses `is_null = pl.col(analysis_var).is_null() | pl.col(analysis_var).is_nan()` for a float column and writes null in place of NaN before the fill.

Part 2: the verbs that take a condition from the programmer. `src/fleet/core/_flag_mixin.py:266-268` (`flag`, for `where` and for an expression criteria) and `:986-989` (`criterion`). The verb cannot change the condition. It can count the NaN values in the float columns that the condition reads, and stop.

```python
# new helper, called by flag() and criterion() with the condition
def _refuse_nan(self, verb: str, condition: pl.Expr) -> None:
    schema = self._lazy.collect_schema()
    cols = [c for c in condition.meta.root_names() if schema.get(c) in (pl.Float32, pl.Float64)]
    if not cols:
        return
    counts = self._lazy.select(pl.col(cols).is_nan().sum()).collect().row(0, named=True)
    bad = {c: n for c, n in counts.items() if n}
    if bad:
        raise DerivationError(
            f"{verb}: the condition reads NaN values {bad}. Polars orders NaN above each "
            "number, so 'AVAL > 100' is true for NaN. Make them missing first: "
            "derivation('AVAL', expression=pl.col('AVAL').fill_nan(None))."
        )
```

Weakness: part 2 reads the data when the verb is called, as `qtc` and `baseline` already do. This costs time on a large lazy frame. Part 1 changes a stored NaN to null in BASE, CHG, PCHG and in the AVAL of an imputed record. A new short ADR must state "NaN is read as missing in each BDS verb".

**Result once corrected.** The same calls. Expected (not run).

Sub-case A, equal to admiral `derive_var_base`, `derive_var_chg`, `derive_var_pchg` and `derive_vars_crit_flag` on a missing AVAL:

```text
shape: (2, 9)
┌─────────┬─────────┬───────┬───────┬──────┬──────┬──────┬─────────┬─────────┐
│ USUBJID ┆ AVISITN ┆ AVAL  ┆ ABLFL ┆ BASE ┆ CHG  ┆ PCHG ┆ CRIT1FL ┆ CRIT1FN │
│ ---     ┆ ---     ┆ ---   ┆ ---   ┆ ---  ┆ ---  ┆ ---  ┆ ---     ┆ ---     │
│ str     ┆ i64     ┆ f64   ┆ str   ┆ f64  ┆ f64  ┆ f64  ┆ str     ┆ i32     │
╞═════════╪═════════╪═══════╪═══════╪══════╪══════╪══════╪═════════╪═════════╡
│ 1001    ┆ 0       ┆ NaN   ┆ Y     ┆ null ┆ null ┆ null ┆ null    ┆ null    │
│ 1001    ┆ 8       ┆ 130.0 ┆ null  ┆ null ┆ null ┆ null ┆ null    ┆ null    │
└─────────┴─────────┴───────┴───────┴──────┴──────┴──────┴─────────┴─────────┘
```

Sub-case B stops with this message (expected text): `DerivationError: flag('ANL01FL'): the condition reads NaN values {'AVAL': 1}. Polars orders NaN above each number, so 'AVAL > 100' is true for NaN. Make them missing first: derivation('AVAL', expression=pl.col('AVAL').fill_nan(None)).` After that step, the flag is on the record of visit 0 (AVAL 150).

Sub-case C, equal to admiral `derive_locf_records` on a missing AVAL:

```text
shape: (4, 5)
┌─────────┬─────────┬─────────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  ┆ DTYPE │
│ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   ┆ str   │
╞═════════╪═════════╪═════════╪═══════╪═══════╡
│ 1002    ┆ SBP     ┆ 0       ┆ 150.0 ┆ null  │
│ 1002    ┆ SBP     ┆ 8       ┆ 90.0  ┆ null  │
│ 1002    ┆ SBP     ┆ 16      ┆ 90.0  ┆ LOCF  │
│ 1002    ┆ SBP     ┆ 16      ┆ null  ┆ null  │
└─────────┴─────────┴─────────┴───────┴───────┘
```

The other sub-cases that were reproduced:

| Call | Today | Once corrected |
|---|---|---|
| `pchg("PCHG")` with AVAL NaN and BASE 1 | PCHG NaN | PCHG null |
| `criterion(1, condition=pl.col("AVAL") >= 3, ...)` with AVAL NaN | CRIT1FL "Y", CRIT1FN 1 | DerivationError that names AVAL and the count |
| `flag("X", criteria=pl.col("AVAL") > 2, false_value="N")` with AVAL NaN | "Y" | DerivationError that names AVAL and the count |
| `derive_summary_records(stat="mean")` on a group that holds a NaN | AVAL NaN on the new record | mean of the other values (null when there is none) |
| `bsa(...)` with a negative weight | BSA NaN | BSA null (see BDS-F16) |

### BDS-F08. Medium (ADR question). `atoxgr`: triglycerides of exactly 150 mg/dL give grade 0

**The issue.** 1. The programmer grades triglycerides with CTCAE v5: `atoxgr("ATOXGRH", system="ctcae_v5_uscv", direction="H", ...)`.
2. A record has AVAL 150 mg/dL. In conventional units the results are whole numbers, so this exact value is common.
3. Fleet gives grade "0". The SI file gives "0" for exactly 1.71 mmol/L.

Why it is in question: Fleet follows admiral, whose code is `AVAL > 150 ~ "1"` (and `> 1.71` in SI). ADR-0014 decided that the criteria come from admiral. But the CTCAE text for grade 1 has no ">" sign at the lower limit, so 150 is inside grade 1.

CTCAE v5.0, Hypertriglyceridemia:

> Grade 1: 150 mg/dL - 300 mg/dL; 1.71 mmol/L - 3.42 mmol/L.
> Grade 2: >300 mg/dL - 500 mg/dL; >3.42 mmol/L - 5.7 mmol/L.
> Grade 3: >500 mg/dL - 1000 mg/dL; >5.7 mmol/L - 11.4 mmol/L.
> Grade 4: >1000 mg/dL; >11.4 mmol/L; life-threatening consequences.

The upper limits are correct in Fleet: 300 is grade 1, and a value above 300 is grade 2.

Downstream effect: a subject with triglycerides of exactly 150 mg/dL is in the grade 0 row of the shift table, where a hand check against the CTCAE table puts the subject in grade 1. A QC program with admiral gives the same 0.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

conventional = pl.from_repr("""\
┌─────────┬──────────────────────┬───────┬───────┐
│ USUBJID ┆ ATOXDSCH             ┆ AVAL  ┆ AVALU │
│ ---     ┆ ---                  ┆ ---   ┆ ---   │
│ str     ┆ str                  ┆ f64   ┆ str   │
╞═════════╪══════════════════════╪═══════╪═══════╡
│ 1001    ┆ Hypertriglyceridemia ┆ 150.0 ┆ mg/dL │
└─────────┴──────────────────────┴───────┴───────┘
""")
si = pl.from_repr("""\
┌─────────┬──────────────────────┬──────┬────────┐
│ USUBJID ┆ ATOXDSCH             ┆ AVAL ┆ AVALU  │
│ ---     ┆ ---                  ┆ ---  ┆ ---    │
│ str     ┆ str                  ┆ f64  ┆ str    │
╞═════════╪══════════════════════╪══════╪════════╡
│ 1001    ┆ Hypertriglyceridemia ┆ 1.71 ┆ mmol/L │
└─────────┴──────────────────────┴──────┴────────┘
""")

out_uscv = (
    conventional.adam
    .atoxgr("ATOXGRH", system="ctcae_v5_uscv", direction="H", term_var="ATOXDSCH",
            unit_var="AVALU")
    .to_frame()
)
print(out_uscv)

out_si = (
    si.adam
    .atoxgr("ATOXGRH", system="ctcae_v5", direction="H", term_var="ATOXDSCH", unit_var="AVALU")
    .to_frame()
)
print(out_si)
```

Output today (run now):

```text
shape: (1, 5)
┌─────────┬──────────────────────┬───────┬───────┬─────────┐
│ USUBJID ┆ ATOXDSCH             ┆ AVAL  ┆ AVALU ┆ ATOXGRH │
│ ---     ┆ ---                  ┆ ---   ┆ ---   ┆ ---     │
│ str     ┆ str                  ┆ f64   ┆ str   ┆ str     │
╞═════════╪══════════════════════╪═══════╪═══════╪═════════╡
│ 1001    ┆ Hypertriglyceridemia ┆ 150.0 ┆ mg/dL ┆ 0       │
└─────────┴──────────────────────┴───────┴───────┴─────────┘
shape: (1, 5)
┌─────────┬──────────────────────┬──────┬────────┬─────────┐
│ USUBJID ┆ ATOXDSCH             ┆ AVAL ┆ AVALU  ┆ ATOXGRH │
│ ---     ┆ ---                  ┆ ---  ┆ ---    ┆ ---     │
│ str     ┆ str                  ┆ f64  ┆ str    ┆ str     │
╞═════════╪══════════════════════╪══════╪════════╪═════════╡
│ 1001    ┆ Hypertriglyceridemia ┆ 1.71 ┆ mmol/L ┆ 0       │
└─────────┴──────────────────────┴──────┴────────┴─────────┘
```

**Proposed solution.** Where: `scripts/regen_grading_criteria.R:40`, the list `OVERRIDES`. The term has 6 arms: missing AVAL, grade 4, grade 3, grade 2, grade 1, else 0. The grade 1 arm is arm 5, and its operator is `gt`.

What: change the operator of arm 5 to `ge`, for the SI and the conventional files of v5 (and v4 and v6 if their text is the same; read each `source$grade_1` first).

```r
# before
OVERRIDES <- list()

# after
trig_lower_limit_inclusive <- function(entry) {
  # CTCAE v5: "150 mg/dL - 300 mg/dL; 1.71 mmol/L - 3.42 mmol/L" has no ">" sign.
  stopifnot(identical(entry$arms[[5]]$then, "1"), identical(entry$arms[[5]]$when$op, "gt"))
  entry$arms[[5]]$when$op <- "ge"
  entry
}
OVERRIDES <- list(
  ctcae_v5 = list("Hypertriglyceridemia" = trig_lower_limit_inclusive),
  ctcae_v5_uscv = list("Hypertriglyceridemia" = trig_lower_limit_inclusive)
)
```

If BDS-F03 is also accepted, the two lists are merged with `modifyList`.

Weakness: Fleet then differs from admiral at exactly 150 mg/dL and 1.71 mmol/L, so the frozen admiral grid test needs these rows in a list of accepted differences, and ADR-0014 needs one line. If the study keeps admiral, no code changes, and the docstring of `atoxgr` states the admiral limit.

**Result once corrected.** The same calls. There are two possible outcomes. Mahdi decides (domain question).

Outcome A, the study keeps admiral (no code change). Expected (not run), equal to admiral `derive_var_atoxgr_dir`:

```text
┌─────────┬──────────────────────┬───────┬────────┬─────────┐
│ USUBJID ┆ ATOXDSCH             ┆ AVAL  ┆ AVALU  ┆ ATOXGRH │
╞═════════╪══════════════════════╪═══════╪════════╪═════════╡
│ 1001    ┆ Hypertriglyceridemia ┆ 150.0 ┆ mg/dL  ┆ 0       │
│ 1001    ┆ Hypertriglyceridemia ┆ 1.71  ┆ mmol/L ┆ 0       │
└─────────┴──────────────────────┴───────┴────────┴─────────┘
```

Outcome B, Fleet follows the CTCAE text (override). Expected (not run):

```text
┌─────────┬──────────────────────┬───────┬────────┬─────────┐
│ USUBJID ┆ ATOXDSCH             ┆ AVAL  ┆ AVALU  ┆ ATOXGRH │
╞═════════╪══════════════════════╪═══════╪════════╪═════════╡
│ 1001    ┆ Hypertriglyceridemia ┆ 150.0 ┆ mg/dL  ┆ 1       │
│ 1001    ┆ Hypertriglyceridemia ┆ 1.71  ┆ mmol/L ┆ 1       │
└─────────┴──────────────────────┴───────┴────────┴─────────┘
```

In the two outcomes, 149.9 mg/dL is grade 0 and 150.1 mg/dL is grade 1.

### BDS-F09. Low. `flag_relative`: a tie on the sort value follows the input row order

**The issue.** 1. The programmer flags the records before the first PD, without the PD record: `flag_relative(..., when="before", inclusive=False, order_by="ADT")`.
2. The subject has two response records on the same date: one SD and one PD.
3. The SD record of that date gets "Y" when it is before the PD record in the input, and null when it is after it.
4. No warning is shown in the two cases.

Why it is wrong: the result of a derivation must not depend on the row order of the input, unless the documentation says so. The docstring of `flag_relative` does not state a tie rule. `pick` warns on a tie (ADR-0024), `seq(check_uniqueness=True)` warns, and admiral `derive_var_relative_flag` warns "Dataset contains duplicate records with respect to USUBJID and ADT".

Downstream effect: two runs on the same data, sorted in a different way, give a different ANLzzFL. A QC compare then shows a difference that has no clinical cause, and the reason is difficult to find.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adrs = pl.from_repr("""\
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ 1001    ┆ 2020-01-01 ┆ SD    │
│ 1001    ┆ 2020-01-02 ┆ SD    │
│ 1001    ┆ 2020-01-02 ┆ PD    │
└─────────┴────────────┴───────┘
""")

is_pd = pl.col("AVALC") == "PD"

out = (
    adrs.adam
    .flag_relative("ANL01FL", when="before", condition=is_pd, order_by="ADT", inclusive=False)
    .to_frame()
)
print(out)

# The same records, in the opposite input order
out_reversed = (
    adrs.reverse().adam
    .flag_relative("ANL01FL", when="before", condition=is_pd, order_by="ADT", inclusive=False)
    .to_frame()
)
print(out_reversed)
```

Output today (run now):

```text
shape: (3, 4)
┌─────────┬────────────┬───────┬─────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ ANL01FL │
│ ---     ┆ ---        ┆ ---   ┆ ---     │
│ str     ┆ date       ┆ str   ┆ str     │
╞═════════╪════════════╪═══════╪═════════╡
│ 1001    ┆ 2020-01-01 ┆ SD    ┆ Y       │
│ 1001    ┆ 2020-01-02 ┆ SD    ┆ Y       │
│ 1001    ┆ 2020-01-02 ┆ PD    ┆ null    │
└─────────┴────────────┴───────┴─────────┘
shape: (3, 4)
┌─────────┬────────────┬───────┬─────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ ANL01FL │
│ ---     ┆ ---        ┆ ---   ┆ ---     │
│ str     ┆ date       ┆ str   ┆ str     │
╞═════════╪════════════╪═══════╪═════════╡
│ 1001    ┆ 2020-01-02 ┆ PD    ┆ null    │
│ 1001    ┆ 2020-01-02 ┆ SD    ┆ null    │
│ 1001    ┆ 2020-01-01 ┆ SD    ┆ Y       │
└─────────┴────────────┴───────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/core/_flag_mixin.py:793-799`, at the start of `_flag_relative`, after the checks of `condition` and `order_cols`.

What: count the keys `by` + `order_by` that are not unique, and warn, as `seq(check_uniqueness=True)` does at `src/fleet/core/_verb_mixin.py:2260-2275`. State the tie rule in the docstring: "Records that tie on order_by keep their input order."

```python
# after the two 'requires' checks, new lines
keys = [*grps, *order_cols]
n_rows, n_keys = (
    self._lazy.select(pl.len(), pl.struct(keys).n_unique()).collect().row(0)
)
if n_keys < n_rows:
    warnings.warn(
        f"flag('{target}', criteria='{criteria_lower}'): {n_rows - n_keys} record(s) tie "
        f"on {keys}. A tie keeps the input row order, so the flag of a record that ties "
        "with the landmark depends on that order. Add a key to order_by.",
        stacklevel=3,
    )
```

Weakness: the check reads the key columns when the verb is called, which costs time on a large lazy frame. The flag values do not change.

**Result once corrected.** The same call gives the same table as today, and this warning (expected text, not run): `UserWarning: flag('ANL01FL', criteria='before'): 1 record(s) tie on ['USUBJID', 'ADT']. A tie keeps the input row order, so the flag of a record that ties with the landmark depends on that order. Add a key to order_by.`

The programmer then adds a key, for example the sequence number of the source record:

```python
out = (
    adrs.adam
    .flag_relative(
        "ANL01FL", when="before", condition=is_pd, order_by=["ADT", "RSSEQ"], inclusive=False
    )
    .to_frame()
)
```

With RSSEQ 1, 2, 3 on the three records, the expected result (not run) is the same for each input order, and equal to admiral `derive_var_relative_flag(order = exprs(ADT, RSSEQ))`:

```text
┌─────────┬────────────┬───────┬───────┬─────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ RSSEQ ┆ ANL01FL │
╞═════════╪════════════╪═══════╪═══════╪═════════╡
│ 1001    ┆ 2020-01-01 ┆ SD    ┆ 1     ┆ Y       │
│ 1001    ┆ 2020-01-02 ┆ SD    ┆ 2     ┆ Y       │
│ 1001    ┆ 2020-01-02 ┆ PD    ┆ 3     ┆ null    │
└─────────┴────────────┴───────┴───────┴─────────┘
```

### BDS-F10. Low (ADR question). `atoxgr`: GGT at exactly 2.0 x baseline gives grade 0

**The issue.** 1. The programmer grades GGT and ALP with CTCAE v5. The two subjects have an abnormal baseline (BNRIND HIGH, BASE 60).
2. The two records have AVAL 120, which is exactly 2.0 x baseline.
3. Fleet gives grade "0" for GGT and grade "1" for ALP.

Why it is in question: the CTCAE text is the same for the two terms, so the grade must be the same. Fleet follows admiral, whose code is `AVAL > 2 * BASE` for GGT and `AVAL >= 2 * BASE` for ALP. ADR-0014 decided that the criteria come from admiral.

CTCAE v5.0, GGT increased and Alkaline phosphatase increased, grade 1 (same words in the two terms):

> >ULN - 2.5 x ULN if baseline was normal; 2.0 - 2.5 x baseline if baseline was abnormal.

"2.0 - 2.5 x baseline" has no ">" sign, so exactly 2.0 x baseline is grade 1. For ALT and AST the admiral code uses `>=` at "1.5 - 3.0 x baseline", which agrees with this reading.

Downstream effect: small. Only a value that is exactly 2.0 x baseline changes, from grade 0 to grade 1.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adlb = pl.from_repr("""\
┌─────────┬────────────────────────────────┬───────┬───────┬───────┬──────┬────────┐
│ USUBJID ┆ ATOXDSCH                       ┆ AVAL  ┆ AVALU ┆ ANRHI ┆ BASE ┆ BNRIND │
│ ---     ┆ ---                            ┆ ---   ┆ ---   ┆ ---   ┆ ---  ┆ ---    │
│ str     ┆ str                            ┆ f64   ┆ str   ┆ f64   ┆ f64  ┆ str    │
╞═════════╪════════════════════════════════╪═══════╪═══════╪═══════╪══════╪════════╡
│ 1001    ┆ GGT increased                  ┆ 120.0 ┆ U/L   ┆ 40.0  ┆ 60.0 ┆ HIGH   │
│ 1001    ┆ Alkaline phosphatase increased ┆ 120.0 ┆ U/L   ┆ 40.0  ┆ 60.0 ┆ HIGH   │
└─────────┴────────────────────────────────┴───────┴───────┴───────┴──────┴────────┘
""")

out = (
    adlb.adam
    .atoxgr("ATOXGRH", system="ctcae_v5", direction="H", term_var="ATOXDSCH", unit_var="AVALU")
    .to_frame()
)
print(out.drop("USUBJID", "AVALU"))
```

Output today (run now):

```text
shape: (2, 6)
┌────────────────────────────────┬───────┬───────┬──────┬────────┬─────────┐
│ ATOXDSCH                       ┆ AVAL  ┆ ANRHI ┆ BASE ┆ BNRIND ┆ ATOXGRH │
│ ---                            ┆ ---   ┆ ---   ┆ ---  ┆ ---    ┆ ---     │
│ str                            ┆ f64   ┆ f64   ┆ f64  ┆ str    ┆ str     │
╞════════════════════════════════╪═══════╪═══════╪══════╪════════╪═════════╡
│ GGT increased                  ┆ 120.0 ┆ 40.0  ┆ 60.0 ┆ HIGH   ┆ 0       │
│ Alkaline phosphatase increased ┆ 120.0 ┆ 40.0  ┆ 60.0 ┆ HIGH   ┆ 1       │
└────────────────────────────────┴───────┴───────┴──────┴────────┴─────────┘
```

**Proposed solution.** Where: `scripts/regen_grading_criteria.R:40`, the list `OVERRIDES`. The GGT term has 10 arms. Arm 9 is the grade 1 arm for an abnormal baseline: an `and` of the BNRIND test and the comparison `gt` with `2 * BASE`.

What: change that comparison to `ge`, in the v5 and v6 files (SI and conventional).

```r
# before
OVERRIDES <- list()

# after
ggt_two_times_baseline_inclusive <- function(entry) {
  # CTCAE v5: "2.0 - 2.5 x baseline if baseline was abnormal", as for ALP.
  arm <- entry$arms[[9]]
  stopifnot(identical(arm$then, "1"), identical(arm$when$args[[2]]$op, "gt"))
  entry$arms[[9]]$when$args[[2]]$op <- "ge"
  entry
}
ggt <- list("GGT increased" = ggt_two_times_baseline_inclusive)
OVERRIDES <- list(ctcae_v5 = ggt, ctcae_v5_uscv = ggt, ctcae_v6 = ggt, ctcae_v6_uscv = ggt)
```

Weakness: Fleet then differs from admiral on GGT at exactly 2.0 x baseline. The frozen admiral grid test needs these rows in a list of accepted differences, and ADR-0014 needs one line. A report of the inconsistency to the admiral project is the cleaner correction.

**Result once corrected.** The same call. There are two possible outcomes. Mahdi decides (domain question).

Outcome A, the study keeps admiral (no code change). Expected (not run), equal to admiral `derive_var_atoxgr_dir`:

```text
┌────────────────────────────────┬───────┬───────┬──────┬────────┬─────────┐
│ ATOXDSCH                       ┆ AVAL  ┆ ANRHI ┆ BASE ┆ BNRIND ┆ ATOXGRH │
╞════════════════════════════════╪═══════╪═══════╪══════╪════════╪═════════╡
│ GGT increased                  ┆ 120.0 ┆ 40.0  ┆ 60.0 ┆ HIGH   ┆ 0       │
│ Alkaline phosphatase increased ┆ 120.0 ┆ 40.0  ┆ 60.0 ┆ HIGH   ┆ 1       │
└────────────────────────────────┴───────┴───────┴──────┴────────┴─────────┘
```

Outcome B, Fleet follows the CTCAE text (override). Expected (not run):

```text
┌────────────────────────────────┬───────┬───────┬──────┬────────┬─────────┐
│ ATOXDSCH                       ┆ AVAL  ┆ ANRHI ┆ BASE ┆ BNRIND ┆ ATOXGRH │
╞════════════════════════════════╪═══════╪═══════╪══════╪════════╪═════════╡
│ GGT increased                  ┆ 120.0 ┆ 40.0  ┆ 60.0 ┆ HIGH   ┆ 1       │
│ Alkaline phosphatase increased ┆ 120.0 ┆ 40.0  ┆ 60.0 ┆ HIGH   ┆ 1       │
└────────────────────────────────┴───────┴───────┴──────┴────────┴─────────┘
```

### BDS-F11. Low. `atoxgr`: BNRIND is matched with case

**The issue.** 1. The programmer grades ALT with CTCAE v5 and gives no `indicators=`. The default is `high_indicator = ["HIGH", "H"]`.
2. The two subjects have the same values: AVAL 801, ULN 40, BASE 100. One has BNRIND "HIGH" and the other has BNRIND "High".
3. Fleet gives grade 3 for "HIGH" (baseline rule: 801 is more than 5 x 100) and grade 4 for "High" (ULN rule: 801 is more than 20 x 40).
4. No warning is shown.

Why it is wrong: the docstring says "The term and the unit match without case". A programmer expects the same for the indicator. The value "High" is not in the default list, so the record is read as "baseline was normal" and the ULN rule applies. admiral also matches with case, but there `high_indicator` is a required argument, so the programmer must look at the values. Fleet has a default, so the programmer does not look.

Downstream effect: a subject with an abnormal baseline is graded against ULN. The grade can be higher (as here) or lower than the CTCAE grade, with no message.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adlb = pl.from_repr("""\
┌─────────┬────────────────────────────────────┬───────┬───────┬───────┬───────┬────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU ┆ ANRHI ┆ BASE  ┆ BNRIND │
│ ---     ┆ ---                                ┆ ---   ┆ ---   ┆ ---   ┆ ---   ┆ ---    │
│ str     ┆ str                                ┆ f64   ┆ str   ┆ f64   ┆ f64   ┆ str    │
╞═════════╪════════════════════════════════════╪═══════╪═══════╪═══════╪═══════╪════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 801.0 ┆ U/L   ┆ 40.0  ┆ 100.0 ┆ HIGH   │
│ 1002    ┆ Alanine aminotransferase increased ┆ 801.0 ┆ U/L   ┆ 40.0  ┆ 100.0 ┆ High   │
└─────────┴────────────────────────────────────┴───────┴───────┴───────┴───────┴────────┘
""")

out = (
    adlb.adam
    .atoxgr("ATOXGRH", system="ctcae_v5", direction="H", term_var="ATOXDSCH", unit_var="AVALU")
    .to_frame()
)
print(out.drop("ATOXDSCH", "AVALU"))
```

Output today (run now):

```text
shape: (2, 6)
┌─────────┬───────┬───────┬───────┬────────┬─────────┐
│ USUBJID ┆ AVAL  ┆ ANRHI ┆ BASE  ┆ BNRIND ┆ ATOXGRH │
│ ---     ┆ ---   ┆ ---   ┆ ---   ┆ ---    ┆ ---     │
│ str     ┆ f64   ┆ f64   ┆ f64   ┆ str    ┆ str     │
╞═════════╪═══════╪═══════╪═══════╪════════╪═════════╡
│ 1001    ┆ 801.0 ┆ 40.0  ┆ 100.0 ┆ HIGH   ┆ 3       │
│ 1002    ┆ 801.0 ┆ 40.0  ┆ 100.0 ┆ High   ┆ 4       │
└─────────┴───────┴───────┴───────┴────────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/adam/grading/_expr.py:143`, the `in` operator of `compile_node`.

What: match the indicator without case, as the term and the unit.

```python
# before
return go(args[0]).cast(pl.String).is_in(indicators[name]).fill_null(False)

# after
values = [v.upper() for v in indicators[name]]
return go(args[0]).cast(pl.String).str.to_uppercase().is_in(values).fill_null(False)
```

Update the docstring of `atoxgr`: "The term, the unit and the indicator values match without case."

Weakness: Fleet then differs from admiral when the data hold "High" and the admiral call gives only "HIGH". ADR-0014 needs one line. A second option keeps the exact match and warns when BNRIND holds a value that is in no indicator list and is not NORMAL; that option does not change a grade.

**Result once corrected.** The same call. Expected (not run). admiral `derive_var_atoxgr_dir(high_indicator = c("HIGH", "High"))` gives the same grades:

```text
shape: (2, 6)
┌─────────┬───────┬───────┬───────┬────────┬─────────┐
│ USUBJID ┆ AVAL  ┆ ANRHI ┆ BASE  ┆ BNRIND ┆ ATOXGRH │
│ ---     ┆ ---   ┆ ---   ┆ ---   ┆ ---    ┆ ---     │
│ str     ┆ f64   ┆ f64   ┆ f64   ┆ str    ┆ str     │
╞═════════╪═══════╪═══════╪═══════╪════════╪═════════╡
│ 1001    ┆ 801.0 ┆ 40.0  ┆ 100.0 ┆ HIGH   ┆ 3       │
│ 1002    ┆ 801.0 ┆ 40.0  ┆ 100.0 ┆ High   ┆ 3       │
└─────────┴───────┴───────┴───────┴────────┴─────────┘
```

### BDS-F12. Low. `recode`: a value that is not in the map becomes null with no message

**The issue.** 1. The programmer derives ASEVN from ASEV with a map: MILD 1, MODERATE 2, SEVERE 3.
2. The data hold "Mild" (mixed case) and "LIFE THREATENING" (not in the map).
3. Fleet gives a null ASEVN for these two records.
4. No warning is shown.

Why it is a risk: the docstring says "Unmapped values fall back to default", and the default is null. So the behaviour is documented. But the programmer does not see that values were lost. In SAS, a format with no OTHER= keeps the raw value, and an INPUT of a character value that is not valid writes a note in the log. `assign(ct_map=)` in Fleet keeps the raw value and warns about values that are not in the codelist. `recode` does neither.

Downstream effect: a "worst severity" selection sorts the null ASEVN as the lowest value (`nodup`, ADR-0023), so a LIFE THREATENING event loses against a MILD one. A table by severity has a "missing" row that the programmer did not expect.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adae = pl.from_repr("""\
┌─────────┬──────────────────┐
│ USUBJID ┆ ASEV             │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ 1001    ┆ MILD             │
│ 1002    ┆ Mild             │
│ 1003    ┆ SEVERE           │
│ 1004    ┆ LIFE THREATENING │
└─────────┴──────────────────┘
""")

out = (
    adae.adam
    .recode("ASEVN", source="ASEV", recode_map={"MILD": 1, "MODERATE": 2, "SEVERE": 3})
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (4, 3)
┌─────────┬──────────────────┬───────┐
│ USUBJID ┆ ASEV             ┆ ASEVN │
│ ---     ┆ ---              ┆ ---   │
│ str     ┆ str              ┆ i64   │
╞═════════╪══════════════════╪═══════╡
│ 1001    ┆ MILD             ┆ 1     │
│ 1002    ┆ Mild             ┆ null  │
│ 1003    ┆ SEVERE           ┆ 3     │
│ 1004    ┆ LIFE THREATENING ┆ null  │
└─────────┴──────────────────┴───────┘
```

**Proposed solution.** Where: `src/fleet/adam/_mixins.py:398-403`, at the end of `recode`.

What: when `default` is `None`, read the distinct values of the source and warn about the non-null values that are not a key of the map. `assign` has the same kind of check in `_warn_invalid_values` (`src/fleet/core/_verb_mixin.py:1154`).

```python
# before
expr = (
    pl.col(source)
    .replace_strict(recode_map, default=default_expr, return_dtype=return_dtype)
    .alias(target)
)
return self._chain(expr, verb="recode")

# after
if default is None:
    seen = self._lazy.select(pl.col(source).drop_nulls().unique()).collect().to_series()
    unmapped = sorted(str(v) for v in seen.to_list() if v not in recode_map)
    if unmapped:
        warnings.warn(
            f"recode('{target}'): {len(unmapped)} value(s) of {source} are not in "
            f"recode_map and become null: {unmapped[:10]}. Add them to the map, or give "
            "default=.",
            stacklevel=2,
        )
expr = (
    pl.col(source)
    .replace_strict(recode_map, default=default_expr, return_dtype=return_dtype)
    .alias(target)
)
return self._chain(expr, verb="recode")
```

Weakness: the check reads the source column when the verb is called. A program that maps only some values on purpose now gets a warning; it gives `default=None` in an explicit way or an explicit default to say so (the code must then tell "not given" from "given as None" with a sentinel).

**Result once corrected.** The same call gives the same table as today, and this warning (expected text, not run): `UserWarning: recode('ASEVN'): 2 value(s) of ASEV are not in recode_map and become null: ['LIFE THREATENING', 'Mild']. Add them to the map, or give default=.`

The programmer then completes the map:

```python
severity = {"MILD": 1, "Mild": 1, "MODERATE": 2, "SEVERE": 3, "LIFE THREATENING": 4}
out = adae.adam.recode("ASEVN", source="ASEV", recode_map=severity).to_frame()
```

Expected (not run):

```text
shape: (4, 3)
┌─────────┬──────────────────┬───────┐
│ USUBJID ┆ ASEV             ┆ ASEVN │
│ ---     ┆ ---              ┆ ---   │
│ str     ┆ str              ┆ i64   │
╞═════════╪══════════════════╪═══════╡
│ 1001    ┆ MILD             ┆ 1     │
│ 1002    ┆ Mild             ┆ 1     │
│ 1003    ┆ SEVERE           ┆ 3     │
│ 1004    ┆ LIFE THREATENING ┆ 4     │
└─────────┴──────────────────┴───────┘
```

### BDS-F13. Low. `derive_param`, `derive_summary_records`: `set_values_to` changes a column type or leaves PARAMCD null

**The issue.** `set_values_to` gives the constant values of the new records. Three sub-cases give a result that the programmer does not expect, with no message.

1. Sub-case A: the dataset has a numeric PARAMN. The programmer writes `"PARAMN": "3"` (text, a typing slip). Fleet changes PARAMN to a text column for each record of the dataset, not only for the new record.
2. Sub-case B: the programmer gives PARAM and forgets PARAMCD. Fleet adds the BMI record with a null PARAMCD.
3. Sub-case C: in `derive_summary_records`, the programmer writes `"AVISIT": 99` (a number) for the text column AVISIT. Fleet stores the text "99".

Why it is wrong: ADaMIG 1.3 says that PARAMN is numeric and that PARAMCD is required in a BDS dataset, with a one-to-one relation to PARAM. A record with no PARAMCD breaks the dataset key. admiral `derive_param_computed` stops when `set_values_to` has no PARAMCD. In SAS, a text value for a numeric variable gives a note or an error in the log; here the type of the whole column changes. The cause is the last step of the verb: `pl.concat(..., how="vertical_relaxed")` joins the old and new records and silently takes a common type.

Downstream effect: the define says PARAMN is integer, and the XPT export writes a character variable. A table that selects by PARAMCD loses the new records. A PROC COMPARE against the QC dataset reports a type difference on each record.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

advs = pl.from_repr("""\
┌─────────┬─────────┬────────┬────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---   │
│ str     ┆ str     ┆ i64    ┆ str    ┆ f64   │
╞═════════╪═════════╪════════╪════════╪═══════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0  │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0 │
└─────────┴─────────┴────────┴────────┴───────┘
""")

bmi = pl.col("W") / (pl.col("H") / 100) ** 2
source = {"W": "WEIGHT", "H": "HEIGHT"}
by = ["USUBJID", "AVISIT"]

# Sub-case A: text "3" for the numeric PARAMN
a = (
    advs.adam
    .derive_param(by=by, parameter_filter=source, analysis_value=bmi,
                  set_values_to={"PARAMCD": "BMI", "PARAMN": "3"})
    .to_frame()
)
print(a)

# Sub-case B: PARAMCD is not in set_values_to
b = (
    advs.adam
    .derive_param(by=by, parameter_filter=source, analysis_value=bmi,
                  set_values_to={"PARAM": "Body Mass Index (kg/m2)"})
    .to_frame()
)
print(b)

# Sub-case C: number 99 for the text AVISIT, in derive_summary_records
c = (
    advs.adam
    .derive_summary_records(by=["USUBJID", "PARAMCD"], stat="mean",
                            set_values_to={"DTYPE": "AVERAGE", "AVISIT": 99})
    .to_frame()
)
print(c)
```

Output today (run now):

```text
shape: (3, 5)
┌─────────┬─────────┬────────┬────────┬───────────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL      │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---       │
│ str     ┆ str     ┆ str    ┆ str    ┆ f64       │
╞═════════╪═════════╪════════╪════════╪═══════════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0      │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0     │
│ 1001    ┆ BMI     ┆ 3      ┆ WEEK 1 ┆ 24.221453 │
└─────────┴─────────┴────────┴────────┴───────────┘
shape: (3, 6)
┌─────────┬─────────┬────────┬────────┬───────────┬─────────────────────────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL      ┆ PARAM                   │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---       ┆ ---                     │
│ str     ┆ str     ┆ i64    ┆ str    ┆ f64       ┆ str                     │
╞═════════╪═════════╪════════╪════════╪═══════════╪═════════════════════════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0      ┆ null                    │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0     ┆ null                    │
│ 1001    ┆ null    ┆ null   ┆ WEEK 1 ┆ 24.221453 ┆ Body Mass Index (kg/m2) │
└─────────┴─────────┴────────┴────────┴───────────┴─────────────────────────┘
shape: (4, 6)
┌─────────┬─────────┬────────┬────────┬───────┬─────────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL  ┆ DTYPE   │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---   ┆ ---     │
│ str     ┆ str     ┆ i64    ┆ str    ┆ f64   ┆ str     │
╞═════════╪═════════╪════════╪════════╪═══════╪═════════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0  ┆ null    │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0 ┆ null    │
│ 1001    ┆ WEIGHT  ┆ null   ┆ 99     ┆ 70.0  ┆ AVERAGE │
│ 1001    ┆ HEIGHT  ┆ null   ┆ 99     ┆ 170.0 ┆ AVERAGE │
└─────────┴─────────┴────────┴────────┴───────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/adam/namespace.py:1014-1019` (the checks of `set_values_to` in `derive_param`), `:1126-1127` (the constants of `derive_param`) and `:724-726` (the constants of `derive_summary_records`).

What, in two parts.

Part 1: `derive_param` stops when `set_values_to` has no PARAMCD, as admiral.

```python
# new check, after the check for expressions (line 1019)
if "PARAMCD" not in set_values_to:
    raise DerivationError(
        "derive_param(): set_values_to needs PARAMCD, the code of the new parameter, "
        "for example set_values_to={'PARAMCD': 'BMI', 'PARAM': 'Body Mass Index'}."
    )
```

Part 2: a constant for an existing column must have the kind of that column (number or text). One helper serves the two verbs. `_value_kind` is already in `src/fleet/adam/_mixins.py:103`.

```python
# before (derive_param, lines 1126-1127)
for col_name, col_val in set_values_to.items():
    new_rows = new_rows.with_columns(pl.lit(col_val).alias(col_name))

# after
for col_name, col_val in set_values_to.items():
    new_rows = new_rows.with_columns(_constant(col_name, col_val, df.schema, "derive_param"))

def _constant(name: str, value: Any, schema: pl.Schema, verb: str) -> pl.Expr:
    """A set_values_to constant, in the dtype of the existing column."""
    dtype = schema.get(name)
    if dtype is None or value is None:
        return pl.lit(value).alias(name)
    is_text = dtype in (pl.String, pl.Categorical) or isinstance(dtype, pl.Enum)
    if is_text != isinstance(value, str):
        raise DerivationError(
            f"{verb}(): set_values_to gives {value!r} ({type(value).__name__}) for {name}, "
            f"which is {dtype} in the dataset. Give a value of that type."
        )
    return pl.lit(value).cast(dtype).alias(name)
```

Weakness: a program that relied on the silent change (text "3" into a numeric PARAMN) now stops and needs the number 3. The cast to a Categorical column keeps PARAMCD Categorical, where today it becomes String (see the table).

**Result once corrected.** Sub-case A stops (expected text, not run): `DerivationError: derive_param(): set_values_to gives '3' (str) for PARAMN, which is Int64 in the dataset. Give a value of that type.` The corrected call gives the number:

```python
a = (
    advs.adam
    .derive_param(by=by, parameter_filter=source, analysis_value=bmi,
                  set_values_to={"PARAMCD": "BMI", "PARAMN": 3})
    .to_frame()
)
```

Expected (not run), equal to admiral `derive_param_computed`:

```text
shape: (3, 5)
┌─────────┬─────────┬────────┬────────┬───────────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL      │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---       │
│ str     ┆ str     ┆ i64    ┆ str    ┆ f64       │
╞═════════╪═════════╪════════╪════════╪═══════════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0      │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0     │
│ 1001    ┆ BMI     ┆ 3      ┆ WEEK 1 ┆ 24.221453 │
└─────────┴─────────┴────────┴────────┴───────────┘
```

Sub-case B stops (expected text): `DerivationError: derive_param(): set_values_to needs PARAMCD, the code of the new parameter, for example set_values_to={'PARAMCD': 'BMI', 'PARAM': 'Body Mass Index'}.` admiral `derive_param_computed` stops in the same case.

Sub-case C stops (expected text): `DerivationError: derive_summary_records(): set_values_to gives 99 (int) for AVISIT, which is String in the dataset. Give a value of that type.`

The other sub-case that was reproduced:

| Call | Today | Once corrected |
|---|---|---|
| `derive_param(..., set_values_to={"PARAMCD": "C"})` on a frame where PARAMCD is Categorical | PARAMCD becomes String for each record | PARAMCD stays Categorical |

### BDS-F14. Low. `shift`: a missing category gives a null shift

**The issue.** 1. The programmer derives SHIFT1 from BNRIND and ANRIND: `shift("SHIFT1", baseline_cat="BNRIND", post_cat="ANRIND")`.
2. One subject has no baseline category. One subject has no post-baseline category.
3. Fleet gives a null SHIFT1 on these two records.

Why it is in doubt: the docstring does not say what a missing category gives. admiral `derive_var_shift` has the argument `missing_value = "NULL"` and gives "NULL to LOW" and "NORMAL to NULL", so that the record stays in the shift table in a "missing" row or column. In SAS, `CATX(" to ", BNRIND, ANRIND)` gives "LOW" and "NORMAL" (it drops the missing part), and `BNRIND || " to " || ANRIND` gives " to LOW". So the three tools give three results, and Fleet must state its own.

Downstream effect: a shift table that counts by SHIFT1 loses the subjects with a missing baseline. The row total is then lower than the number of subjects with a post-baseline value. A QC compare against admiral shows a difference on each such record.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

adlb = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ str    ┆ str    │
╞═════════╪════════╪════════╡
│ 1001    ┆ null   ┆ LOW    │
│ 1002    ┆ NORMAL ┆ null   │
│ 1003    ┆ NORMAL ┆ HIGH   │
└─────────┴────────┴────────┘
""")

out = (
    adlb.adam
    .shift("SHIFT1", baseline_cat="BNRIND", post_cat="ANRIND")
    .to_frame()
)
print(out)
```

Output today (run now):

```text
shape: (3, 4)
┌─────────┬────────┬────────┬────────────────┐
│ USUBJID ┆ BNRIND ┆ ANRIND ┆ SHIFT1         │
│ ---     ┆ ---    ┆ ---    ┆ ---            │
│ str     ┆ str    ┆ str    ┆ str            │
╞═════════╪════════╪════════╪════════════════╡
│ 1001    ┆ null   ┆ LOW    ┆ null           │
│ 1002    ┆ NORMAL ┆ null   ┆ null           │
│ 1003    ┆ NORMAL ┆ HIGH   ┆ NORMAL to HIGH │
└─────────┴────────┴────────┴────────────────┘
```

**Proposed solution.** Where: `src/fleet/adam/utils.py:153-155` (function `shift`) and the verb at `src/fleet/adam/namespace.py:424`.

What: add the argument `missing_value`, as admiral, and state the rule in the docstring.

```python
# before
def shift(baseline_cat: str, post_cat: str, target: str = "SHIFT1", sep: str = " to ") -> pl.Expr:
    """Categorical shift string: "<baseline_cat> to <post_cat>"."""
    return (pl.col(baseline_cat) + pl.lit(sep) + pl.col(post_cat)).alias(target)

# after
def shift(
    baseline_cat: str,
    post_cat: str,
    target: str = "SHIFT1",
    sep: str = " to ",
    missing_value: str | None = "NULL",
) -> pl.Expr:
    """Categorical shift string; a missing category reads as *missing_value* (admiral)."""
    def part(name: str) -> pl.Expr:
        text = pl.col(name).cast(pl.String)
        return text if missing_value is None else text.fill_null(missing_value)

    return (part(baseline_cat) + pl.lit(sep) + part(post_cat)).alias(target)
```

`missing_value=None` keeps the result of today (a null shift).

Weakness: with the admiral default, existing outputs change on each record with a missing category, and a record with two missing categories gets "NULL to NULL". The default is a clinical choice, so it is a domain question for Mahdi. If Fleet keeps null as the default, only the docstring changes.

**Result once corrected.** The same call, with the admiral default. Expected (not run), equal to admiral `derive_var_shift(missing_value = "NULL")`:

```text
shape: (3, 4)
┌─────────┬────────┬────────┬────────────────┐
│ USUBJID ┆ BNRIND ┆ ANRIND ┆ SHIFT1         │
│ ---     ┆ ---    ┆ ---    ┆ ---            │
│ str     ┆ str    ┆ str    ┆ str            │
╞═════════╪════════╪════════╪════════════════╡
│ 1001    ┆ null   ┆ LOW    ┆ NULL to LOW    │
│ 1002    ┆ NORMAL ┆ null   ┆ NORMAL to NULL │
│ 1003    ┆ NORMAL ┆ HIGH   ┆ NORMAL to HIGH │
└─────────┴────────┴────────┴────────────────┘
```

With `missing_value=None` the first two records keep a null SHIFT1, as today.

### BDS-F15. Low. Several verbs: a wrong argument gives a raw Polars or Python error

**The issue.** Most Fleet verbs answer a wrong argument with a `DerivationError` that names the verb, the column, and a "did you mean" hint. Twelve calls that were tested do not. They give a raw Polars or Python error. For a programmer who is new to Python, such a message does not say which verb or which argument is wrong.

The three most important sub-cases:

1. Sub-case A: `flag_first(..., by="USUBJID")`, a text and not a list. The message is "column 'D' not found". The cause is that Python reads the text as the list of its letters. `baseline`, `seq` and `nodup` accept a text for `by`, and `flag_extreme` works with one, so the programmer expects the same here.
2. Sub-case B: `criterion(1, condition=pl.col("AVAL"), ...)`, a condition that is a number and not true or false. The result is a `PanicException` from inside Polars. A normal `try ... except Exception` in a batch program does not catch it, so the batch stops with no clean log line. Polars also writes the lines "thread ... panicked" to the error log; they are at the end of the output below.
3. Sub-case C: `derive_summary_records(by=["USUBJIDX"], ...)`, a column name with a typing error. The message is the Polars `ColumnNotFoundError` with the query plan. It does not name the verb.

No wrong value is produced: each of these calls stops. So the severity is low. The issue is the time a programmer loses to find the cause.

Downstream effect: none on the data. The effect is on support and on the batch log.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

advs = pl.from_repr("""\
┌─────────┬─────────┬─────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  │
│ ---     ┆ ---     ┆ ---     ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   │
╞═════════╪═════════╪═════════╪═══════╡
│ 1001    ┆ SBP     ┆ 0       ┆ 120.0 │
│ 1001    ┆ SBP     ┆ 8       ┆ 130.0 │
└─────────┴─────────┴─────────┴───────┘
""")

cases = {
    "A flag_first(by='USUBJID')": lambda: (
        advs.adam.flag_first("AFIRSTFL", order_by="AVISITN", by="USUBJID").to_frame()
    ),
    "B criterion(condition=number)": lambda: (
        advs.adam.criterion(1, condition=pl.col("AVAL"), description="AVAL").to_frame()
    ),
    "C derive_summary_records(by=typo)": lambda: (
        advs.adam
        .derive_summary_records(by=["USUBJIDX"], set_values_to={"DTYPE": "AVERAGE"})
        .to_frame()
    ),
    "D qtc(method=None)": lambda: (
        advs.adam.qtc("QTCF", qt="AVAL", rr="AVAL", method=None).to_frame()
    ),
    "E bmi(round_digits='1')": lambda: (
        advs.adam.bmi("BMI", weight="AVAL", height="AVAL", round_digits="1").to_frame()
    ),
}
for name, call in cases.items():
    try:
        call()
        print(name, "-> no error")
    except BaseException as err:  # PanicException is not an Exception
        print(f"{name} -> {type(err).__name__}: {str(err).splitlines()[0][:150]}")
```

Output today (run now):

```text
A flag_first(by='USUBJID') -> DerivationError: flag('AFIRSTFL'): column 'D' not found in the frame. Available columns: ['USUBJID', 'PARAMCD', 'AVISITN', 'AVAL']
B criterion(condition=number) -> PanicException: no valid schema can be derived for the query: InvalidOperation(ErrString("dtype Float64 not supported in 'not' operation"))
C derive_summary_records(by=typo) -> ColumnNotFoundError: unable to find column "USUBJIDX"; valid columns: ["USUBJID", "PARAMCD", "AVISITN", "AVAL"]
D qtc(method=None) -> AttributeError: 'NoneType' object has no attribute 'lower'
E bmi(round_digits='1') -> TypeError: unsupported operand type(s) for ** or pow(): 'float' and 'str'

thread '<unnamed>' (4211303) panicked at crates/polars-plan/src/plans/builder_ir.rs:215:14:
no valid schema can be derived for the query: InvalidOperation(ErrString("dtype Float64 not supported in 'not' operation"))
note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace
```

**Proposed solution.** Where and what: one small check at the start of each verb. Three sketches for the three main sub-cases.

Sub-case A, `src/fleet/core/_flag_mixin.py:235`:

```python
# before
grps = by or ["USUBJID"]

# after
grps = [by] if isinstance(by, str) else list(by or ["USUBJID"])
```

Also widen the type hint of `by` in `flag`, `flag_first`, `flag_last`, `flag_extreme` and `flag_relative` to `str | list[str] | None`.

Sub-case B, `src/fleet/core/_flag_mixin.py:989`, after the condition text is parsed:

```python
# new lines
kind = self._lazy.select(condition.alias("c")).collect_schema()["c"]
if kind != pl.Boolean:
    raise VerbUsageError(
        f"criterion({number}): condition= gives {kind}, not true or false. Write a "
        "comparison, for example pl.col('AVAL') >= 10."
    )
```

Sub-case C, `src/fleet/adam/namespace.py:704`, before `df = self.to_frame()`:

```python
# new line
self._require_columns("derive_summary_records(by=...)", [*by, analysis_var])
```

`_require_columns` is at `src/fleet/core/_verb_mixin.py:560`. It gives the verb name, the "did you mean" hint and the list of columns.

Weakness: no result changes. Each check needs one test. The schema check of sub-case B resolves the plan schema one more time, which reads no data.

**Result once corrected.** The same calls. Expected messages (not run):

```text
A flag_first(by='USUBJID') -> no error (AFIRSTFL is "Y" on the record of AVISITN 0)
B criterion(condition=number) -> VerbUsageError: criterion(1): condition= gives Float64, not
  true or false. Write a comparison, for example pl.col('AVAL') >= 10.
C derive_summary_records(by=typo) -> DerivationError: derive_summary_records(by=...):
  column(s) 'USUBJIDX' (did you mean 'USUBJID'?) not found in the frame. Available columns:
  ['USUBJID', 'PARAMCD', 'AVISITN', 'AVAL']
D qtc(method=None) -> DerivationError: Unknown QTc method None. Supported: Fridericia, Bazett.
E bmi(round_digits='1') -> VerbUsageError: bmi('BMI'): round_digits= is a whole number or
  None, got '1'.
```

All sub-cases that were reproduced:

| Call | Today | Once corrected |
|---|---|---|
| `flag_first("X", order_by="AVISITN", by="USUBJID")` | DerivationError "column 'D' not found" | works, as `by=["USUBJID"]` |
| `criterion(1, condition=pl.col("AVAL"), description="x")` | PanicException from Polars | VerbUsageError that names `condition=` |
| `derive_summary_records(by=["USUBJIDX"], ...)` | raw ColumnNotFoundError with the query plan | DerivationError with the verb name and a hint |
| `derive_param(by=["USUBJIDX"], ...)` | raw ColumnNotFoundError | DerivationError with the verb name and a hint |
| `derive_param(..., parameter_filter={"AVISITN": "A"})` with AVISITN in `by` | raw DuplicateError | DerivationError: the alias is the name of a `by` column |
| `flag_exists("X", from_dataset=other, on=["USUBJID"])` where `other` has no USUBJID | raw ColumnNotFoundError | DerivationError that names `from_dataset` and the column |
| `atoxgr("G", direction="L", term_var="TX", unit_var="U")` with no column TX | raw ColumnNotFoundError `"TX" not found` | DerivationError with the verb name and a hint |
| `nodup(subset=..., order_by=["A", "B"], keep="first", descending=[True])` | ValueError about the length of `descending` (2 and 3) | DerivationError: `descending` needs one value for each `order_by` column |
| `derive_locf_records(dataset_ref={"AVISITN": [0, 1]}, ...)` | AttributeError: 'dict' object has no attribute 'columns' | VerbUsageError: `dataset_ref` must be a DataFrame |
| `qtc("Q", method=None)` | AttributeError: 'NoneType' object has no attribute 'lower' | DerivationError with the list of methods |
| `bmi("B", weight=..., height=..., round_digits="1")` | TypeError about `**` with 'float' and 'str' | VerbUsageError that names `round_digits=` |
| `baseline("BASE", by=123)` | TypeError: 'int' object is not iterable | VerbUsageError: `by` is a column name or a list of names |

### BDS-F16. Low. `bmi`, `bsa`: no unit guard, and NaN or 0 for impossible inputs

**The issue.** `qtc` stops when a value cannot be in its unit (an RR under 10 ms). `bmi` and `bsa` have no such guard. Three sub-cases are shown.

1. Sub-case A: the height is in metres (1.70), not in centimetres. `bmi` gives 242214.5 kg/m2 and `bsa` gives 0.18 m2. No message is shown.
2. Sub-case B: a negative weight (a data error, -5 kg). `bsa` gives NaN, which is not the missing value (see BDS-F07). `bmi` gives -1.73.
3. Sub-case C: a height of 0. `bmi` gives null, as its docstring says ("as SAS gives a missing value for a division by zero"). `bsa` gives 0.0, which looks like a real value.
4. A fourth sub-case is about types: `bsa` accepts text columns and converts them, and `bmi` on the same columns stops with a Polars error.

Why it is wrong: the docstrings say "weight in kg" and "height in cm", and ADR-0013 set the rule for `qtc` that "the verb stops when a value cannot be in its unit". The same rule fits here: no person has a height under 3 cm. admiral `compute_bmi` and `compute_bsa` have no guard either, so this is a Fleet-only improvement. A BSA of 0 or NaN is not a result of the published formulas for a person.

Downstream effect: a BMI of 242214 enters the summary statistics of a baseline table, or a BMI category ">= 30". A dose by BSA that reads a BSA of 0.18 m2 is wrong by a factor of 10.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

advs = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1001    ┆ 70.0   ┆ 1.7    │
│ 1002    ┆ -5.0   ┆ 170.0  │
│ 1003    ┆ 70.0   ┆ 0.0    │
└─────────┴────────┴────────┘
""")

out = (
    advs.adam
    .bmi("BMI", weight="WEIGHT", height="HEIGHT")
    .bsa("BSA", weight="WEIGHT", height="HEIGHT", method="Mosteller")
    .to_frame()
)
print(out)

# The same data as text columns: bsa converts them, bmi stops
as_text = advs.with_columns(pl.col("WEIGHT", "HEIGHT").cast(pl.String))
print(as_text.adam.bsa("BSA", weight="WEIGHT", height="HEIGHT").to_frame())
print(as_text.adam.bmi("BMI", weight="WEIGHT", height="HEIGHT").to_frame())
```

Output today (run now):

```text
shape: (3, 5)
┌─────────┬────────┬────────┬───────────────┬──────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT ┆ BMI           ┆ BSA      │
│ ---     ┆ ---    ┆ ---    ┆ ---           ┆ ---      │
│ str     ┆ f64    ┆ f64    ┆ f64           ┆ f64      │
╞═════════╪════════╪════════╪═══════════════╪══════════╡
│ 1001    ┆ 70.0   ┆ 1.7    ┆ 242214.532872 ┆ 0.181812 │
│ 1002    ┆ -5.0   ┆ 170.0  ┆ -1.730104     ┆ NaN      │
│ 1003    ┆ 70.0   ┆ 0.0    ┆ null          ┆ 0.0      │
└─────────┴────────┴────────┴───────────────┴──────────┘
shape: (3, 4)
┌─────────┬────────┬────────┬──────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT ┆ BSA      │
│ ---     ┆ ---    ┆ ---    ┆ ---      │
│ str     ┆ str    ┆ str    ┆ f64      │
╞═════════╪════════╪════════╪══════════╡
│ 1001    ┆ 70.0   ┆ 1.7    ┆ 0.181812 │
│ 1002    ┆ -5.0   ┆ 170.0  ┆ NaN      │
│ 1003    ┆ 70.0   ┆ 0.0    ┆ 0.0      │
└─────────┴────────┴────────┴──────────┘
fleet.core.exceptions.DerivationError: Pipeline collection failed (InvalidOperationError): division with 'String' datatypes is not allowed. Verbs in the chain: bmi.
```

**Proposed solution.** Where: `src/fleet/adam/utils.py:85-87` (`bmi`), `:182-198` (`bsa`), and the verbs at `src/fleet/adam/namespace.py:271` and `:462`.

What, in two parts.

Part 1, in the expressions: read the two inputs as Float64 in `bmi` (as `bsa` does), and give null when weight or height is not above 0.

```python
# before (bmi)
height_m = pl.col(height) / 100.0
value = pl.when(pl.col(height) != 0).then(pl.col(weight) / (height_m * height_m))

# after
h = pl.col(height).cast(pl.Float64)
w = pl.col(weight).cast(pl.Float64)
value = pl.when((h > 0) & (w > 0)).then(w / ((h / 100.0) * (h / 100.0)))
```

```python
# before (bsa, last line)
return sas_round(expr, round_digits).alias(target)

# after
expr = pl.when((h > 0) & (w > 0)).then(expr)
return sas_round(expr, round_digits).alias(target)
```

Part 2, in the two verbs: a unit guard, as `qtc` has at `namespace.py:605-627`.

```python
# new lines in bmi() and bsa(), before the _chain call
n_small = (
    self._lazy.select(((pl.col(height).cast(pl.Float64, strict=False) > 0)
                       & (pl.col(height).cast(pl.Float64, strict=False) < 3)).sum())
    .collect()
    .item()
)
if n_small:
    raise DerivationError(
        f"bmi('{target}'): {n_small} {height} value(s) are under 3. Height must be in cm; "
        f"a value in metres needs pl.col('{height}') * 100 first."
    )
```

Weakness: part 2 reads the height column when the verb is called. A negative weight now gives a null BMI where it gave a negative number. The cut-off of 3 cm is a choice; ADR-0013 needs one line that extends the unit rule to `bmi` and `bsa`.

**Result once corrected.** The same call stops because of the record with a height of 1.7 (expected text, not run): `DerivationError: bmi('BMI'): 1 HEIGHT value(s) are under 3. Height must be in cm; a value in metres needs pl.col('HEIGHT') * 100 first.`

After the programmer converts that height to 170 cm, the expected result (not run) is:

```text
shape: (3, 5)
┌─────────┬────────┬────────┬───────────┬──────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT ┆ BMI       ┆ BSA      │
│ ---     ┆ ---    ┆ ---    ┆ ---       ┆ ---      │
│ str     ┆ f64    ┆ f64    ┆ f64       ┆ f64      │
╞═════════╪════════╪════════╪═══════════╪══════════╡
│ 1001    ┆ 70.0   ┆ 170.0  ┆ 24.221453 ┆ 1.818119 │
│ 1002    ┆ -5.0   ┆ 170.0  ┆ null      ┆ null     │
│ 1003    ┆ 70.0   ┆ 0.0    ┆ null      ┆ null     │
└─────────┴────────┴────────┴───────────┴──────────┘
```

The values of the first record are equal to admiral `compute_bmi(170, 70)` and `compute_bsa(170, 70, method = "Mosteller")`.

All sub-cases that were reproduced:

| Call | Today | Once corrected |
|---|---|---|
| `bmi` with WEIGHT 70 and HEIGHT 1.7 (metres) | BMI 242214.5, no message | DerivationError: height must be in cm |
| `bsa` with WEIGHT 70 and HEIGHT 1.7 (metres) | BSA 0.18, no message | DerivationError: height must be in cm |
| `bsa` with WEIGHT -5 | BSA NaN | BSA null |
| `bmi` with WEIGHT -5 | BMI -1.73 | BMI null |
| `bsa` with HEIGHT 0 | BSA 0.0 | BSA null |
| `bmi` with HEIGHT 0 | BMI null | BMI null (no change) |
| `bmi` on text columns "70" and "170" | error: division with 'String' datatypes is not allowed | BMI 24.221453, as `bsa` |

## Part 4. Dates, ADSL, OCCDS and merges (DATE)


Repository `/Users/aboutm/Code/Python/Fleet`, branch `perf/207-flag-ranked-sort`, commit `f9d546a`, Polars 1.44.2. Reference for admiral values: admiral 1.4.1.

How to read the output blocks:

- Each block under "Code today" was run again when this file was built (`build_detail.py` in the same folder). The text block below it is the real output.
- A warning is shown as `UserWarning: text`. A warning that repeats is shown one time.
- An error that stops the program is shown as `ErrorName: text`, with no traceback.
- A long warning or error line is folded at 100 characters.
- An output under "Result once corrected" is expected, not run, unless the text says "run now".


### DATE-F01. Blocker. `occds.treatment_emergent`: a partial or unreadable `--DTC` start date gives TRTEMFL = Y with no message

**Decision (2026-11-27, QC-REPORT Q2).** Fix (b): the verb refuses a partial or unreadable text start or end, and the error names `.date()` (Q2-b, Q2-c). The programmer imputes ASTDT to the first day, but not before TRTSDT (Q2-a, as admiral `min_dates`), and AENDT to the last day. The case grid in QC-REPORT Q2 is the test grid of `.date()` followed by `treatment_emergent`.

**The issue.**

1. The programmer gives the SDTM text `AESTDTC` as `start_date`. The docstring permits it:
   "`--DTC` text is read by its date portion".
2. Fleet reads only a value with a complete date. A partial value (`2023`, `2023-06`) and an
   unreadable value (`10JAN2024`) become null.
3. A null start is rule 3 of the verb: "start_date missing: Y". So each of these AEs gets
   TRTEMFL = Y. Fleet gives no warning.
4. This is wrong for an AE that is clearly out of the treatment period. `2023` is the year before
   TRTSDT 2024-01-10. `2023-06` ended in `2023-07`. `2025` is after TRTEDT + 30 days.
5. The rules: ADR-0012 takes the admiral `derive_var_trtemfl` rule "no start date gives Y". In
   admiral the input is an analysis date (ASTDT), and the admiral ADAE template imputes it first
   (`derive_vars_dt(highest_imputation = "M", min_dates = exprs(TRTSDT))`). ADR-0011 says that
   `first_date` leaves a partial value out "with a warning". This verb reads the same text and is
   silent.
6. Downstream: the TEAE tables count AEs from before the study. The QC program in SAS or admiral
   imputes the partial date and gets a blank flag. PROC COMPARE shows a difference on each such
   record. The same problem occurs for `trtsdt=`: a partial text there gives a null TRTSDT, and
   the subject reads as not treated.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌─────────┬────────────┬────────────┬────────────┬────────────┐
│ USUBJID ┆ AESTDTC    ┆ AEENDTC    ┆ TRTSDT     ┆ TRTEDT     │
│ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ str        ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════════╪════════════╡
│ S1      ┆ 2023       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 │
│ S1      ┆ 2023-06    ┆ 2023-07    ┆ 2024-01-10 ┆ 2024-02-10 │
│ S1      ┆ 2025       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 │
│ S1      ┆ 2024-01    ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 │
│ S1      ┆ 10JAN2024  ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 │
│ S1      ┆ 2024-01-09 ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 │
│ S1      ┆ 2024-01-10 ┆ 2024-01-12 ┆ 2024-01-10 ┆ 2024-02-10 │
└─────────┴────────────┴────────────┴────────────┴────────────┘
""")

adae = (
    ae.adam.occds("ADAE")
    .treatment_emergent(
        "TRTEMFL",
        start_date="AESTDTC",
        end_date="AEENDTC",
        trtsdt="TRTSDT",
        trtedt="TRTEDT",
        end_window=30,
    )
    .to_frame()
)
print(adae)
```

```text
shape: (7, 6)
┌─────────┬────────────┬────────────┬────────────┬────────────┬─────────┐
│ USUBJID ┆ AESTDTC    ┆ AEENDTC    ┆ TRTSDT     ┆ TRTEDT     ┆ TRTEMFL │
│ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---        ┆ ---     │
│ str     ┆ str        ┆ str        ┆ date       ┆ date       ┆ str     │
╞═════════╪════════════╪════════════╪════════════╪════════════╪═════════╡
│ S1      ┆ 2023       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2023-06    ┆ 2023-07    ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2025       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2024-01    ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 10JAN2024  ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2024-01-09 ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ null    │
│ S1      ┆ 2024-01-10 ┆ 2024-01-12 ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
└─────────┴────────────┴────────────┴────────────┴────────────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/adam/occds_namespace.py:125-128` (the `day()` helper and the line
`start, trt_start = day(start_date), day(trtsdt)`).

There are two candidate fixes. Both use the check "the text is not blank and has no complete
date", which is the check of `first_date` (`_mixins.py:1034-1036`).

Fix (a): warn with the count, keep the value.

```python
# before
start, trt_start = day(start_date), day(trtsdt)

# after
start, trt_start = day(start_date), day(trtsdt)
if schema.get(start_date) == pl.String:
    raw = pl.col(start_date)
    start = warn_on_collect(
        start,
        (raw.str.strip_chars().fill_null("") != "") & start.is_null(),
        lambda n, values: (
            f"treatment_emergent('{target}'): {n} value(s) of {start_date} have no complete "
            f"date. They are read as a missing start, so {target} is Y for them. Derive "
            f"ASTDT with .date() first. Values: {values}"
        ),
        dtype=pl.Date,
        shown=raw,
    )
```

Fix (b): refuse. The same check, but the function inside `warn_on_collect` raises
`DerivationError` in place of `warnings.warn`. The same check goes on `trtsdt` and `end_date`.

Weakness: (a) keeps the wrong flag when the programmer does not read the log, and the check is a
Python `map_batches` step, so it adds time (see DATE-F07). (b) stops at `to_frame()`, not at the
verb call, because the plan is lazy; a study with one unreadable value stops until `.date()` is
in the chain. ADR-0012 needs one line for the rule on text input.

**Result once corrected.** Fix (a). The same call. The flags do not change. One warning tells the programmer the count
(expected, not run):

```text
┌─────────┬────────────┬────────────┬────────────┬────────────┬─────────┐
│ USUBJID ┆ AESTDTC    ┆ AEENDTC    ┆ TRTSDT     ┆ TRTEDT     ┆ TRTEMFL │
│ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---        ┆ ---     │
│ str     ┆ str        ┆ str        ┆ date       ┆ date       ┆ str     │
╞═════════╪════════════╪════════════╪════════════╪════════════╪═════════╡
│ S1      ┆ 2023       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2023-06    ┆ 2023-07    ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2025       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2024-01    ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 10JAN2024  ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ S1      ┆ 2024-01-09 ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ null    │
│ S1      ┆ 2024-01-10 ┆ 2024-01-12 ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
└─────────┴────────────┴────────────┴────────────┴────────────┴─────────┘
UserWarning: treatment_emergent('TRTEMFL'): 5 value(s) of AESTDTC have no complete date.
    They are read as a missing start, so TRTEMFL is Y for them. Derive ASTDT with .date() first.
    Values: ['2023', '2023-06', '2025', '2024-01', '10JAN2024']
```

Fix (b). The same call stops (expected, not run):

```text
DerivationError: treatment_emergent('TRTEMFL'): 5 value(s) of AESTDTC have no complete date
    (['2023', '2023-06', '2025', '2024-01', '10JAN2024']). Derive ASTDT with .date() first,
    then pass start_date="ASTDT".
```

The programmer then writes the full chain: imputation first, then the flag. This chain runs
today. The output below is real (run now). It is the result that admiral gives with
`derive_vars_dt(highest_imputation = "M", min_dates = exprs(TRTSDT))` and then
`derive_var_trtemfl(end_window = 30)`.

```python
# the imports and the input frames are the same as in "Code today"
adae = (
    ae.adam.occds("ADAE")
    # Partial start: first day or month, but not before TRTSDT when the range permits it.
    .date("ASTDT", source="AESTDTC", impute="first", highest="M", min_date="TRTSDT")
    # Partial end: last day or month.
    .date("AENDT", source="AEENDTC", impute="last", highest="M")
    .treatment_emergent(
        "TRTEMFL",
        start_date="ASTDT",
        end_date="AENDT",
        trtsdt="TRTSDT",
        trtedt="TRTEDT",
        end_window=30,
    )
    .keep("AESTDTC", "ASTDT", "ASTDTF", "AEENDTC", "AENDT", "TRTSDT", "TRTEDT", "TRTEMFL")
    .to_frame()
)
print(adae)
```

```text
UserWarning: date('ASTDT'): 1 value(s) of AESTDTC are not ISO 8601, so ASTDT is null for them.
    Values: ['10JAN2024']
shape: (7, 8)
┌────────────┬────────────┬────────┬────────────┬────────────┬────────────┬────────────┬─────────┐
│ AESTDTC    ┆ ASTDT      ┆ ASTDTF ┆ AEENDTC    ┆ AENDT      ┆ TRTSDT     ┆ TRTEDT     ┆ TRTEMFL │
│ ---        ┆ ---        ┆ ---    ┆ ---        ┆ ---        ┆ ---        ┆ ---        ┆ ---     │
│ str        ┆ date       ┆ str    ┆ str        ┆ date       ┆ date       ┆ date       ┆ str     │
╞════════════╪════════════╪════════╪════════════╪════════════╪════════════╪════════════╪═════════╡
│ 2023       ┆ 2023-01-01 ┆ M      ┆ null       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ null    │
│ 2023-06    ┆ 2023-06-01 ┆ D      ┆ 2023-07    ┆ 2023-07-31 ┆ 2024-01-10 ┆ 2024-02-10 ┆ null    │
│ 2025       ┆ 2025-01-01 ┆ M      ┆ null       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ null    │
│ 2024-01    ┆ 2024-01-10 ┆ D      ┆ null       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ 10JAN2024  ┆ null       ┆ null   ┆ null       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
│ 2024-01-09 ┆ 2024-01-09 ┆ null   ┆ null       ┆ null       ┆ 2024-01-10 ┆ 2024-02-10 ┆ null    │
│ 2024-01-10 ┆ 2024-01-10 ┆ null   ┆ 2024-01-12 ┆ 2024-01-12 ┆ 2024-01-10 ┆ 2024-02-10 ┆ Y       │
└────────────┴────────────┴────────┴────────────┴────────────┴────────────┴────────────┴─────────┘
```

Only `10JAN2024` stays Y: it has no readable date, `.date()` names it in its warning, and the
admiral rule for a missing ASTDT applies.


### DATE-F02. High. `date`: `impute_time=` with a column name that starts with T gives a null date-time

**The issue.**

1. The programmer derives ASTDTM and wants the missing time from a column of the frame. The
   error message of `date()` says "impute_time= can name a column".
2. The column is named `TIME` (or `TM`, `TRTSTM`, any name that starts with the letter T).
3. Fleet gives a null ASTDTM for each value that has no hour. ASTDTF and ASTTMF are null too.
   There is no warning and no error.
4. With the same values in a column named `XTIME`, Fleet gives 2024-03-15 08:15:00 and TMF `H`.
   So the result depends on the first letter of the column name.
5. The cause: `_whole_time` (`utils.py:719-724`) asks `_resolve_time` for a `Thh:mm:ss` literal.
   For a column, `_resolve_time` returns the column name. `_whole_time` then tests
   `suffix.startswith("T")`, so `TIME` is read as the literal clock text `IME`.
6. The rule: ADaMIG 1.3 section 3.3.3 (ASTDTM with ASTTMF) and ADR-0045 ("No hour: the whole time
   from *time_imputation* (... a column or a literal)").
7. Downstream: each AE with a date and no time loses ASTDTM. A time-to-onset in hours is null
   for these records. PROC COMPARE against the QC data set shows a missing value on each.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌───────────────┬──────────┬──────────┐
│ AESTDTC       ┆ TIME     ┆ XTIME    │
│ ---           ┆ ---      ┆ ---      │
│ str           ┆ time     ┆ time     │
╞═══════════════╪══════════╪══════════╡
│ 2024-03-15    ┆ 08:15:00 ┆ 08:15:00 │
│ 2024-03-15T10 ┆ 09:00:00 ┆ 09:00:00 │
└───────────────┴──────────┴──────────┘
""")

bad = ae.adam.occds("ADAE").date("ASTDTM", source="AESTDTC", impute_time="TIME").to_frame()
print(bad)

good = ae.adam.occds("ADAE").date("ASTDTM", source="AESTDTC", impute_time="XTIME").to_frame()
print(good)
```

```text
shape: (2, 6)
┌───────────────┬──────────┬──────────┬─────────────────────┬────────┬────────┐
│ AESTDTC       ┆ TIME     ┆ XTIME    ┆ ASTDTM              ┆ ASTDTF ┆ ASTTMF │
│ ---           ┆ ---      ┆ ---      ┆ ---                 ┆ ---    ┆ ---    │
│ str           ┆ time     ┆ time     ┆ datetime[μs]        ┆ str    ┆ str    │
╞═══════════════╪══════════╪══════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15    ┆ 08:15:00 ┆ 08:15:00 ┆ null                ┆ null   ┆ null   │
│ 2024-03-15T10 ┆ 09:00:00 ┆ 09:00:00 ┆ 2024-03-15 10:00:00 ┆ null   ┆ M      │
└───────────────┴──────────┴──────────┴─────────────────────┴────────┴────────┘
shape: (2, 6)
┌───────────────┬──────────┬──────────┬─────────────────────┬────────┬────────┐
│ AESTDTC       ┆ TIME     ┆ XTIME    ┆ ASTDTM              ┆ ASTDTF ┆ ASTTMF │
│ ---           ┆ ---      ┆ ---      ┆ ---                 ┆ ---    ┆ ---    │
│ str           ┆ time     ┆ time     ┆ datetime[μs]        ┆ str    ┆ str    │
╞═══════════════╪══════════╪══════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15    ┆ 08:15:00 ┆ 08:15:00 ┆ 2024-03-15 08:15:00 ┆ null   ┆ H      │
│ 2024-03-15T10 ┆ 09:00:00 ┆ 09:00:00 ┆ 2024-03-15 10:00:00 ┆ null   ┆ M      │
└───────────────┴──────────┴──────────┴─────────────────────┴────────┴────────┘
```

**Proposed solution.** Where: `src/fleet/adam/utils.py:719-724` (`_whole_time`).

Change: decide "strategy, literal or column" from the argument, not from the first letter of the
value that `_resolve_time` returns. Accept an `hh:mm:ss` literal too, as admiral
`time_imputation` does (today `impute_time="12:34:56"` raises "column '12:34:56' not found").

```python
# before
suffix = _resolve_time(strategy)
if isinstance(suffix, str) and suffix.startswith("T"):
    return pl.lit(suffix[1:])
return pl.col(strategy).cast(pl.Time).dt.to_string("%H:%M:%S")

# after
if strategy in ("first", "mid", "last") or _is_datetime_literal(strategy):
    return pl.lit(_resolve_time(strategy)[1:])
if re.fullmatch(r"\d{2}:\d{2}:\d{2}", strategy):
    return pl.lit(strategy)
return pl.col(strategy).cast(pl.Time).dt.to_string("%H:%M:%S")
```

Weakness: a column named `first`, `mid` or `last` cannot be the time source. A text time column
still stops in the cast to `pl.Time`; that is an error, not a silent null.

**Result once corrected.** The same call with `impute_time="TIME"` (expected, not run). It is the result that Fleet gives
today for `XTIME`:

```text
┌───────────────┬──────────┬──────────┬─────────────────────┬────────┬────────┐
│ AESTDTC       ┆ TIME     ┆ XTIME    ┆ ASTDTM              ┆ ASTDTF ┆ ASTTMF │
│ ---           ┆ ---      ┆ ---      ┆ ---                 ┆ ---    ┆ ---    │
│ str           ┆ time     ┆ time     ┆ datetime[μs]        ┆ str    ┆ str    │
╞═══════════════╪══════════╪══════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15    ┆ 08:15:00 ┆ 08:15:00 ┆ 2024-03-15 08:15:00 ┆ null   ┆ H      │
│ 2024-03-15T10 ┆ 09:00:00 ┆ 09:00:00 ┆ 2024-03-15 10:00:00 ┆ null   ┆ M      │
└───────────────┴──────────┴──────────┴─────────────────────┴────────┴────────┘
```


### DATE-F03. High. `first_date / last_date`: a `*DTM` target leaves out each dose that has a date and no time

**The issue.**

1. The programmer derives TRTSDT and TRTSDTM from `EXSTDTC`. Some doses have a time
   (`2024-01-10T08:00`). Some have only a date (`2024-01-03`). This is usual in EX.
2. For the `*DTM` target, Fleet keeps only a value with hours and minutes
   (`_mixins.py:1029-1030`, `key = datetime_part(raw)`). A date with no time is "left out".
3. Subject S1 gets TRTSDT 2024-01-03 and TRTSDTM 2024-01-10T08:00. The two variables do not
   agree. Subject S2 gets a null TRTSDTM, although the subject has a dose.
4. Fleet gives a warning, but the text says "Pass impute= to impute partial dates". With
   `impute="first"` on a `*DTM` target the verb raises `DerivationError`. So the advice cannot
   be followed.
5. The rule: admiral derives TRTSDTM with `derive_vars_dtm(dtc = EXSTDTC)` and then
   `derive_vars_merged(mode = "first")` (ADSL template). The default `highest_imputation = "h"`
   imputes the time 00:00:00 and writes TMF `H`. admiral 1.4.1 gives 2024-01-03T00:00:00 for S1
   and 2024-02-01T00:00:00 for S2 on this data. ADaMIG 1.3 section 3.3.3 asks for the time
   imputation flag.
6. Downstream: TRTSDTM is one week after TRTSDT for S1. A record in between is "before treatment"
   by date-time and "on treatment" by date. Each time-based baseline or on-treatment flag that
   uses TRTSDTM is wrong for these subjects, and S2 has no TRTSDTM at all.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ex = pl.from_repr("""\
┌─────────┬──────────────────┐
│ USUBJID ┆ EXSTDTC          │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ S1      ┆ 2024-01-10T08:00 │
│ S1      ┆ 2024-01-03       │
│ S2      ┆ 2024-02-01       │
└─────────┴──────────────────┘
""")

dm = pl.from_repr("""\
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S2      │
└─────────┘
""")

adsl = (
    dm.adam.adsl
    .first_date("TRTSDT", from_dataset=ex, date_col="EXSTDTC")
    .first_date("TRTSDTM", from_dataset=ex, date_col="EXSTDTC")
    .to_frame()
)
print(adsl)

# The warning says "Pass impute=". This is the result:
dm.adam.adsl.first_date("TRTSDTM", from_dataset=ex, date_col="EXSTDTC", impute="first")
```

```text
UserWarning: first_date('TRTSDTM'): EXSTDTC has 2 partial or unreadable value(s), left out of the
    first_date. Pass impute= to impute partial dates. Values: ['2024-01-03', '2024-02-01']
shape: (2, 3)
┌─────────┬────────────┬─────────────────────┐
│ USUBJID ┆ TRTSDT     ┆ TRTSDTM             │
│ ---     ┆ ---        ┆ ---                 │
│ str     ┆ date       ┆ datetime[μs]        │
╞═════════╪════════════╪═════════════════════╡
│ S1      ┆ 2024-01-03 ┆ 2024-01-10 08:00:00 │
│ S2      ┆ 2024-02-01 ┆ null                │
└─────────┴────────────┴─────────────────────┘
DerivationError: first_date('TRTSDTM', impute=): imputation writes a *DT target and its *DTF flag.
    Impute the source with .adam.date() first for other targets.
```

**Proposed solution.** Where: `src/fleet/adam/_mixins.py:1029-1030` (the key of a `*DTM` target) and `1046-1049` (the
flag of the winning record).

Change: for a `*DTM` target, read the text with the one date-time engine
(`impute_dtc_to_datetime`, ADR-0045) with `highest="h"`: a date with no time takes 00:00:00 for
`first_date` and 23:59:59 for `last_date`, and the `*TMF` flag of the winning record is
written. A value with no complete date is still left out with the warning.

```python
# before
elif output == "dtm":
    key = datetime_part(raw)

# after
elif output == "dtm":
    key, _, tmf = impute_dtc_to_datetime(
        date_col,
        "__key__",
        time_imputation="first" if agg_fn == "min" else "last",
        highest="h",
    )
    flag, flag_expr = f"{_extract_prefix(target)}TMF", tmf.alias("__flag__")
# ... and at line 1048: rows.with_columns(flag_expr), not always dtf_expr(...)
```

Weakness: a new column (TRTSTMF) comes with a `*DTM` target, so a program that has this column
already stops on the "both sides" check. Tests that expect the date-only value to be left out
change. ADR-0011 ("First and last dates compare dates") needs a line for the `*DTM` target.

**Result once corrected.** The same call (expected, not run). admiral `derive_vars_dtm` + `derive_vars_merged` gives these
values:

```text
┌─────────┬────────────┬─────────────────────┬─────────┐
│ USUBJID ┆ TRTSDT     ┆ TRTSDTM             ┆ TRTSTMF │
│ ---     ┆ ---        ┆ ---                 ┆ ---     │
│ str     ┆ date       ┆ datetime[μs]        ┆ str     │
╞═════════╪════════════╪═════════════════════╪═════════╡
│ S1      ┆ 2024-01-03 ┆ 2024-01-03 00:00:00 ┆ H       │
│ S2      ┆ 2024-02-01 ┆ 2024-02-01 00:00:00 ┆ H       │
└─────────┴────────────┴─────────────────────┴─────────┘
```


### DATE-F04. Medium. `occds.treatment_emergent`: the time of date-time inputs is dropped

**The issue.**

1. The programmer gives date-time columns (`ASTDTM`, `TRTSDTM`) because the SAP defines
   treatment emergence by date and time.
2. Fleet casts each input to a date (`to_day`, `occds_namespace.py:125-126`) and compares days.
3. An AE that starts at 07:00 on the first dose day, with the dose at 08:00, gets TRTEMFL = Y.
4. The docstring says the verb works "as admiral `derive_var_trtemfl`". admiral 1.4.1 compares
   the date-times and gives NA for this record. The docstring states the date-portion rule for
   `--DTC` text only. ADR-0022 keeps the time for `on_treatment` when both inputs are date-times;
   it says nothing for this verb.
5. Downstream: a pre-dose event on day 1 is counted as treatment-emergent. The admiral QC
   program gives a blank flag, so PROC COMPARE differs on each such record.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌──────────┬─────────────────────┬─────────────────────┐
│ AETERM   ┆ ASTDTM              ┆ TRTSDTM             │
│ ---      ┆ ---                 ┆ ---                 │
│ str      ┆ datetime[μs]        ┆ datetime[μs]        │
╞══════════╪═════════════════════╪═════════════════════╡
│ NAUSEA   ┆ 2024-01-10 07:00:00 ┆ 2024-01-10 08:00:00 │
│ HEADACHE ┆ 2024-01-10 09:00:00 ┆ 2024-01-10 08:00:00 │
└──────────┴─────────────────────┴─────────────────────┘
""")

adae = (
    ae.adam.occds("ADAE")
    .treatment_emergent("TRTEMFL", start_date="ASTDTM", end_date=None, trtsdt="TRTSDTM")
    .to_frame()
)
print(adae)
```

```text
shape: (2, 4)
┌──────────┬─────────────────────┬─────────────────────┬─────────┐
│ AETERM   ┆ ASTDTM              ┆ TRTSDTM             ┆ TRTEMFL │
│ ---      ┆ ---                 ┆ ---                 ┆ ---     │
│ str      ┆ datetime[μs]        ┆ datetime[μs]        ┆ str     │
╞══════════╪═════════════════════╪═════════════════════╪═════════╡
│ NAUSEA   ┆ 2024-01-10 07:00:00 ┆ 2024-01-10 08:00:00 ┆ Y       │
│ HEADACHE ┆ 2024-01-10 09:00:00 ┆ 2024-01-10 08:00:00 ┆ Y       │
└──────────┴─────────────────────┴─────────────────────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/adam/occds_namespace.py:123-134`.

Change: keep the date-time in the start comparison when `start_date` and `trtsdt` are both
`pl.Datetime` (the rule of `on_treatment`, ADR-0022). The end-date and window comparisons stay
at date level.

```python
# before
start, trt_start = day(start_date), day(trtsdt)
ref = trt_start + pl.duration(days=offset_days) if offset_days else trt_start
in_window = start >= ref

# after
start, trt_start = day(start_date), day(trtsdt)
timed = all(isinstance(schema.get(c), pl.Datetime) for c in (start_date, trtsdt))
start_cmp, trt_cmp = (pl.col(start_date), pl.col(trtsdt)) if timed else (start, trt_start)
ref = trt_cmp + pl.duration(days=offset_days) if offset_days else trt_cmp
in_window = start_cmp >= ref
```

Weakness: an existing program that gives two date-times gets a blank flag for a same-day,
pre-dose AE where it got Y. ADR-0022 needs one line for `treatment_emergent`.

**Result once corrected.** The same call (expected, not run). admiral `derive_var_trtemfl` gives NA and Y:

```text
┌──────────┬─────────────────────┬─────────────────────┬─────────┐
│ AETERM   ┆ ASTDTM              ┆ TRTSDTM             ┆ TRTEMFL │
│ ---      ┆ ---                 ┆ ---                 ┆ ---     │
│ str      ┆ datetime[μs]        ┆ datetime[μs]        ┆ str     │
╞══════════╪═════════════════════╪═════════════════════╪═════════╡
│ NAUSEA   ┆ 2024-01-10 07:00:00 ┆ 2024-01-10 08:00:00 ┆ null    │
│ HEADACHE ┆ 2024-01-10 09:00:00 ┆ 2024-01-10 08:00:00 ┆ Y       │
└──────────┴─────────────────────┴─────────────────────┴─────────┘
```


### DATE-F05. Medium. `date`: `impute="mid"` gives 15 June for a missing month; admiral gives 30 June

**The issue.**

1. The SAP says "impute a missing day to the middle of the month and a missing month to the
   middle of the year". The programmer writes `impute="mid"`.
2. For a value with the year only (`2024`), Fleet gives 2024-06-15 (`utils.py:355-381`: month
   `06`, day `15`).
3. admiral 1.4.1 `derive_vars_dt(date_imputation = "mid", highest_imputation = "M")` gives
   2024-06-30 for the same value. The admiral rule is: day 15 when only the day is missing,
   30 June when the month is missing. The same difference occurs on a `*DTM` target and in
   `first_date` / `last_date` with `impute="mid"`.
4. ADR-0021 and ADR-0045 say that `.date()` follows admiral. ADR-0045 lists this difference as
   an open defect ("impute="mid" on a missing month gives June 15, and admiral gives June 30").
   The `date()` docstring does not tell the programmer.
5. Downstream: ASTDT is 15 days early against the QC data set. Study day, duration and each
   window that uses the date move by 15 days.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌────────────┐
│ AESTDTC    │
│ ---        │
│ str        │
╞════════════╡
│ 2024       │
│ 2024---15  │
│ 2024-03    │
│ 2024-03-20 │
└────────────┘
""")

adae = ae.adam.occds("ADAE").date("ASTDT", source="AESTDTC", impute="mid").to_frame()
print(adae)
```

```text
shape: (4, 3)
┌────────────┬────────────┬────────┐
│ AESTDTC    ┆ ASTDT      ┆ ASTDTF │
│ ---        ┆ ---        ┆ ---    │
│ str        ┆ date       ┆ str    │
╞════════════╪════════════╪════════╡
│ 2024       ┆ 2024-06-15 ┆ M      │
│ 2024---15  ┆ 2024-06-15 ┆ M      │
│ 2024-03    ┆ 2024-03-15 ┆ D      │
│ 2024-03-20 ┆ 2024-03-20 ┆ null   │
└────────────┴────────────┴────────┘
```

**Proposed solution.** Where: `src/fleet/adam/utils.py:566-570` (`impute_dtc_to_date`, the branch for a missing month).

Change: when the month is missing and the strategy is `"mid"`, use 30 June.

```python
# before
with_day = build(month)
if month_imputation == "none":
    with_month_day = pl.lit(None, dtype=pl.Date)
else:
    with_month_day = build(_resolve_month(month_imputation))

# after
with_day = build(month)
if month_imputation == "none":
    with_month_day = pl.lit(None, dtype=pl.Date)
elif month_imputation == "mid" and day_imputation == "mid":
    mid_year = pl.concat_str(year, pl.lit("06-30"), separator="-")
    with_month_day = mid_year.str.to_date("%Y-%m-%d", strict=False)
else:
    with_month_day = build(_resolve_month(month_imputation))
```

Weakness: each test and each study output that holds 15 June for a year-only date changes. The
"Consequences" line of ADR-0045 about this defect must be removed.

**Result once corrected.** The same call (expected, not run). admiral `derive_vars_dt` gives these values:

```text
┌────────────┬────────────┬────────┐
│ AESTDTC    ┆ ASTDT      ┆ ASTDTF │
│ ---        ┆ ---        ┆ ---    │
│ str        ┆ date       ┆ str    │
╞════════════╪════════════╪════════╡
│ 2024       ┆ 2024-06-30 ┆ M      │
│ 2024---15  ┆ 2024-06-30 ┆ M      │
│ 2024-03    ┆ 2024-03-15 ┆ D      │
│ 2024-03-20 ┆ 2024-03-20 ┆ null   │
└────────────┴────────────┴────────┘
```


### DATE-F06. Medium. `occds.onset_recovery`: a blank end date counts as recovered

**The issue.**

1. The programmer flags the events that started on or after TRTSDT and have an end date.
2. The verb tests the end date with `is_not_null()` (`occds_namespace.py:186`).
3. A blank text (`""`, or spaces) is not null in Polars. So an AE with a blank AEENDTC and the
   outcome NOT RECOVERED/NOT RESOLVED gets the flag Y.
4. In SAS a blank character value is missing. A SAS programmer expects the same here. The Fleet
   SAS loader changes `""` to null (`io/loaders.py:241`), so data from `.xpt` or `.sas7bdat` is
   safe. Data from parquet, from a database or from a frame that the program builds can hold `""`.
5. Downstream: ongoing events are counted as recovered. The count of recovered events in the
   AE outcome table is too high, with no message.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌────────────┬────────────┬────────────────────────────┬────────────┐
│ AESTDTC    ┆ AEENDTC    ┆ AEOUT                      ┆ TRTSDT     │
│ ---        ┆ ---        ┆ ---                        ┆ ---        │
│ str        ┆ str        ┆ str                        ┆ date       │
╞════════════╪════════════╪════════════════════════════╪════════════╡
│ 2024-01-10 ┆            ┆ NOT RECOVERED/NOT RESOLVED ┆ 2024-01-10 │
│ 2024-01-11 ┆ null       ┆ NOT RECOVERED/NOT RESOLVED ┆ 2024-01-10 │
│ 2024-01-12 ┆ 2024-01-20 ┆ RECOVERED/RESOLVED         ┆ 2024-01-10 │
└────────────┴────────────┴────────────────────────────┴────────────┘
""")

adae = (
    ae.adam.occds("ADAE")
    .onset_recovery("RCVRYFL", start_date="AESTDTC", end_date="AEENDTC", ref_date="TRTSDT")
    .to_frame()
)
print(adae)
```

```text
shape: (3, 5)
┌────────────┬────────────┬────────────────────────────┬────────────┬─────────┐
│ AESTDTC    ┆ AEENDTC    ┆ AEOUT                      ┆ TRTSDT     ┆ RCVRYFL │
│ ---        ┆ ---        ┆ ---                        ┆ ---        ┆ ---     │
│ str        ┆ str        ┆ str                        ┆ date       ┆ str     │
╞════════════╪════════════╪════════════════════════════╪════════════╪═════════╡
│ 2024-01-10 ┆            ┆ NOT RECOVERED/NOT RESOLVED ┆ 2024-01-10 ┆ Y       │
│ 2024-01-11 ┆ null       ┆ NOT RECOVERED/NOT RESOLVED ┆ 2024-01-10 ┆ null    │
│ 2024-01-12 ┆ 2024-01-20 ┆ RECOVERED/RESOLVED         ┆ 2024-01-10 ┆ Y       │
└────────────┴────────────┴────────────────────────────┴────────────┴─────────┘
```

**Proposed solution.** Where: `src/fleet/adam/occds_namespace.py:186`.

Change: read a blank text as missing, as the other date verbs do (`_mixins.py:1034`).

```python
# before
cond = (day(start_date) >= day(ref_date)) & pl.col(end_date).is_not_null()

# after
has_end = pl.col(end_date).cast(pl.String).str.strip_chars().fill_null("") != ""
cond = (day(start_date) >= day(ref_date)) & has_end
```

Weakness: a text end date that is not a date (`UNK`) still counts as an end date. No existing
result with a real end date changes.

**Result once corrected.** The same call (expected, not run):

```text
┌────────────┬────────────┬────────────────────────────┬────────────┬─────────┐
│ AESTDTC    ┆ AEENDTC    ┆ AEOUT                      ┆ TRTSDT     ┆ RCVRYFL │
│ ---        ┆ ---        ┆ ---                        ┆ ---        ┆ ---     │
│ str        ┆ str        ┆ str                        ┆ date       ┆ str     │
╞════════════╪════════════╪════════════════════════════╪════════════╪═════════╡
│ 2024-01-10 ┆            ┆ NOT RECOVERED/NOT RESOLVED ┆ 2024-01-10 ┆ null    │
│ 2024-01-11 ┆ null       ┆ NOT RECOVERED/NOT RESOLVED ┆ 2024-01-10 ┆ null    │
│ 2024-01-12 ┆ 2024-01-20 ┆ RECOVERED/RESOLVED         ┆ 2024-01-10 ┆ Y       │
└────────────┴────────────┴────────────────────────────┴────────────┴─────────┘
```


### DATE-F07. Medium. `date`: `time=` with a column is many times slower than the same work in two steps

**The issue.**

1. The programmer builds a date-time from a date column and a time column
   (`date("ADTM", source="EXSTDTC", time="EXSTTM")`). This is the usual call for EX and PC.
2. The values are correct. The time is not: 20,000 records take some seconds, and I measured
   188 seconds for 1,000,000 records. The same result in two steps (join the text, then
   `date()`) took 7 seconds for 1,000,000 records.
3. The cause: `dtm_source_text` (`utils.py:1081`) returns the joined text inside
   `warn_on_collect`, which is a Python `map_batches` step. `impute_dtc_to_datetime` uses that
   expression about 80 times (year, month, day, hour, minute, second, level, flags). Polars
   cannot share a Python step, so it runs each time. With one bad time value and the warning
   filter "always", the same warning comes 81 times.
4. No rule of a standard is broken. This is a performance defect on a core path.
5. Downstream: an ADPC or ADEX program with some million records runs for many minutes on this
   one step. A programmer can think that the session hangs.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

import time

n = 20_000  # from_repr cannot express 20,000 rows
ex = pl.DataFrame({"EXSTDTC": ["2024-03-15"] * n, "EXSTTM": ["08:15"] * n})

start = time.perf_counter()
one_step = ex.adam.date("ASTDTM", source="EXSTDTC", time="EXSTTM").to_frame()
print(f"date(time=column), {n} rows: {time.perf_counter() - start:.1f} s")

start = time.perf_counter()
two_steps = (
    ex.with_columns((pl.col("EXSTDTC") + "T" + pl.col("EXSTTM")).alias("DTC"))
    .adam.date("ASTDTM", source="DTC")
    .to_frame()
)
print(f"join the text, then date(), {n} rows: {time.perf_counter() - start:.1f} s")
print("same ASTDTM:", one_step["ASTDTM"].equals(two_steps["ASTDTM"]))
print(one_step.head(2))
```

```text
date(time=column), 20000 rows: 6.2 s
join the text, then date(), 20000 rows: 0.2 s
same ASTDTM: True
shape: (2, 5)
┌────────────┬────────┬─────────────────────┬────────┬────────┐
│ EXSTDTC    ┆ EXSTTM ┆ ASTDTM              ┆ ASTDTF ┆ ASTTMF │
│ ---        ┆ ---    ┆ ---                 ┆ ---    ┆ ---    │
│ str        ┆ str    ┆ datetime[μs]        ┆ str    ┆ str    │
╞════════════╪════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15 ┆ 08:15  ┆ 2024-03-15 08:15:00 ┆ null   ┆ S      │
│ 2024-03-15 ┆ 08:15  ┆ 2024-03-15 08:15:00 ┆ null   ┆ S      │
└────────────┴────────┴─────────────────────┴────────┴────────┘
```

**Proposed solution.** Where: `src/fleet/adam/_mixins.py:1279-1295` (the `time=` branch of `date()`); the SDTM `date()`
has the same branch.

Change: write the joined text to a temporary column one time, run the engine on that column,
then drop the column. `_flag_relative` in `core/_flag_mixin.py:798-827` uses the same pattern.

```python
# before
if time is not None:
    src = dtm_source_text(schema, source=source, target=target, time=time)
else:
    src = source_text(source, schema.get(source), verb=f"date('{target}')")
exprs = impute_and_flag(src, target, ...)
return self._chain(*exprs, verb="date")

# after
staged = self
if time is not None:
    text = dtm_source_text(schema, source=source, target=target, time=time)
    staged = self._with_lazy(self._lazy.with_columns(text.alias("__dtc__")))
    src = "__dtc__"
else:
    src = source_text(source, schema.get(source), verb=f"date('{target}')")
exprs = impute_and_flag(src, target, ...)
out = staged._chain(*exprs, verb="date")
return out._with_lazy(out._lazy.drop("__dtc__")) if time is not None else out
```

Weakness: the lineage node and the "not ISO 8601" warning would name `__dtc__`; the code must
put the real source name back, as `_flag_relative` does for its temporary column.

**Result once corrected.** The same call (expected, not run). The values do not change. The time becomes the time of the
two-step form above (7.1 s for 1,000,000 rows in my measurement, against 188 s):

```text
┌────────────┬────────┬─────────────────────┬────────┬────────┐
│ EXSTDTC    ┆ EXSTTM ┆ ASTDTM              ┆ ASTDTF ┆ ASTTMF │
│ ---        ┆ ---    ┆ ---                 ┆ ---    ┆ ---    │
│ str        ┆ str    ┆ datetime[μs]        ┆ str    ┆ str    │
╞════════════╪════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15 ┆ 08:15  ┆ 2024-03-15 08:15:00 ┆ null   ┆ S      │
│ 2024-03-15 ┆ 08:15  ┆ 2024-03-15 08:15:00 ┆ null   ┆ S      │
└────────────┴────────┴─────────────────────┴────────┴────────┘
```


### DATE-F08. Medium. `first_date / last_date`: a `*DTC` target takes the text of an arbitrary record of the first day

**The issue.**

1. The programmer derives the text of the first exposure (a `*DTC` target such as RFXSTDTC)
   with `first_date`. The docstring says: "`*DTC` the text of the earliest record".
2. The subject has three records on the first day: `2024-01-03T10:00`, `2024-01-03` and
   `2024-01-03T08:00`.
3. Fleet sorts on the date only (`_mixins.py:1050-1058`). The three records tie. The text of
   one of them is taken, and which one depends on the row order of the input.
4. So the same data in another sort order gives another RFXSTDTC. The value can be 10:00 when a
   dose at 08:00 exists.
5. The rule: SDTMIG 3.4 defines RFXSTDTC as the first date/time of exposure. A derivation must
   not depend on the record order (admiral `derive_vars_merged` stops on a tie unless the order
   is unique, `check_type`). ADR-0024 states the same idea for `pick`.
6. Downstream: two runs on the same data (for example after a new sort of EX) give two values.
   A QC program that takes the earliest date-time gets `2024-01-03T08:00` and PROC COMPARE
   differs.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ex = pl.from_repr("""\
┌─────────┬───────┬──────────────────┐
│ USUBJID ┆ EXSEQ ┆ EXSTDTC          │
│ ---     ┆ ---   ┆ ---              │
│ str     ┆ i64   ┆ str              │
╞═════════╪═══════╪══════════════════╡
│ S1      ┆ 1     ┆ 2024-01-03T10:00 │
│ S1      ┆ 2     ┆ 2024-01-03       │
│ S1      ┆ 3     ┆ 2024-01-03T08:00 │
│ S1      ┆ 4     ┆ 2024-01-05       │
└─────────┴───────┴──────────────────┘
""")

dm = pl.from_repr("""\
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
└─────────┘
""")

run_1 = dm.adam.adsl.first_date("RFXSTDTC", from_dataset=ex, date_col="EXSTDTC").to_frame()
print(run_1)

# The same records, sorted in another order.
ex_sorted = ex.sort("EXSEQ", descending=True)
run_2 = dm.adam.adsl.first_date("RFXSTDTC", from_dataset=ex_sorted, date_col="EXSTDTC").to_frame()
print(run_2)
```

```text
shape: (1, 2)
┌─────────┬──────────────────┐
│ USUBJID ┆ RFXSTDTC         │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ S1      ┆ 2024-01-03T10:00 │
└─────────┴──────────────────┘
shape: (1, 2)
┌─────────┬──────────────────┐
│ USUBJID ┆ RFXSTDTC         │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ S1      ┆ 2024-01-03T08:00 │
└─────────┴──────────────────┘
```

**Proposed solution.** Where: `src/fleet/adam/_mixins.py:1050-1058` (the sort that selects the winning record).

Change: for a `*DTC` target, add the date-time and then the text to the sort key. On the first
day, the earliest collected time wins; a record with no time comes after the timed records.
For `last_date` the latest time wins.

```python
# before
.sort(
    [*grps, "__key__", *(["__flag__"] if flag else [])],
    descending=[False] * len(grps) + [agg_fn == "max"] + ([False] if flag else []),
    nulls_last=False,
)

# after (output == "dtc"; __time__ is datetime_part(raw))
.sort(
    [*grps, "__key__", pl.col("__time__").is_null(), "__time__", date_col],
    descending=[False] * len(grps) + [agg_fn == "max", False, agg_fn == "max", False],
)
```

Weakness: the rule "a timed record wins over a date-only record of the same day" is a choice.
It needs one line in ADR-0011. A study that had the date-only text by chance gets the timed
text.

**Result once corrected.** The same two calls give one value (expected, not run):

```text
┌─────────┬──────────────────┐
│ USUBJID ┆ RFXSTDTC         │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ S1      ┆ 2024-01-03T08:00 │
└─────────┴──────────────────┘
```


### DATE-F09. Low (ADR question). `date`: a literal `time=` gives an imputed time with no time imputation flag

**The issue.**

1. The programmer derives AENDTM and gives one clock time for all records:
   `time="23:59:59"`.
2. Fleet joins the literal to each date that has no time. The record `2024-03-15` becomes
   2024-03-15T23:59:59.
3. AENTMF is null for this record. So the data set says that the time was collected.
4. The rule: ADaMIG 1.3 section 3.3.3: the time imputation flag gives the level of imputation of
   the time. A constant that the program adds is an imputation of hours, minutes and seconds
   (`H`). ADR-0045 says "TMF follows the imputed parts, also with time=", and gives the examples
   of a time column. It does not state the case of a literal. This is why the finding is an ADR
   question.
5. Downstream: a reviewer who filters on AENTMF to find imputed times does not find these
   records. The define says "imputed" for a value with no flag.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌──────────────────┐
│ AEENDTC          │
│ ---              │
│ str              │
╞══════════════════╡
│ 2024-03-15       │
│ 2024-03-16T10:30 │
└──────────────────┘
""")

adae = ae.adam.occds("ADAE").date("AENDTM", source="AEENDTC", time="23:59:59").to_frame()
print(adae)
```

```text
shape: (2, 4)
┌──────────────────┬─────────────────────┬────────┬────────┐
│ AEENDTC          ┆ AENDTM              ┆ AENDTF ┆ AENTMF │
│ ---              ┆ ---                 ┆ ---    ┆ ---    │
│ str              ┆ datetime[μs]        ┆ str    ┆ str    │
╞══════════════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15       ┆ 2024-03-15 23:59:59 ┆ null   ┆ null   │
│ 2024-03-16T10:30 ┆ 2024-03-16 10:30:00 ┆ null   ┆ S      │
└──────────────────┴─────────────────────┴────────┴────────┘
```

**Proposed solution.** Where: `src/fleet/adam/_mixins.py:1280-1295` (the `time=` branch of `date()`).

Change: when `time=` is a literal, a record that had no collected time gets TMF `H`.

```python
# before
exprs = impute_and_flag(src, target, output_type=output_type, ..., flag=flag)
return self._chain(*exprs, verb="date")

# after
exprs = impute_and_flag(src, target, output_type=output_type, ..., flag=flag)
if time is not None and TIME_LITERAL.match(time) and tmf_name is not None:
    had_time = has_time(source_text(source, schema.get(source), verb=call)).fill_null(False)
    exprs[-1] = (
        pl.when(pl.col(target).is_not_null() & ~had_time)
        .then(pl.lit("H"))
        .otherwise(exprs[-1])
        .alias(tmf_name)
    )
```

Weakness: a program that uses the literal for a protocol-fixed time (for example a dose that
is always at 08:00) gets a flag `H` that it did not have. ADR-0045 needs one line that states
the rule for a literal.

**Result once corrected.** The same call (expected, not run):

```text
┌──────────────────┬─────────────────────┬────────┬────────┐
│ AEENDTC          ┆ AENDTM              ┆ AENDTF ┆ AENTMF │
│ ---              ┆ ---                 ┆ ---    ┆ ---    │
│ str              ┆ datetime[μs]        ┆ str    ┆ str    │
╞══════════════════╪═════════════════════╪════════╪════════╡
│ 2024-03-15       ┆ 2024-03-15 23:59:59 ┆ null   ┆ H      │
│ 2024-03-16T10:30 ┆ 2024-03-16 10:30:00 ┆ null   ┆ S      │
└──────────────────┴─────────────────────┴────────┴────────┘
```


### DATE-F10. Low. `merge`: `how=` is not checked, and a whole-number key against a decimal key stops late

**The issue.**

Sub-case 1, `how="outer"`:

1. A programmer who knows SQL or pandas writes `how="outer"` for a full join.
2. Fleet sends the value to Polars with no check (`_verb_mixin.py:1493`). The key is merged
   into one column only when `how == "full"` (line 1495).
3. The result has a second key column `USUBJID_right`, and the record that is only on the right
   has a null USUBJID. Only a Polars deprecation warning comes.
4. The rule: ADR-0032: "`how="full"` gives one key column, as SAS MERGE", and "a non-key column
   on both sides raises" so that no `X_right` column appears.
5. Downstream: a subject with a null USUBJID in the output, and a column that is not in the
   specification.

Sub-case 2, a numeric key with two types:

1. VISITNUM is a whole number (Int64) in one frame and a decimal number (Float64) in the other.
   This occurs when one frame comes from a SAS file (all numbers are Float64) and the other is
   built in Python.
2. The key check of `merge` lets two numeric types pass (`_verb_mixin.py:1463`). Polars then
   stops at `to_frame()` with its own message, far from the `merge` line.
3. The rule: SAS has one numeric type, so SAS MERGE matches 1 and 1.0. ADR-0032 says merge reads
   as SAS MERGE. The error message of the text-against-number case names SAS; this case does
   not get that message.
4. Downstream: no wrong value. The programmer loses time, because the message does not name the
   verb or the fix.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ AETERM │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S1      ┆ NAUSEA │
│ S9      ┆ RASH   │
└─────────┴────────┘
""")

dm = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 30  │
│ S2      ┆ 40  │
└─────────┴─────┘
""")

lb = pl.from_repr("""\
┌──────────┬──────┐
│ VISITNUM ┆ AVAL │
│ ---      ┆ ---  │
│ i64      ┆ f64  │
╞══════════╪══════╡
│ 1        ┆ 5.1  │
│ 2        ┆ 5.4  │
└──────────┴──────┘
""")

tv = pl.from_repr("""\
┌──────────┬────────┐
│ VISITNUM ┆ AVISIT │
│ ---      ┆ ---    │
│ f64      ┆ str    │
╞══════════╪════════╡
│ 1.0      ┆ WEEK 1 │
│ 2.0      ┆ WEEK 2 │
└──────────┴────────┘
""")

cases = {
    'how="outer"': lambda: ae.adam.merge(dm, on="USUBJID", how="outer").to_frame(),
    'how="full"': lambda: ae.adam.merge(dm, on="USUBJID", how="full").to_frame(),
    "Int64 key against Float64 key": lambda: lb.adam.merge(tv, on="VISITNUM").to_frame(),
}

# Run each case. Print the frame, or the error that stops the call.
for label, call in cases.items():
    try:
        print(f"[{label}]")
        print(call())
    except Exception as err:
        print(f"{type(err).__name__}: {err}")
```

```text
[how="outer"]
DeprecationWarning: use of `how='outer'` should be replaced with `how='full'`.
(Deprecated in version 0.20.29)
shape: (3, 4)
┌─────────┬────────┬───────────────┬──────┐
│ USUBJID ┆ AETERM ┆ USUBJID_right ┆ AGE  │
│ ---     ┆ ---    ┆ ---           ┆ ---  │
│ str     ┆ str    ┆ str           ┆ i64  │
╞═════════╪════════╪═══════════════╪══════╡
│ S1      ┆ NAUSEA ┆ S1            ┆ 30   │
│ null    ┆ null   ┆ S2            ┆ 40   │
│ S9      ┆ RASH   ┆ null          ┆ null │
└─────────┴────────┴───────────────┴──────┘
[how="full"]
shape: (3, 3)
┌─────────┬────────┬──────┐
│ USUBJID ┆ AETERM ┆ AGE  │
│ ---     ┆ ---    ┆ ---  │
│ str     ┆ str    ┆ i64  │
╞═════════╪════════╪══════╡
│ S1      ┆ NAUSEA ┆ 30   │
│ S9      ┆ RASH   ┆ null │
│ S2      ┆ null   ┆ 40   │
└─────────┴────────┴──────┘
[Int64 key against Float64 key]
DerivationError: Pipeline collection failed (SchemaError): datatypes of join keys don't match -
    `VISITNUM`: i64 on left does not match `VISITNUM`: f64 on right (and no other type was available
    to cast to).
```

**Proposed solution.** Where: `src/fleet/core/_verb_mixin.py:1454-1468` (the argument checks of `_merge_impl`).

Change: check `how` against the list of supported values and name `full` for `outer`. For two
numeric key types, cast the two sides to one common type (Float64), as SAS does.

```python
# before
if on is None:
    raise VerbUsageError(f"{verb}() requires on= (join key column(s)).")
...
if not (ltype.is_numeric() and rtype.is_numeric()):
    raise DerivationError(...)

# after
if how not in ("left", "inner", "full", "right", "semi", "anti"):
    hint = " Use how='full'." if how == "outer" else ""
    raise VerbUsageError(f"{verb}(how={how!r}) is not supported.{hint}")
if on is None:
    raise VerbUsageError(f"{verb}() requires on= (join key column(s)).")
...
if not (ltype.is_numeric() and rtype.is_numeric()):
    raise DerivationError(...)
numeric_casts.append(key)  # then cast this key to pl.Float64 on the two sides before the join
```

Weakness: a program with `how="outer"` or `how="cross"` now stops. After the cast, the key
column of the result is Float64 where it was Int64.

**Result once corrected.** `how="outer"` stops with a clear message, and the programmer writes `how="full"` (its output is
in the block above). The numeric key matches. Expected, not run:

```text
[how="outer"]
VerbUsageError: merge(how='outer') is not supported. Use how='full'.
[Int64 key against Float64 key]
┌──────────┬──────┬────────┐
│ VISITNUM ┆ AVAL ┆ AVISIT │
│ ---      ┆ ---  ┆ ---    │
│ f64      ┆ f64  ┆ str    │
╞══════════╪══════╪════════╡
│ 1.0      ┆ 5.1  ┆ WEEK 1 │
│ 2.0      ┆ 5.4  ┆ WEEK 2 │
└──────────┴──────┴────────┘
```


### DATE-F11. Low. `first_date / last_date`: a numeric date column gives a number, and a date column gives a date named `*DTM`

**The issue.**

Sub-case 1, a number:

1. EX comes from a SAS data set. EXSTDT is a SAS date, so it is a number (23385 is 2024-01-10
   in SAS, counted from 1960).
2. The programmer writes `first_date("TRTSDT", date_col="EXSTDT")`.
3. Fleet takes the minimum of the numbers and writes TRTSDT = 23385 as Int64
   (`_mixins.py:1003-1015`). No error.
4. The rule: ADR-0022: "A number raises. Every verb that reads a date ... checks the dtype",
   because Polars counts from 1970 and SAS from 1960. `date`, `duration`, `study_day` and
   `treatment_emergent` raise. `first_date` and `last_date` do not.
5. Downstream: the next date verb stops (good), but a program that only writes the data set
   gives a numeric TRTSDT with no format, or a later cast to a date gives a date in 2034.

Sub-case 2, a date for a `*DTM` target:

1. EXSTDT is a `pl.Date`. The target is TRTSDTM.
2. Fleet writes a `pl.Date` column with the name TRTSDTM. The name says date-time; the type is
   a date. ADaMIG 1.3: a `*DTM` variable is a date-time.
3. Downstream: the define and the data set do not agree on the type, and a later comparison
   with a date-time reads the date as midnight with no flag.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ex_num = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ EXSTDT │
│ ---     ┆ ---    │
│ str     ┆ i64    │
╞═════════╪════════╡
│ S1      ┆ 23385  │
│ S1      ┆ 23392  │
└─────────┴────────┘
""")

ex_date = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ EXSTDT     │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-03 │
│ S1      ┆ 2024-01-10 │
└─────────┴────────────┘
""")

dm = pl.from_repr("""\
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S2      │
└─────────┘
""")

cases = {
    "numeric EXSTDT": lambda: (
        dm.adam.adsl.first_date("TRTSDT", from_dataset=ex_num, date_col="EXSTDT").to_frame()
    ),
    "date EXSTDT, target TRTSDTM": lambda: (
        dm.adam.adsl.first_date("TRTSDTM", from_dataset=ex_date, date_col="EXSTDT").to_frame()
    ),
}

# Run each case. Print the frame, or the error that stops the call.
for label, call in cases.items():
    try:
        print(f"[{label}]")
        print(call())
    except Exception as err:
        print(f"{type(err).__name__}: {err}")
```

```text
[numeric EXSTDT]
shape: (2, 2)
┌─────────┬────────┐
│ USUBJID ┆ TRTSDT │
│ ---     ┆ ---    │
│ str     ┆ i64    │
╞═════════╪════════╡
│ S1      ┆ 23385  │
│ S2      ┆ null   │
└─────────┴────────┘
[date EXSTDT, target TRTSDTM]
shape: (2, 2)
┌─────────┬────────────┐
│ USUBJID ┆ TRTSDTM    │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-03 │
│ S2      ┆ null       │
└─────────┴────────────┘
```

**Proposed solution.** Where: `src/fleet/adam/_mixins.py:1003-1011` (the branch for a column that is not text).

Change: call `refuse_number` first, and cast a date to a date-time for a `*DTM` target.

```python
# before
if src.schema[date_col] != pl.String:
    if impute is not None:
        raise DerivationError(f"{verb}('{target}'): impute= reads --DTC text only.")
    col = pl.col(date_col)
    if output == "dt" and isinstance(src.schema[date_col], pl.Datetime):
        col = col.cast(pl.Date)

# after
if src.schema[date_col] != pl.String:
    refuse_number(date_col, src.schema[date_col], verb=f"{verb}('{target}')")
    if impute is not None:
        raise DerivationError(f"{verb}('{target}'): impute= reads --DTC text only.")
    col = pl.col(date_col)
    if output == "dt" and isinstance(src.schema[date_col], pl.Datetime):
        col = col.cast(pl.Date)
    elif output == "dtm" and src.schema[date_col] == pl.Date:
        col = col.cast(pl.Datetime("us"))
```

Weakness: a program that used `first_date` as a general "minimum per subject" on a numeric
column (a dose, a visit number) stops. It must use another verb. The midnight time of the cast
has no TMF flag; DATE-F03 gives the flag for text input.

**Result once corrected.** The same calls (expected, not run):

```text
[numeric EXSTDT]
DerivationError: first_date('TRTSDT'): EXSTDT is a number (Int64), not a date, and Fleet does not
    guess its origin. A SAS date counts days from 1960-01-01: convert it with
    pl.date(1960, 1, 1) + pl.duration(days=pl.col('EXSTDT')). ...
[date EXSTDT, target TRTSDTM]
┌─────────┬─────────────────────┐
│ USUBJID ┆ TRTSDTM             │
│ ---     ┆ ---                 │
│ str     ┆ datetime[μs]        │
╞═════════╪═════════════════════╡
│ S1      ┆ 2024-01-03 00:00:00 │
│ S2      ┆ null                │
└─────────┴─────────────────────┘
```


### DATE-F12. Low. `adsl.age_from_dates`: a reference date before the birth date gives -2; admiral gives -1

**The issue.**

1. A data error puts the reference date before the birth date (BRTHDT 2001-03-01,
   TRTSDT 2000-02-29). The time between the two dates is one year and one day.
2. Fleet gives AAGE = -2. The formula (`utils.py:325-332`) is "year difference, minus 1 when
   the birthday is not yet reached". For a negative span this goes one more year down.
3. admiral 1.4.1 `derive_vars_aage` gives -1 for the same dates: it counts completed years and
   keeps the sign. The docstring of the verb cites admiral `derive_vars_aage` and SAS
   `FLOOR(YRDIF(...))`. SAS FLOOR gives -2. So the two references of the docstring do not agree
   for this case, and the docstring does not say which one Fleet follows.
4. For a correct record (S2) the three methods agree: 64.
5. Downstream: small. The record is a data error. But the QC difference (-2 against -1) costs
   time, and no warning tells the programmer that a negative age exists.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ BRTHDT     ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2001-03-01 ┆ 2000-02-29 │
│ S2      ┆ 1956-06-01 ┆ 2021-05-31 │
└─────────┴────────────┴────────────┘
""")

adsl = dm.adam.adsl.age_from_dates("AAGE", birth_date="BRTHDT", reference_date="TRTSDT").to_frame()
print(adsl)
```

```text
shape: (2, 4)
┌─────────┬────────────┬────────────┬──────┐
│ USUBJID ┆ BRTHDT     ┆ TRTSDT     ┆ AAGE │
│ ---     ┆ ---        ┆ ---        ┆ ---  │
│ str     ┆ date       ┆ date       ┆ i64  │
╞═════════╪════════════╪════════════╪══════╡
│ S1      ┆ 2001-03-01 ┆ 2000-02-29 ┆ -2   │
│ S2      ┆ 1956-06-01 ┆ 2021-05-31 ┆ 64   │
└─────────┴────────────┴────────────┴──────┘
```

**Proposed solution.** Where: `src/fleet/adam/utils.py:319-332` (`age_between`, `unit="years"`) and the docstring of
`adsl.age_from_dates`.

Change: count completed years on the absolute span and keep the sign (the admiral result), and
warn in the verb when an age is negative.

```python
# before
return (
    reference.dt.year().cast(pl.Int64)
    - birth.dt.year().cast(pl.Int64)
    - before_birthday.cast(pl.Int64)
)

# after
def completed(start: pl.Expr, end: pl.Expr) -> pl.Expr:
    not_reached = (end.dt.month() < start.dt.month()) | (
        (end.dt.month() == start.dt.month()) & (end.dt.day() < start.dt.day())
    )
    return end.dt.year().cast(pl.Int64) - start.dt.year().cast(pl.Int64) - not_reached

return (
    pl.when(reference >= birth)
    .then(completed(birth, reference))
    .otherwise(-completed(reference, birth))
)
```

Weakness: the result then differs from SAS `FLOOR(YRDIF(...))` for a negative span, so the
docstring must name admiral as the rule for this case. ADR-0025 needs one line.

**Result once corrected.** The same call (expected, not run). admiral `derive_vars_aage` gives -1:

```text
┌─────────┬────────────┬────────────┬──────┐
│ USUBJID ┆ BRTHDT     ┆ TRTSDT     ┆ AAGE │
│ ---     ┆ ---        ┆ ---        ┆ ---  │
│ str     ┆ date       ┆ date       ┆ i64  │
╞═════════╪════════════╪════════════╪══════╡
│ S1      ┆ 2001-03-01 ┆ 2000-02-29 ┆ -1   │
│ S2      ┆ 1956-06-01 ┆ 2021-05-31 ┆ 64   │
└─────────┴────────────┴────────────┴──────┘
```


### DATE-F13. Low. `adsl.derive_period`: the period entries are not checked

**The issue.**

1. The programmer gives the periods as a list of dictionaries with the keys `number`, `start`,
   `end` and `treatment`.
2. The verb reads the keys with no check (`adsl_namespace.py:243-271`). Three things follow.
3. A key with a typing error (`treatmnt`) is ignored. TRT01P is not made, and no message says
   so. The programmer finds it only when a later step needs TRT01P.
4. A missing key (`end`) gives the Python error `KeyError: 'end'`. The message does not name
   the verb, the period or the fix.
5. `number` is not checked. 100 gives AP100SDT. ADaMIG 1.3 names the variables APxxSDT with xx
   from 01 to 99, and a SAS variable name has at most 8 characters, so the XPT export fails
   later.
6. The other sub-cases are in the table below.
7. Downstream: no wrong value. A missing column or an error that is hard to read. The
   `treatment` typo is the important one, because it is silent.

| Call | Today | Once corrected |
| --- | --- | --- |
| `{"number": "1", ...}` (text) | `ValueError: Unknown format code 'd' for object of type 'str'` | `DerivationError`: number must be a whole number from 1 to 99 |
| `start` names a text column (`"2024-01"`) | AP01SDT is text | `DerivationError`: AP01SDT needs a date column; use `.date()` first |
| `periods={...}` (a dictionary, not a list) | `TypeError: string indices must be integers, not 'str'` | `VerbUsageError`: periods must be a list of dictionaries |
| two entries with `number` 1 | error at `to_frame()`: "the name 'AP01SDT' ... is duplicate" | `DerivationError` at the call: period 1 is given two times |

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬────────────┬────────────┬────────┐
│ USUBJID ┆ TR01SDT    ┆ TR01EDT    ┆ ARM    │
│ ---     ┆ ---        ┆ ---        ┆ ---    │
│ str     ┆ date       ┆ date       ┆ str    │
╞═════════╪════════════╪════════════╪════════╡
│ S1      ┆ 2024-01-01 ┆ 2024-02-01 ┆ DRUG A │
└─────────┴────────────┴────────────┴────────┘
""")

cases = {
    "typing error in a key": lambda: dm.adam.adsl.derive_period(
        periods=[{"number": 1, "start": "TR01SDT", "end": "TR01EDT", "treatmnt": "ARM"}]
    ).to_frame(),
    "no end key": lambda: dm.adam.adsl.derive_period(
        periods=[{"number": 1, "start": "TR01SDT"}]
    ).to_frame(),
    "number 100": lambda: dm.adam.adsl.derive_period(
        periods=[{"number": 100, "start": "TR01SDT", "end": "TR01EDT"}]
    ).to_frame(),
}

# Run each case. Print the frame, or the error that stops the call.
for label, call in cases.items():
    try:
        print(f"[{label}]")
        print(call())
    except Exception as err:
        print(f"{type(err).__name__}: {err}")
```

```text
[typing error in a key]
shape: (1, 6)
┌─────────┬────────────┬────────────┬────────┬────────────┬────────────┐
│ USUBJID ┆ TR01SDT    ┆ TR01EDT    ┆ ARM    ┆ AP01SDT    ┆ AP01EDT    │
│ ---     ┆ ---        ┆ ---        ┆ ---    ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       ┆ str    ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-01 ┆ 2024-02-01 ┆ DRUG A ┆ 2024-01-01 ┆ 2024-02-01 │
└─────────┴────────────┴────────────┴────────┴────────────┴────────────┘
[no end key]
KeyError: 'end'
[number 100]
shape: (1, 6)
┌─────────┬────────────┬────────────┬────────┬────────────┬────────────┐
│ USUBJID ┆ TR01SDT    ┆ TR01EDT    ┆ ARM    ┆ AP100SDT   ┆ AP100EDT   │
│ ---     ┆ ---        ┆ ---        ┆ ---    ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       ┆ str    ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-01 ┆ 2024-02-01 ┆ DRUG A ┆ 2024-01-01 ┆ 2024-02-01 │
└─────────┴────────────┴────────────┴────────┴────────────┴────────────┘
```

**Proposed solution.** Where: `src/fleet/adam/adsl_namespace.py:241-247` (the start of the loop over `periods`).

Change: check each entry before it is used: the type of `periods`, the keys, the number and
the dtype of the two date columns.

```python
# before
for period in periods:
    n = period["number"]
    prefix = f"AP{n:02d}"
    sdt_col = period["start"]
    edt_col = period["end"]

# after
valid = {"number", "start", "end", "treatment", "treatment_value"}
if not isinstance(periods, list) or not all(isinstance(p, dict) for p in periods):
    raise VerbUsageError("derive_period(): periods must be a list of dictionaries.")
for period in periods:
    unknown = sorted(set(period) - valid)
    if unknown:
        raise DerivationError(
            f"derive_period(): unknown key(s) {name_hints(unknown, sorted(valid))}. "
            f"Valid keys: {sorted(valid)}."
        )
    missing = sorted({"number", "start", "end"} - set(period))
    if missing:
        raise DerivationError(f"derive_period(): a period entry has no {missing} key.")
    n = period["number"]
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 99:
        raise DerivationError(f"derive_period(): number={n!r} must be a whole number, 1 to 99.")
```

Weakness: a program that passed an extra key on purpose (for example a `label`) stops. No ADR
changes.

**Result once corrected.** The same three calls (expected, not run):

```text
[typing error in a key]
DerivationError: derive_period(): unknown key(s) 'treatmnt' (did you mean 'treatment'?). Valid
    keys: ['end', 'number', 'start', 'treatment', 'treatment_value'].
[no end key]
DerivationError: derive_period(): a period entry has no ['end'] key.
[number 100]
DerivationError: derive_period(): number=100 must be a whole number, 1 to 99.
```


### DATE-F14. Low. `first_date, last_date, count_events, merge_adsl, join_adsl, study_day, flag_first, date`: a wrong argument gives a raw Polars or Python error

**The issue.**

1. The programmer makes a usual mistake: a typing error in an argument, a key with two types,
   a reference frame with no reference column.
2. Most Fleet verbs answer with a `DerivationError` that names the verb, the argument and a
   "did you mean". The calls below do not. They let the Polars or Python error through.
3. The three most important sub-cases:
   - `last_date(impute="lst")`: the typing error is read as a column name. The message is about
     a column "lst" of EX. It does not say that `impute` takes `first`, `mid`, `last` or `none`.
     (`date(impute="frist")` gives the correct message.)
   - `join_adsl` with USUBJID as a number in ADSL and as text in the pipeline: a Polars
     `SchemaError`. `merge()` gives a clear message for the same case and names the SAS rule.
   - `study_day` with a pinned ADSL that has no TRTSDT: `ColumnNotFoundError: "TRTSDT" not
     found`. The message does not say that the column is missing in the pinned ADSL, and it
     does not name `ref_col=`.
4. The rule: the project rule in the task ("maintainability: error messages when an argument is
   wrong"), and ADR-0032 for the joins ("stop ... and the message names the columns").
5. Downstream: no wrong value, because each case stops. The cost is time: a beginner in Python
   cannot find the cause from the message.

| Call | Today | Once corrected |
| --- | --- | --- |
| `first_date(..., from_dataset=[ex])`, `count_events(..., from_dataset=[ex])` | `AttributeError: 'list' object has no attribute 'columns'` (the check message says a list is accepted) | accept the list (concatenate), or `VerbUsageError`: one DataFrame only |
| `first_date(..., where=pl.col("NOPE") > 0)` | Polars `ColumnNotFoundError` | `DerivationError`: where= reads 'NOPE', not in from_dataset |
| `first_date(..., by=["SUBJID"])` | Polars `ColumnNotFoundError` that lists the internal column `__key__` | `DerivationError`: by= column not in from_dataset, did you mean 'USUBJID' |
| `first_date`, `merge_adsl`, `study_day` with a key of two types | Polars `SchemaError` | `DerivationError`: key 'USUBJID' is String in the pipeline and Int64 in ADSL. Cast one side |
| `merge_adsl(adsl.lazy())`, `study_day(adsl=adsl.lazy())` | `TypeError: expected other to be a 'DataFrame', not 'LazyFrame'` | accept a LazyFrame (collect it), as `merge` and `pin` do |
| `study_day(..., date_col="ASTDTX")` with a pin | Polars error that lists `__pin_TRTSDT__` | `DerivationError`: column 'ASTDTX' not found, did you mean 'ASTDT' |
| `flag_first(..., by="USUBJID")` (text, not a list) | `DerivationError`: column 'D' not found | read a text as a list of one name, as `order_by` does |
| `date(...)` on a column where all values are missing (dtype Null) | "expected String type, got: null" | all results null, no error |
| `date(..., min_date="RFSTDTC")` with text that holds a time | Polars cast error at `to_frame()` | read the text with `date_part`, as the other verbs do |

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ex = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ EXENDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-10 │
│ S1      ┆ 2024-02    │
└─────────┴────────────┘
""")

dm = pl.from_repr("""\
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S2      │
└─────────┘
""")

ae = pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ ASTDT      │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-12 │
│ S2      ┆ 2024-01-20 │
└─────────┴────────────┘
""")

adsl_num_key = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ i64     ┆ i64 │
╞═════════╪═════╡
│ 1       ┆ 30  │
│ 2       ┆ 40  │
└─────────┴─────┘
""")

adsl_no_trtsdt = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 30  │
│ S2      ┆ 40  │
└─────────┴─────┘
""")

cases = {
    'last_date(impute="lst")': lambda: (
        dm.adam.adsl
        .last_date("TRTEDT", from_dataset=ex, date_col="EXENDTC", impute="lst")
        .to_frame()
    ),
    "join_adsl, USUBJID is a number in ADSL": lambda: (
        ae.adam.occds("ADAE").pin("ADSL", adsl_num_key).join_adsl("AGE").to_frame()
    ),
    "study_day, pinned ADSL has no TRTSDT": lambda: (
        ae.adam.occds("ADAE")
        .pin("ADSL", adsl_no_trtsdt)
        .study_day("ASTDY", date_col="ASTDT")
        .to_frame()
    ),
}

# Run each case. Print the frame, or the error that stops the call.
for label, call in cases.items():
    try:
        print(f"[{label}]")
        print(call())
    except Exception as err:
        print(f"{type(err).__name__}: {err}")
```

```text
[last_date(impute="lst")]
ColumnNotFoundError: unable to find column "lst"; valid columns: ["USUBJID", "EXENDTC"]
[join_adsl, USUBJID is a number in ADSL]
SchemaError: datatypes of join keys don't match - `USUBJID`: str on left does not match `USUBJID`:
    i64 on right (and no other type was available to cast to)
[study_day, pinned ADSL has no TRTSDT]
ColumnNotFoundError: "TRTSDT" not found
```

**Proposed solution.** Where: the argument checks at the start of each verb.
- `src/fleet/adam/_mixins.py:992-1001` (`_date_agg`): check `impute` against `_IMPUTE_CHOICES`
  (the check of `date()` at lines 1270-1276), check `by` and the columns of `where` with
  `require_columns`.
- `src/fleet/core/joins.py`: one new helper `require_same_key_types`, called by `join_adsl`
  (`_mixins.py:262`), `merge_adsl` (`_mixins.py:836`), `_date_agg`, `count_events` and
  `study_day` (`_verb_mixin.py:2120`). It holds the message that `_merge_impl` has today at
  `_verb_mixin.py:1460-1468`.
- `src/fleet/core/_verb_mixin.py:2102` and `2117`: call `require_columns` for `ref_col` on the
  pinned frame.

```python
# before (_mixins.py, _date_agg)
verb = "first_date" if agg_fn == "min" else "last_date"
require_frames(f"{verb}('{target}')", from_dataset)

# after
verb = "first_date" if agg_fn == "min" else "last_date"
require_frames(f"{verb}('{target}')", from_dataset)
if impute is not None and impute not in _IMPUTE_CHOICES:
    close = difflib.get_close_matches(str(impute), _IMPUTE_CHOICES, n=1)
    raise DerivationError(
        f"{verb}('{target}'): impute={impute!r} is not supported. "
        + (f"Did you mean {close[0]!r}? " if close else "")
        + f"Choose one of {list(_IMPUTE_CHOICES)}."
    )

# new helper (core/joins.py), the text of _merge_impl made common
def require_same_key_types(verb, left_schema, right_schema, keys, *, right_name):
    for key in keys:
        ltype, rtype = left_schema[key], right_schema[key]
        if ltype != rtype and not (ltype.is_numeric() and rtype.is_numeric()):
            raise DerivationError(
                f"{verb}: key '{key}' is {ltype} in the pipeline and {rtype} in {right_name}. "
                "Cast one side first."
            )
```

Weakness: `_date_agg` accepted a column name or a date literal for `impute` through
`impute_dtc_to_date`; no docstring states it, and the check removes it. Tests that expect the
Polars error type (`ColumnNotFoundError`, `SchemaError`) must expect `DerivationError`.

**Result once corrected.** The same three calls (expected, not run):

```text
[last_date(impute="lst")]
DerivationError: last_date('TRTEDT'): impute='lst' is not supported. Did you mean 'last'? Choose
    one of ['first', 'mid', 'last', 'none'].
[join_adsl, USUBJID is a number in ADSL]
DerivationError: join_adsl(): key 'USUBJID' is String in the pipeline and Int64 in the pinned
    ADSL. Cast one side first.
[study_day, pinned ADSL has no TRTSDT]
DerivationError: study_day(): column(s) 'TRTSDT' not found in the pinned ADSL. Available
    columns: ['USUBJID', 'AGE']
```


### DATE-F15. Low. `merge_adsl, merge, date, first_date, adsl.age_years`: small inconsistencies between verbs and in messages

**The issue.**

1. Each sub-case is small. Together they make the result of a call hard to predict.
2. The three most important sub-cases:
   - `keep=[]`. `merge_adsl(adsl, keep=[])` brings no ADSL column. `merge(adsl, on=..., keep=[])`
     brings each ADSL column (`_verb_mixin.py:1475`, `if keep:` reads an empty list as "not
     given"). ADR-0032 gives one meaning to `keep` ("keep limits the right dataset"). A spec
     that makes the `keep` list by program can give an empty list.
   - `date("ASTDTM", ..., flag="MYF")`. A custom name for the date flag removes the time flag
     (`utils.py:790-793`: the TMF name is made only when the custom name holds "DTF"). The time
     is imputed (00:00:00) and no TMF column exists. ADaMIG 1.3 section 3.3.3 asks for the flag.
   - `date(..., min_date="2024-02-30")`. A date literal that is not a real date is read as "no
     bound" (`utils.py:856-858`, `strict=False`). The call runs, the bound is not applied, and
     there is no message. A typing error in a cut-off date changes the imputed dates silently.
3. Downstream: for `min_date`, an imputed ASTDT that is before the cut-off, so TRTEMFL can be
   wrong for a partial date. For the flag, a define that states an imputation with no flag
   variable. For `keep=[]`, columns that the spec did not ask for, or a "both sides" error.

| Call | Today | Once corrected |
| --- | --- | --- |
| `date("ASTDT", ...)` on `2024-03-15T24:00` | ASTDT = 2024-03-15, but the warning says "not ISO 8601, so ASTDT is null for them" | the warning says "the time part is not ISO 8601; the date is kept" |
| `date("ASTDTM", ...)` on `2024-03-15T10:30:60` | ASTDTM = 10:31:00, same warning text ("is null") | null, as the warning says (second 60 is not in the range) |
| `first_date(..., impute="first")` with the value `2024-02-30` | warning "left out ... Pass impute= to impute partial dates" (impute is given) | warning "1 value is not a real date, left out" |
| `date("ASTDTM", source="AESTDTC", time="AESTTM")` where AESTDTC holds a time | the time column is not used, no message | one warning with the count of records where the two times differ |
| `adsl.age_years()` with AGE 30 and a null AGEU | AAGE null, no warning (an unknown unit such as `YEAR` gives a warning) | the null unit is in the count of the warning |

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

ae = pl.from_repr("""\
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ AESTDTC    ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-03    ┆ 2024-03-20 │
│ S2      ┆ 2024-03-15 ┆ 2024-03-01 │
└─────────┴────────────┴────────────┘
""")

adsl = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 30  │
│ S2      ┆ 40  │
└─────────┴─────┘
""")

cases = {
    "merge_adsl(keep=[])": lambda: ae.adam.occds("ADAE").merge_adsl(adsl, keep=[]).to_frame(),
    "merge(keep=[])": lambda: (
        ae.adam.occds("ADAE").merge(adsl, on="USUBJID", keep=[]).to_frame()
    ),
    'date(flag="MYF") on a *DTM target': lambda: (
        ae.adam.occds("ADAE")
        .date("ASTDTM", source="AESTDTC", flag="MYF")
        .keep("AESTDTC", "ASTDTM", "MYF")
        .to_frame()
    ),
    'date(min_date="2024-02-30")': lambda: (
        ae.adam.occds("ADAE")
        .date("ASTDT", source="AESTDTC", min_date="2024-02-30")
        .keep("AESTDTC", "ASTDT", "ASTDTF")
        .to_frame()
    ),
}

# Run each case. Print the frame, or the error that stops the call.
for label, call in cases.items():
    try:
        print(f"[{label}]")
        print(call())
    except Exception as err:
        print(f"{type(err).__name__}: {err}")
```

```text
[merge_adsl(keep=[])]
shape: (2, 3)
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ AESTDTC    ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-03    ┆ 2024-03-20 │
│ S2      ┆ 2024-03-15 ┆ 2024-03-01 │
└─────────┴────────────┴────────────┘
[merge(keep=[])]
shape: (2, 4)
┌─────────┬────────────┬────────────┬─────┐
│ USUBJID ┆ AESTDTC    ┆ TRTSDT     ┆ AGE │
│ ---     ┆ ---        ┆ ---        ┆ --- │
│ str     ┆ str        ┆ date       ┆ i64 │
╞═════════╪════════════╪════════════╪═════╡
│ S1      ┆ 2024-03    ┆ 2024-03-20 ┆ 30  │
│ S2      ┆ 2024-03-15 ┆ 2024-03-01 ┆ 40  │
└─────────┴────────────┴────────────┴─────┘
[date(flag="MYF") on a *DTM target]
shape: (2, 3)
┌────────────┬─────────────────────┬──────┐
│ AESTDTC    ┆ ASTDTM              ┆ MYF  │
│ ---        ┆ ---                 ┆ ---  │
│ str        ┆ datetime[μs]        ┆ str  │
╞════════════╪═════════════════════╪══════╡
│ 2024-03    ┆ 2024-03-01 00:00:00 ┆ D    │
│ 2024-03-15 ┆ 2024-03-15 00:00:00 ┆ null │
└────────────┴─────────────────────┴──────┘
[date(min_date="2024-02-30")]
shape: (2, 3)
┌────────────┬────────────┬────────┐
│ AESTDTC    ┆ ASTDT      ┆ ASTDTF │
│ ---        ┆ ---        ┆ ---    │
│ str        ┆ date       ┆ str    │
╞════════════╪════════════╪════════╡
│ 2024-03    ┆ 2024-03-01 ┆ D      │
│ 2024-03-15 ┆ 2024-03-15 ┆ null   │
└────────────┴────────────┴────────┘
```

**Proposed solution.** Where:
- `src/fleet/core/_verb_mixin.py:1475`: `if keep:` becomes `if keep is not None:`.
- `src/fleet/adam/utils.py:790-793` (`_resolve_flag_names`): a custom name on a `*DTM` target
  must give the two names, or stop.
- `src/fleet/adam/utils.py:856-860` (`_apply_bounds`) or the start of `date()`: check a literal
  bound with `_parse_date_literal` and raise when it is not a real date.

```python
# before (_verb_mixin.py:1475)
if keep:

# after
if keep is not None:

# before (utils.py:790-793)
if isinstance(flag, str):
    dtf = flag
    tmf = flag.replace("DTF", "TMF") if "DTF" in flag and output_type == "dtm" else None
    return dtf, tmf

# after
if isinstance(flag, str):
    if output_type == "dtm" and "DTF" not in flag:
        raise DerivationError(
            f"date('{target}'): flag='{flag}' names the date flag only. On a *DTM target give "
            "a name that holds DTF (the time flag takes TMF), or flag=True."
        )
    return flag, flag.replace("DTF", "TMF") if output_type == "dtm" else None

# after (utils.py, _apply_bounds, before the bound is used)
if _is_date_literal(bound_name) and _parse_date_literal(bound_name) is None:
    raise DerivationError(f"date(): bound '{bound_name}' is not a real date.")
```

Weakness: `merge(keep=[])` now brings no column, so a program that relied on "empty means all"
changes; the text of ADR-0032 already describes the new result. A call with `flag="MYF"` on a
`*DTM` target stops.

**Result once corrected.** The same four calls (expected, not run):

```text
[merge_adsl(keep=[])]
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ AESTDTC    ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-03    ┆ 2024-03-20 │
│ S2      ┆ 2024-03-15 ┆ 2024-03-01 │
└─────────┴────────────┴────────────┘
[merge(keep=[])]
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ AESTDTC    ┆ TRTSDT     │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ str        ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-03    ┆ 2024-03-20 │
│ S2      ┆ 2024-03-15 ┆ 2024-03-01 │
└─────────┴────────────┴────────────┘
[date(flag="MYF") on a *DTM target]
DerivationError: date('ASTDTM'): flag='MYF' names the date flag only. On a *DTM target give a
    name that holds DTF (the time flag takes TMF), or flag=True.
[date(min_date="2024-02-30")]
DerivationError: date(): bound '2024-02-30' is not a real date.
```


### DATE-F16. Low (ADR question). `merge (on `df.adam.adsl`)`: a merge with a frame that repeats the subject makes two ADSL records, with no message

**The issue.**

1. The programmer builds ADSL and merges DS to get the end-of-study status. Subject S1 has two
   DS records by mistake (or because the `where=` filter is missing).
2. Fleet gives two ADSL records for S1. There is no warning and no error.
3. ADR-0032 decided this on purpose: "Generic `merge` decides nothing about the key, because
   one-to-many is a normal join (DM onto AE)", and SAS MERGE gives no NOTE for a one-to-many
   merge either. So this is not a defect of the code against the ADR.
4. The question for the ADR: the example of the ADR is AE on the left and DM on the right. On
   the ADSL namespace the left side is the subject-level data set. ADaMIG 1.3 section 3.2 says
   ADSL holds one record per subject. `merge_adsl`, `join_adsl` and `study_day` stop on a
   repeated subject for this reason. The generic `merge` on `df.adam.adsl` does not.
5. Downstream: the subject counts (N) in each table are too high by one for S1. Each later
   `merge_adsl` stops with "ADSL has more than one row", far from the cause.
6. Today the programmer can protect the call with `validate="m:1"` (each key one time in the
   right frame). The request is to make this the default on the ADSL namespace.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

dm = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 30  │
│ S2      ┆ 40  │
└─────────┴─────┘
""")

ds = pl.from_repr("""\
┌─────────┬───────────────┬────────────┐
│ USUBJID ┆ DSDECOD       ┆ DSSTDTC    │
│ ---     ┆ ---           ┆ ---        │
│ str     ┆ str           ┆ str        │
╞═════════╪═══════════════╪════════════╡
│ S1      ┆ COMPLETED     ┆ 2024-03-01 │
│ S1      ┆ ADVERSE EVENT ┆ 2024-03-02 │
│ S2      ┆ COMPLETED     ┆ 2024-03-05 │
└─────────┴───────────────┴────────────┘
""")

adsl = dm.adam.adsl.merge(ds, on="USUBJID", keep=["DSDECOD"]).to_frame()
print(adsl)
```

```text
shape: (3, 3)
┌─────────┬─────┬───────────────┐
│ USUBJID ┆ AGE ┆ DSDECOD       │
│ ---     ┆ --- ┆ ---           │
│ str     ┆ i64 ┆ str           │
╞═════════╪═════╪═══════════════╡
│ S1      ┆ 30  ┆ COMPLETED     │
│ S1      ┆ 30  ┆ ADVERSE EVENT │
│ S2      ┆ 40  ┆ COMPLETED     │
└─────────┴─────┴───────────────┘
```

**Proposed solution.** Where: `src/fleet/adam/adsl_namespace.py` (a new override of `merge` in `ADSLNamespace`); the
shared code in `src/fleet/core/_verb_mixin.py:1360-1429` does not change.

Change: on `df.adam.adsl`, `validate` defaults to `"m:1"`. A new value `"m:m"` states that the
programmer wants more than one record per key.

```python
# before: ADSLNamespace has no merge; it inherits SharedVerbsMixin.merge(validate=None)

# after (adsl_namespace.py)
def merge(self, dataset=None, *, on=None, how="left", keep=None, where=None,
          validate: Literal["m:1", "1:m", "1:1", "m:m"] | None = "m:1") -> Self:
    """As the shared merge, but each key must occur once in *dataset* (ADaMIG 1.3: ADSL
    holds one record per subject). Pass validate="m:m" to permit repeats."""
    return super().merge(
        dataset, on=on, how=how, keep=keep, where=where,
        validate=None if validate == "m:m" else validate,
    )
```

Weakness: an ADSL program that merges a one-to-many frame on purpose and then selects one
record stops until it gives `validate="m:m"` or filters first. ADR-0032 needs one line: "on the
ADSL namespace the default is m:1".

**Result once corrected.** The same call stops at `to_frame()`. The message below is real: it is the output today of the
same call with `validate="m:1"` (run now).

```python
# the imports and the input frames are the same as in "Code today"
adsl = dm.adam.adsl.merge(ds, on="USUBJID", keep=["DSDECOD"], validate="m:1").to_frame()
print(adsl)
```

```text
DerivationError: merge(validate='m:1'): the right frame has more than one row for 1 value(s) of
    USUBJID (USUBJID=S1).
```

The programmer then filters DS to one record per subject (`where=`), and the merge gives one
record per subject.


### DATE-F17. Low. `duration`: hours from a date column read the date as midnight, with no warning

**The issue.**

1. The programmer computes the hours from the dose (a date-time) to the sample. The sample
   column PCDT is a date, with no time.
2. Fleet reads the date as 00:00:00 and gives 1.0 hour (dose at 23:00, sample "at midnight").
   There is no warning (`_verb_mixin.py:1909-1913`: a column that is not text is used as it
   is).
3. The same value as text (`PCDTC = "2024-01-02"`) gives null and a warning: "1 value(s) of
   PCDTC have no hour and minute ... To impute a time with a flag, derive a *DTM variable with
   .date() first."
4. The rule: ADR-0022: "A sub-day duration on text with no time gives null and one warning",
   and "a date read as midnight would fall before a 09:00 dose" (the reason that `on_treatment`
   stays at date level). ADR-0011: "A value with no time ... gives null: nothing is invented."
   A `pl.Date` has no time, so the same rule must apply.
5. Downstream: an elapsed time (for example ARELTM in ADPC) with an invented midnight. The
   value can be wrong by up to 24 hours, and it has no imputation flag.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

pc = pl.from_repr("""\
┌─────────┬─────────────────────┬────────────┬──────────────────┐
│ USUBJID ┆ EXSTDTM             ┆ PCDT       ┆ PCDTC            │
│ ---     ┆ ---                 ┆ ---        ┆ ---              │
│ str     ┆ datetime[μs]        ┆ date       ┆ str              │
╞═════════╪═════════════════════╪════════════╪══════════════════╡
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02       │
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02T01:00 │
└─────────┴─────────────────────┴────────────┴──────────────────┘
""")

adpc = (
    pc.adam
    .duration("HRS_FROM_DATE", start="EXSTDTM", end="PCDT", unit="hours")
    .duration("HRS_FROM_TEXT", start="EXSTDTM", end="PCDTC", unit="hours")
    .to_frame()
)
print(adpc)
```

```text
UserWarning: duration('HRS_FROM_TEXT'): 1 value(s) of PCDTC have no hour and minute, or are not ISO
    8601, so HRS_FROM_TEXT is null for them. To impute a time with a flag, derive a *DTM variable
    with .date() first. Values: ['2024-01-02']
shape: (2, 6)
┌─────────┬─────────────────────┬────────────┬──────────────────┬───────────────┬───────────────┐
│ USUBJID ┆ EXSTDTM             ┆ PCDT       ┆ PCDTC            ┆ HRS_FROM_DATE ┆ HRS_FROM_TEXT │
│ ---     ┆ ---                 ┆ ---        ┆ ---              ┆ ---           ┆ ---           │
│ str     ┆ datetime[μs]        ┆ date       ┆ str              ┆ f64           ┆ f64           │
╞═════════╪═════════════════════╪════════════╪══════════════════╪═══════════════╪═══════════════╡
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02       ┆ 1.0           ┆ null          │
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02T01:00 ┆ 1.0           ┆ 2.0           │
└─────────┴─────────────────────┴────────────┴──────────────────┴───────────────┴───────────────┘
```

**Proposed solution.** Where: `src/fleet/core/_verb_mixin.py:1909-1913` (`_to_date_expr`, the sub-day branch).

Change: a `pl.Date` column in a sub-day unit gives null and a warning. The dtype is known when
the verb is called, so the warning comes at the call.

```python
# before
if dtype != pl.String:
    return col

# after
if dtype == pl.Date:
    name = col.meta.output_name(raise_if_undetermined=False) or "the column"
    warnings.warn(
        f"{call}: {name} is a date with no time, so {target} is null. To impute a time "
        "with a flag, derive a *DTM variable with .date() first.",
        UserWarning,
        stacklevel=3,
    )
    return pl.lit(None, dtype=pl.Datetime("us"))
if dtype != pl.String:
    return col
```

Weakness: a program that wants midnight on purpose must now say so with
`pl.col("PCDT").cast(pl.Datetime)` or with `.date("PCDTM", source="PCDT")`. ADR-0022 needs one
line for a `pl.Date` input.

**Result once corrected.** The same call (expected, not run):

```text
┌─────────┬─────────────────────┬────────────┬──────────────────┬───────────────┬───────────────┐
│ USUBJID ┆ EXSTDTM             ┆ PCDT       ┆ PCDTC            ┆ HRS_FROM_DATE ┆ HRS_FROM_TEXT │
│ ---     ┆ ---                 ┆ ---        ┆ ---              ┆ ---           ┆ ---           │
│ str     ┆ datetime[μs]        ┆ date       ┆ str              ┆ f64           ┆ f64           │
╞═════════╪═════════════════════╪════════════╪══════════════════╪═══════════════╪═══════════════╡
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02       ┆ null          ┆ null          │
│ S1      ┆ 2024-01-01 23:00:00 ┆ 2024-01-02 ┆ 2024-01-02T01:00 ┆ null          ┆ 2.0           │
└─────────┴─────────────────────┴────────────┴──────────────────┴───────────────┴───────────────┘
UserWarning: duration('HRS_FROM_DATE'): PCDT is a date with no time, so HRS_FROM_DATE is null.
    To impute a time with a flag, derive a *DTM variable with .date() first.
UserWarning: duration('HRS_FROM_TEXT'): 1 value(s) of PCDTC have no hour and minute, ...
```

## Part 5. Therapeutic-area verbs (TA)


Scope: the sub-namespaces `onco`, `tte`, `pk`, `vaccine`, `peds`, `neuro`, `ophtha` and
`metabolic` under `src/fleet/adam/`. Commit f9d546a, branch perf/207-flag-ranked-sort.

How to read this file:

- Each "Code today" block runs as it is. The output below it is the real output of a run on
  9 November 2026 (Polars 1.44.2).
- Each "Result once corrected" output is expected. It is not a run, because the repo is
  read-only for this QC.
- The sections are in order of severity: 1 blocker, 1 high, 6 medium, 8 low.
- The code blocks are also files next to this file: `detail_blocks/Fnn.py`, with the output
  in `detail_blocks/Fnn.out`.


---

### TA-F02. Blocker. `metabolic.bmi_category_adult`: a BMI of exactly 25 or 30 gets the lower class

**The issue.**

1. The programmer derives BMI with `adam.bmi()` and then the class with
   `metabolic.bmi_category_adult()`. This is the usual ADVS or ADSL chain.
2. Subject S001 has WEIGHT 64 kg and HEIGHT 160 cm. The exact BMI is 64 / 1.6² = 25.0.
3. A computer stores 1.6 × 1.6 as 2.5600000000000005. So the stored BMI is
   24.999999999999996. Polars prints it as 25.0.
4. The verb compares the stored value with the bound: `24.999999999999996 < 25.0` is true.
   The subject gets "Normal weight".
5. The rule is WHO Technical Report Series 894 (2000): 25.0 to < 30.0 is overweight, and
   30.0 or more is obese. The verb cites this report. So S001 must be "Overweight", and
   S002 (76.8 kg, 160 cm, BMI 30.0) must be "Obese".
6. There is no error and no warning. The listing shows "25.0" next to "Normal weight".
7. Downstream: the subject is counted in the wrong row of the demographics table, and in
   the wrong subgroup of each analysis by BMI class. A height of 160 cm with a weight of
   64 kg or 76.8 kg is a usual subject.
8. A double program does not find it. R gives the same stored value
   (`64 / (160/100)^2 < 25` is `TRUE`), so admiral `derive_vars_cat` gives the same wrong
   class. A SAS program without `ROUND` does the same.
9. ADR-0025 corrected this type of error for `nrind` (comparison at 15 significant
   digits). The category verbs did not get the same change.

Check of the other category verbs, as requested. I searched for a value that is exactly on
a bound but stored just under it (script `float_search_fleet.py`):

| Verb | Raw float comparison | Value found that prints on the bound and is stored under it |
| --- | --- | --- |
| `ophtha.bcva_criterion` | Yes | Yes. `logmar_to_etdrs(round_digits=None)` gives 64.99999999999999 for logMAR 0.40 (exact value 65). Of the 201 logMAR values from -0.30 to 1.70 in steps of 0.01, 56 are stored under the exact value, and for 26 of them the exact value is a whole letter count. `etdrs_to_logmar(round_digits=None)` stores 50 of the 101 letter scores under the exact logMAR, and 2 above it. The default rounding of the two verbs hides this today (see TA-F05). The code below shows it. |
| `neuro.mmse_category` | Yes | No. The total is an integer. I also tried a prorated total (sum / maximum × 30) for each maximum from 15 to 30: no value on 24, 19 or 10 is stored under it. |
| `neuro.moca_category` | Yes | No. Same search on 26 and 18. |
| `peds.bmi_percentile_category` | CDC: yes. WHO: no | No realistic value. The CDC bounds have 8 decimals (for example 18.16219473), so a computed BMI cannot be exactly on one. A BMI typed equal to the P85 gets "Overweight", which is correct. The WHO z-score is rounded to 2 decimals before the comparison. |
| `vaccine.fever_flag` | Yes | No. For each Fahrenheit value from 95.0 to 108.0 in steps of 0.1, `(F - 32) * 5 / 9` and `(F - 32) / 1.8` in Polars give no whole or half degree that is stored under its exact value. 100.4 F gives 38.0 or a value just above it, so the flag is correct. |
| `metabolic.visceral_fat_flag` | Yes | No. The mean of 2 or 3 readings (steps of 0.1 cm) that is exactly 102 or 88 is never stored under it. |
| `peds.prematurity_flag` | Yes | No. Weeks + days / 7 and total days / 7 give exactly 37.0 for 259 days. |

So the same defect is real in `bcva_criterion`, and the other verbs have the same code
pattern with no value that fails today.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

advs = pl.from_repr("""
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ S001    ┆ 64.0   ┆ 160.0  │
│ S002    ┆ 76.8   ┆ 160.0  │
│ S003    ┆ 86.7   ┆ 170.0  │
└─────────┴────────┴────────┘
""")
out = (
    advs.adam.bmi("BMI", weight="WEIGHT", height="HEIGHT")
    .to_frame()
    .adam.metabolic.bmi_category_adult("BMICAT", bmi_col="BMI")
    .to_frame()
)
print(out)
print("BMI as stored:", [repr(v) for v in out["BMI"]])

# The same raw comparison in bcva_criterion.
# logMAR 0.40 is exactly 65 letters. At full precision the stored value is under 65.
bcva = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ LOGMAR │
│ ---     ┆ ---    │
│ str     ┆ f64    │
╞═════════╪════════╡
│ S001    ┆ 0.4    │
│ S002    ┆ 0.3    │
└─────────┴────────┘
""")
out2 = (
    bcva.adam.ophtha.logmar_to_etdrs("ETDRS", source="LOGMAR", round_digits=None)
    .bcva_criterion("GE65FL", value_col="ETDRS", threshold=65)
    .to_frame()
)
print(out2)
print("ETDRS as stored:", [repr(v) for v in out2["ETDRS"]])
```

```text
┌─────────┬────────┬────────┬──────┬───────────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT ┆ BMI  ┆ BMICAT        │
│ ---     ┆ ---    ┆ ---    ┆ ---  ┆ ---           │
│ str     ┆ f64    ┆ f64    ┆ f64  ┆ str           │
╞═════════╪════════╪════════╪══════╪═══════════════╡
│ S001    ┆ 64.0   ┆ 160.0  ┆ 25.0 ┆ Normal weight │
│ S002    ┆ 76.8   ┆ 160.0  ┆ 30.0 ┆ Overweight    │
│ S003    ┆ 86.7   ┆ 170.0  ┆ 30.0 ┆ Obese         │
└─────────┴────────┴────────┴──────┴───────────────┘
BMI as stored: ['24.999999999999996', '29.999999999999993', '30.000000000000004']
┌─────────┬────────┬───────┬────────┐
│ USUBJID ┆ LOGMAR ┆ ETDRS ┆ GE65FL │
│ ---     ┆ ---    ┆ ---   ┆ ---    │
│ str     ┆ f64    ┆ f64   ┆ str    │
╞═════════╪════════╪═══════╪════════╡
│ S001    ┆ 0.4    ┆ 65.0  ┆ null   │
│ S002    ┆ 0.3    ┆ 70.0  ┆ Y      │
└─────────┴────────┴───────┴────────┘
ETDRS as stored: ['64.99999999999999', '70.0']
```

**Proposed solution.**

- Where: `src/fleet/adam/metabolic_namespace.py:312`, and `src/fleet/adam/ophtha_namespace.py:297`
  for `bcva_criterion`.
- What: compare at 15 significant digits, as `nrind` does in `src/fleet/adam/utils.py`
  (ADR-0025, admiral `signif(x, 15)`). The stored BMI does not change. Only the
  comparison changes.

```python
# metabolic_namespace.py, before
bmi = pl.col(bmi_col).cast(pl.Float64).fill_nan(None)

# after
bmi = pl.col(bmi_col).cast(pl.Float64).fill_nan(None).round_sig_figs(15)
```

```python
# ophtha_namespace.py, before
col = pl.col(value_col).cast(pl.Float64).fill_nan(None)

# after
col = pl.col(value_col).cast(pl.Float64).fill_nan(None).round_sig_figs(15)
```

- For one rule in all places, put the line in a small helper in `fleet/adam/utils.py`
  (for example `at_bound(expr)`) and use it in `mmse_category`, `moca_category`,
  `fever_flag`, `visceral_fat_flag`, `prematurity_flag` and the CDC branch of
  `bmi_percentile_category` too.
- Weakness: Fleet then differs from an admiral double program on these subjects, because
  admiral `derive_vars_cat` compares the raw value. ADR-0025 needs one line that says the
  15-digit rule applies to each verb that compares a derived value with a bound.

**Result once corrected.**

The same calls. Expected output, not a run:

```text
┌─────────┬────────┬────────┬──────┬────────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT ┆ BMI  ┆ BMICAT     │
│ ---     ┆ ---    ┆ ---    ┆ ---  ┆ ---        │
│ str     ┆ f64    ┆ f64    ┆ f64  ┆ str        │
╞═════════╪════════╪════════╪══════╪════════════╡
│ S001    ┆ 64.0   ┆ 160.0  ┆ 25.0 ┆ Overweight │
│ S002    ┆ 76.8   ┆ 160.0  ┆ 30.0 ┆ Obese      │
│ S003    ┆ 86.7   ┆ 170.0  ┆ 30.0 ┆ Obese      │
└─────────┴────────┴────────┴──────┴────────────┘
┌─────────┬────────┬───────┬────────┐
│ USUBJID ┆ LOGMAR ┆ ETDRS ┆ GE65FL │
│ ---     ┆ ---    ┆ ---   ┆ ---    │
│ str     ┆ f64    ┆ f64   ┆ str    │
╞═════════╪════════╪═══════╪════════╡
│ S001    ┆ 0.4    ┆ 65.0  ┆ Y      │
│ S002    ┆ 0.3    ┆ 70.0  ┆ Y      │
└─────────┴────────┴───────┴────────┘
```

The expected classes come from WHO TRS 894. The expected flag comes from the cited formula:
(1.7 - 0.40) / 0.02 = 65 letters.

---

### TA-F01. High. `tte.param`: `create_datetime=True` drops an event on the stop date

**The issue.**

1. The programmer derives overall survival with `stop_at={"EOSDT": (4, "END OF STUDY")}`.
   EOSDT in ADSL is a date. The death record has a date and a time.
2. Subject A dies on 2024-06-01 at 15:00. EOSDT is 2024-06-01.
3. With `create_datetime=False`, Fleet gives the event: CNSR 0, ADT 2024-06-01, AVAL 153.
   This is correct.
4. With `create_datetime=True`, Fleet changes the stop date to the date-time
   2024-06-01 00:00. The death at 15:00 is then "after the stop", and Fleet drops it.
   The subject is censored on 2024-05-01 with CNSR 4, AVAL 122.
5. The rule is ADR-0043: "Event and censor records after it are dropped; a record on the
   stop date stays." The death is on the stop date, so it must stay.
6. There is no warning. The same data gives an event or a censored subject, and only the
   `create_datetime` argument decides.
7. Downstream: one death is not in the Kaplan-Meier estimate and the subject has 31 days
   less follow-up. A double program in SAS or admiral that uses dates gives CNSR 0, so the
   compare shows a difference on CNSR, ADT and AVAL for each such subject.
8. It is not a blocker only because `create_datetime=True` is not the default and the
   event needs a time part.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)
pl.Config.set_tbl_cols(-1)
pl.Config.set_tbl_width_chars(120)

adsl = pl.from_repr("""
┌─────────┬────────────┬────────────┬────────────┐
│ USUBJID ┆ TRTSDT     ┆ EOSDT      ┆ LSTALVDT   │
│ ---     ┆ ---        ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════════╡
│ A       ┆ 2024-01-01 ┆ 2024-06-01 ┆ 2024-05-01 │
└─────────┴────────────┴────────────┴────────────┘
""")
# The death is on the end-of-study date, at 15:00.
death = pl.from_repr("""
┌─────────┬─────────────────────┐
│ USUBJID ┆ ADT                 │
│ ---     ┆ ---                 │
│ str     ┆ datetime[μs]        │
╞═════════╪═════════════════════╡
│ A       ┆ 2024-06-01 15:00:00 │
└─────────┴─────────────────────┘
""")
alive = adsl.select("USUBJID", ADT="LSTALVDT", EVNTDESC=pl.lit("ALIVE"))

for flag in (False, True):
    adtte = (
        adsl.adam.tte.param(
            "OS",
            "Overall Survival",
            start="TRTSDT",
            events={"DEATH": death},
            censors={1: alive},
            stop_at={"EOSDT": (4, "END OF STUDY")},
            create_datetime=flag,
        )
        .aval(unit="days")
        .to_frame()
    )
    print(f"create_datetime={flag}")
    print(adtte.drop("PARAM", "AVALU"))
```

```text
create_datetime=False
┌─────────┬────────────┬────────────┬──────┬──────────┬─────────┬───────┐
│ USUBJID ┆ STARTDT    ┆ ADT        ┆ CNSR ┆ EVNTDESC ┆ PARAMCD ┆ AVAL  │
│ ---     ┆ ---        ┆ ---        ┆ ---  ┆ ---      ┆ ---     ┆ ---   │
│ str     ┆ date       ┆ date       ┆ i64  ┆ str      ┆ str     ┆ f64   │
╞═════════╪════════════╪════════════╪══════╪══════════╪═════════╪═══════╡
│ A       ┆ 2024-01-01 ┆ 2024-06-01 ┆ 0    ┆ DEATH    ┆ OS      ┆ 153.0 │
└─────────┴────────────┴────────────┴──────┴──────────┴─────────┴───────┘
create_datetime=True
┌─────────┬─────────────────────┬─────────────────────┬──────┬──────────────┬─────────┬───────┐
│ USUBJID ┆ STARTDTM            ┆ ADTM                ┆ CNSR ┆ EVNTDESC     ┆ PARAMCD ┆ AVAL  │
│ ---     ┆ ---                 ┆ ---                 ┆ ---  ┆ ---          ┆ ---     ┆ ---   │
│ str     ┆ datetime[μs]        ┆ datetime[μs]        ┆ i64  ┆ str          ┆ str     ┆ f64   │
╞═════════╪═════════════════════╪═════════════════════╪══════╪══════════════╪═════════╪═══════╡
│ A       ┆ 2024-01-01 00:00:00 ┆ 2024-05-01 00:00:00 ┆ 4    ┆ END OF STUDY ┆ OS      ┆ 122.0 │
└─────────┴─────────────────────┴─────────────────────┴──────┴──────────────┴─────────┴───────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/tte.py:101-104` (`_candidates`), with the stop built in
  `_stop_frame` (`tte.py:227`).
- What: when the stop column in ADSL is a date, compare the day of the record with the
  day of the stop. When the stop column is a date-time, keep the comparison with the time.

```python
# tte.py, _candidates, before
df = df.join(stops, on=subject_keys, how="left", nulls_equal=True)
late = pl.col(_STOP).is_not_null() & (pl.col(_ADT) > pl.col(_STOP))

# after: _stop_frame also returns __stop_is_day__ (True when the ADSL column is pl.Date)
df = df.join(stops, on=subject_keys, how="left", nulls_equal=True)
after_day = pl.col(_ADT).cast(pl.Date) > pl.col(_STOP).cast(pl.Date)
after_time = pl.col(_ADT) > pl.col(_STOP)
late = pl.col(_STOP).is_not_null() & (
    pl.when(pl.col("__stop_is_day__")).then(after_day).otherwise(after_time)
)
```

- Weakness: a censor record on the stop date at a later time also stays, so ADTM of a
  censored subject can be later than before. Add a test to `tests/unit` for the two
  `create_datetime` values on one data set, and one line in ADR-0043: "a date stop covers
  the full day".

**Result once corrected.**

The same call with `create_datetime=True`. Expected output, not a run:

```text
create_datetime=True
┌─────────┬─────────────────────┬─────────────────────┬──────┬──────────┬─────────┬───────┐
│ USUBJID ┆ STARTDTM            ┆ ADTM                ┆ CNSR ┆ EVNTDESC ┆ PARAMCD ┆ AVAL  │
│ ---     ┆ ---                 ┆ ---                 ┆ ---  ┆ ---      ┆ ---     ┆ ---   │
│ str     ┆ datetime[μs]        ┆ datetime[μs]        ┆ i64  ┆ str      ┆ str     ┆ f64   │
╞═════════╪═════════════════════╪═════════════════════╪══════╪══════════╪═════════╪═══════╡
│ A       ┆ 2024-01-01 00:00:00 ┆ 2024-06-01 15:00:00 ┆ 0    ┆ DEATH    ┆ OS      ┆ 153.0 │
└─────────┴─────────────────────┴─────────────────────┴──────┴──────────┴─────────┴───────┘
```

CNSR 0 and AVAL 153 are the values that Fleet gives today with `create_datetime=False`,
and that ADR-0043 states.

---

### TA-F03. Medium. `peds.age_months`: one month too few on a birthday

**The issue.**

1. The programmer derives AGEMOS with `age_months()`, AGEY with `age_years()`, and the
   BMI-for-age class with `bmi_percentile_category(reference="CDC2000")`.
2. Subject S001 is born on 2021-03-01 and measured on 2023-03-01, the second birthday.
3. `age_months` computes floor(730 days / 30.4375) = floor(23.98) = 23. `age_years` gives 2.
   So the same row says 2 years and 23 months.
4. The CDC 2000 table starts at 24 months. With AGEMOS 23, the class is null. With 24
   months, BMI 20.0 for a boy is "Obesity".
5. S002 on the fifth birthday gets 59 months and 5 years. S003 is one calendar month old
   and gets 0.
6. The cause: 30.4375 days is a mean month. A period with fewer leap days than the mean is
   a little short, so the floor falls one month under on the birthday.
7. The reference of the verb is correct for the code: admiral `compute_duration` with the
   default `type = "duration"` also gives 23 (I ran admiral 1.4.1). With
   `type = "interval"` admiral gives 24.
8. But the result does not agree with two Fleet decisions. ADR-0025 rejected days / 365.25
   for `age_years`, because a subject was one year off near the birthday. ADR-0026 says the
   CDC row is "the row of the completed month". The module docstring of `peds` also says
   "age in whole calendar months".
9. Downstream: a child measured on a birthday gets no BMI class, or the class of the month
   before. A SAS double program with `INTCK('MONTH', BRTHDT, ADT, 'C')` gives 24, so the
   compare shows AGEMOS and the class as different.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)
pl.Config.set_tbl_cols(-1)

# S001: second birthday. S002: fifth birthday. S003: one month old.
dm = pl.from_repr("""
┌─────────┬────────────┬────────────┬──────┬─────┐
│ USUBJID ┆ BRTHDT     ┆ ADT        ┆ BMI  ┆ SEX │
│ ---     ┆ ---        ┆ ---        ┆ ---  ┆ --- │
│ str     ┆ date       ┆ date       ┆ f64  ┆ str │
╞═════════╪════════════╪════════════╪══════╪═════╡
│ S001    ┆ 2021-03-01 ┆ 2023-03-01 ┆ 20.0 ┆ M   │
│ S002    ┆ 2021-03-01 ┆ 2026-03-01 ┆ 16.9 ┆ M   │
│ S003    ┆ 2020-02-01 ┆ 2020-03-01 ┆ 14.0 ┆ F   │
└─────────┴────────────┴────────────┴──────┴─────┘
""")
out = (
    dm.adam.peds.age_months("AGEMOS", birth_date="BRTHDT", analysis_date="ADT")
    .age_years("AGEY", birth_date="BRTHDT", analysis_date="ADT")
    .bmi_percentile_category(
        "BMICG", bmi_col="BMI", age_months_col="AGEMOS", sex_col="SEX", reference="CDC2000"
    )
    .to_frame()
)
print(out)
```

```text
┌─────────┬────────────┬────────────┬──────┬─────┬────────┬──────┬────────────┐
│ USUBJID ┆ BRTHDT     ┆ ADT        ┆ BMI  ┆ SEX ┆ AGEMOS ┆ AGEY ┆ BMICG      │
│ ---     ┆ ---        ┆ ---        ┆ ---  ┆ --- ┆ ---    ┆ ---  ┆ ---        │
│ str     ┆ date       ┆ date       ┆ f64  ┆ str ┆ i64    ┆ i64  ┆ str        │
╞═════════╪════════════╪════════════╪══════╪═════╪════════╪══════╪════════════╡
│ S001    ┆ 2021-03-01 ┆ 2023-03-01 ┆ 20.0 ┆ M   ┆ 23     ┆ 2    ┆ null       │
│ S002    ┆ 2021-03-01 ┆ 2026-03-01 ┆ 16.9 ┆ M   ┆ 59     ┆ 5    ┆ Overweight │
│ S003    ┆ 2020-02-01 ┆ 2020-03-01 ┆ 14.0 ┆ F   ┆ 0      ┆ 0    ┆ null       │
└─────────┴────────────┴────────────┴──────┴─────┴────────┴──────┴────────────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/peds_namespace.py:157-158`, and line 8 of the module docstring.
- What: completed calendar months, the same idea as `age_between` for years.

```python
# before
days = self._age_in_days("age_months", birth_date, analysis_date)
expr = (days / 30.4375).floor().cast(pl.Int64).alias(target)

# after (ref and birth are the two pl.Date expressions from to_day)
months = (ref.dt.year().cast(pl.Int64) - birth.dt.year()) * 12 + (
    ref.dt.month().cast(pl.Int64) - birth.dt.month()
)
not_reached = (ref.dt.day() < birth.dt.day()).cast(pl.Int64)
expr = (months - not_reached).alias(target)
```

- Weakness: the value then differs from admiral with the default `type = "duration"` and
  agrees with `type = "interval"` and SAS `INTCK(..., 'C')`. A child born on the 31st
  reaches the month on the 1st of the next month when the month is short. The
  `References:` text and ADR-0025 need one line each. If the mean month must stay, add
  `unit="calendar"` as an argument and make the choice visible.

**Result once corrected.**

The same call. Expected output, not a run:

```text
┌─────────┬────────────┬────────────┬──────┬─────┬────────┬──────┬────────────┐
│ USUBJID ┆ BRTHDT     ┆ ADT        ┆ BMI  ┆ SEX ┆ AGEMOS ┆ AGEY ┆ BMICG      │
│ ---     ┆ ---        ┆ ---        ┆ ---  ┆ --- ┆ ---    ┆ ---  ┆ ---        │
│ str     ┆ date       ┆ date       ┆ f64  ┆ str ┆ i64    ┆ i64  ┆ str        │
╞═════════╪════════════╪════════════╪══════╪═════╪════════╪══════╪════════════╡
│ S001    ┆ 2021-03-01 ┆ 2023-03-01 ┆ 20.0 ┆ M   ┆ 24     ┆ 2    ┆ Obesity    │
│ S002    ┆ 2021-03-01 ┆ 2026-03-01 ┆ 16.9 ┆ M   ┆ 60     ┆ 5    ┆ Overweight │
│ S003    ┆ 2020-02-01 ┆ 2020-03-01 ┆ 14.0 ┆ F   ┆ 1      ┆ 0    ┆ null       │
└─────────┴────────────┴────────────┴──────┴─────┴────────┴──────┴────────────┘
```

24, 60 and 1 are the values of admiral `compute_duration(..., type = "interval")`. The two
classes are what the verb gives today when AGEMOS is typed as 24 and 60.

---

### TA-F04. Medium. `vaccine.aval_adis`: `>1280` with no ULOQ column gives a null AVAL

**The issue.**

1. The IS domain has no ISULOQ column. The programmer writes
   `aval_adis("AVAL", uloq_col=None)`.
2. S001 has ISORRES `>1280` and no ISSTRESN. Fleet gives AVAL null.
3. S002 has ISORRES ` <10` (a blank before the sign). S003 has `1:<10` (a titre written as
   a dilution). Fleet gives AVAL null for both. Only `<10` at the start of the text gives
   LLOQ / 2 = 5.
4. The verb says it is based on admiralvaccine `derive_var_aval_adis`. I read that
   function. Without an upper rule, it gives the number after the `>` sign:
   `as.numeric(gsub("^.*?>", "", ISORRES))`, so 1280. It looks for `<` at any place in the
   text (`str_detect(ISORRES, "<")`), so ` <10` and `1:<10` give the lower rule.
5. There is no warning. The three records have no AVAL.
6. Downstream: the highest titres and some of the lowest titres are not in the geometric
   mean titre, and not in the seroconversion count, because `seroconversion_flag` gives
   null when AVAL is null. The GMT is biased, and the QC compare against admiralvaccine
   shows AVAL as different on these records.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

# pl.DataFrame is used here: from_repr removes the leading blank of " <10".
adis = pl.DataFrame(
    {
        "USUBJID": ["S001", "S002", "S003", "S004"],
        "ISSTRESN": [None, None, None, None],
        "ISORRES": [">1280", " <10", "1:<10", "<10"],
        "ISLLOQ": [10.0, 10.0, 10.0, 10.0],
    },
    schema_overrides={"ISSTRESN": pl.Float64},
)
out = adis.adam.vaccine.aval_adis("AVAL", uloq_col=None).to_frame()
print(out)
```

```text
┌─────────┬──────────┬─────────┬────────┬──────┐
│ USUBJID ┆ ISSTRESN ┆ ISORRES ┆ ISLLOQ ┆ AVAL │
│ ---     ┆ ---      ┆ ---     ┆ ---    ┆ ---  │
│ str     ┆ f64      ┆ str     ┆ f64    ┆ f64  │
╞═════════╪══════════╪═════════╪════════╪══════╡
│ S001    ┆ null     ┆ >1280   ┆ 10.0   ┆ null │
│ S002    ┆ null     ┆  <10    ┆ 10.0   ┆ null │
│ S003    ┆ null     ┆ 1:<10   ┆ 10.0   ┆ null │
│ S004    ┆ null     ┆ <10     ┆ 10.0   ┆ 5.0  │
└─────────┴──────────┴─────────┴────────┴──────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/vaccine_namespace.py:341-363` (the two `missing_rule` blocks).
- What: find the sign at any place, and take the number after `>` when there is no ULOQ
  column.

```python
# before (branch without a ULOQ column)
orres_str = pl.col(orres_col).cast(pl.Utf8)
missing_rule = (
    pl.when(orres_str.str.starts_with("<")).then(lloq_val).otherwise(pl.lit(None))
)

# after (one rule for the two branches)
orres_str = pl.col(orres_col).cast(pl.Utf8)
below = orres_str.str.contains("<", literal=True)
above = orres_str.str.contains(">", literal=True)
number = orres_str.str.extract(r">=?\s*([0-9.]+)").cast(pl.Float64)
upper = uloq if uloq_col else number
missing_rule = pl.when(below).then(lloq_val).when(above).then(upper)
```

- Weakness: a text that the old code left null now gets a value, so a test that expects
  null for ` <10` changes. A text with the two signs takes the lower rule, as in
  admiralvaccine. The docstring rule 1 needs the new wording.

**Result once corrected.**

The same call. Expected output, not a run:

```text
┌─────────┬──────────┬─────────┬────────┬────────┐
│ USUBJID ┆ ISSTRESN ┆ ISORRES ┆ ISLLOQ ┆ AVAL   │
│ ---     ┆ ---      ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64      ┆ str     ┆ f64    ┆ f64    │
╞═════════╪══════════╪═════════╪════════╪════════╡
│ S001    ┆ null     ┆ >1280   ┆ 10.0   ┆ 1280.0 │
│ S002    ┆ null     ┆  <10    ┆ 10.0   ┆ 5.0    │
│ S003    ┆ null     ┆ 1:<10   ┆ 10.0   ┆ 5.0    │
│ S004    ┆ null     ┆ <10     ┆ 10.0   ┆ 5.0    │
└─────────┴──────────┴─────────┴────────┴────────┘
```

These are the values of admiralvaccine `derive_var_aval_adis` with
`lower_rule = ISLLOQ / 2` and no `upper_rule` (from the source, the package is not
installed here).

---

### TA-F05. Medium. Six verbs: the stored value is rounded by default

**Decision (2026-11-27, QC-REPORT Q4).** Outcome A: full precision by default. Each docstring adds that a QC program that rounds compares with `fleet compare --abs-tol`.

**The issue.**

1. Six verbs round the value that they store, when the call gives no `round_digits`:
   `ophtha.logmar_to_etdrs` (1 decimal), `ophtha.etdrs_to_logmar` (4), `neuro.centiloid`
   (2), `metabolic.body_fat_pct` (1), `metabolic.waist_hip_ratio` (3) and
   `metabolic.waist_height_ratio` (3).
2. ADR-0025 has the title "A derived value keeps full precision". It made `bmi`, `bsa`,
   `map`, `qtc` and `age_years` unrounded by default, as admiral. Its reason: a rounded
   value moves a subject over a cut-off, and PROC COMPARE against admiral differs on
   nearly every row.
3. The same two effects exist here. Example 1: logMAR 0.301 (Snellen 20/40) is 69.95
   letters. The verb stores 70.0. A criterion "BCVA of 70 letters or more" then gives "Y",
   but 69.95 is under 70.
4. Example 2: SUVR 1.25 gives Centiloid 51.5775. The verb stores 51.58. admiralneuro
   `compute_centiloid` returns `slope * suvr + intercept` with no rounding (I read the
   source). admiralophtha and admiralmetabolic do not round.
5. Downstream: AVAL in ADBCVA, ADAPET or ADVS differs from the admiral double program in
   the last decimals on most rows, and a criterion flag can change.
6. ADR question: ADR-0025 names five verbs only. It does not say if these six are an
   exception. Mahdi must decide (clinical and SAS knowledge decides). The two outcomes are
   below.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)
pl.Config.set_tbl_cols(-1)
pl.Config.set_tbl_width_chars(120)

# Sub-case 1: logMAR 0.301 (Snellen 20/40) is 69.95 letters.
bcva = pl.from_repr("""
┌─────────┬────────┐
│ USUBJID ┆ LOGMAR │
│ ---     ┆ ---    │
│ str     ┆ f64    │
╞═════════╪════════╡
│ S001    ┆ 0.301  │
└─────────┴────────┘
""")
out1 = (
    bcva.adam.ophtha.logmar_to_etdrs("ETDRS", source="LOGMAR")
    .bcva_criterion("GE70FL", value_col="ETDRS", threshold=70)
    .to_frame()
)
print(out1)

# Sub-case 2: Centiloid from SUVR.
pet = pl.from_repr("""
┌─────────┬──────┐
│ USUBJID ┆ SUVR │
│ ---     ┆ ---  │
│ str     ┆ f64  │
╞═════════╪══════╡
│ S001    ┆ 1.25 │
│ S002    ┆ 1.11 │
└─────────┴──────┘
""")
out2 = (
    pet.adam.neuro.centiloid(
        "AVAL", suvr_col="SUVR", tracer="18F-Florbetapir", pipeline="AVID FBP SUVR PIPELINE"
    )
    .to_frame()
)
print(out2)

# Sub-case 3: body fat percentage, the two waist ratios and logMAR.
advs = pl.from_repr("""
┌─────────┬────────┬────────┬───────┬───────┬──────┬─────┬─────┐
│ USUBJID ┆ WSTCIR ┆ HIPCIR ┆ HEIGHT┆ ETDRS ┆ BMI  ┆ AGE ┆ SEX │
│ ---     ┆ ---    ┆ ---    ┆ ---   ┆ ---   ┆ ---  ┆ --- ┆ --- │
│ str     ┆ f64    ┆ f64    ┆ f64   ┆ i64   ┆ f64  ┆ i64 ┆ str │
╞═════════╪════════╪════════╪═══════╪═══════╪══════╪═════╪═════╡
│ S001    ┆ 91.0   ┆ 97.0   ┆ 172.0 ┆ 73    ┆ 27.0 ┆ 55  ┆ M   │
└─────────┴────────┴────────┴───────┴───────┴──────┴─────┴─────┘
""")
out3 = (
    advs.adam.metabolic.body_fat_pct("BFPCT", bmi_col="BMI", age_col="AGE", sex_col="SEX")
    .waist_hip_ratio("WAISTHIP", waist_col="WSTCIR", hip_col="HIPCIR")
    .waist_height_ratio("WAISTHGT", waist_col="WSTCIR", height_col="HEIGHT")
    .to_frame()
    .adam.ophtha.etdrs_to_logmar("LOGMAR", source="ETDRS")
    .to_frame()
    .select("USUBJID", "BFPCT", "WAISTHIP", "WAISTHGT", "LOGMAR")
)
print(out3)
print("unrounded BFPCT:", 1.2 * 27.0 + 0.23 * 55 - 10.8 - 5.4)
print("unrounded WAISTHIP:", 91.0 / 97.0, " WAISTHGT:", 91.0 / 172.0)
```

```text
┌─────────┬────────┬───────┬────────┐
│ USUBJID ┆ LOGMAR ┆ ETDRS ┆ GE70FL │
│ ---     ┆ ---    ┆ ---   ┆ ---    │
│ str     ┆ f64    ┆ f64   ┆ str    │
╞═════════╪════════╪═══════╪════════╡
│ S001    ┆ 0.301  ┆ 70.0  ┆ Y      │
└─────────┴────────┴───────┴────────┘
┌─────────┬──────┬───────┐
│ USUBJID ┆ SUVR ┆ AVAL  │
│ ---     ┆ ---  ┆ ---   │
│ str     ┆ f64  ┆ f64   │
╞═════════╪══════╪═══════╡
│ S001    ┆ 1.25 ┆ 51.58 │
│ S002    ┆ 1.11 ┆ 25.95 │
└─────────┴──────┴───────┘
┌─────────┬───────┬──────────┬──────────┬────────┐
│ USUBJID ┆ BFPCT ┆ WAISTHIP ┆ WAISTHGT ┆ LOGMAR │
│ ---     ┆ ---   ┆ ---      ┆ ---      ┆ ---    │
│ str     ┆ f64   ┆ f64      ┆ f64      ┆ f64    │
╞═════════╪═══════╪══════════╪══════════╪════════╡
│ S001    ┆ 28.9  ┆ 0.938    ┆ 0.529    ┆ 0.24   │
└─────────┴───────┴──────────┴──────────┴────────┘
unrounded BFPCT: 28.85
unrounded WAISTHIP: 0.9381443298969072  WAISTHGT: 0.5290697674418605
```

**Proposed solution.**

Outcome A (my recommendation): full precision by default, as ADR-0025.

- Where: `ophtha_namespace.py:54` and `:95`, `neuro_namespace.py:72`,
  `metabolic_namespace.py:54`, `:95` and `:138`.
- What: the default of `round_digits` becomes `None` in the six signatures. The rounding
  code does not change.

```python
# ophtha_namespace.py, before
def logmar_to_etdrs(self, target: str, *, source: str, round_digits: int | None = 1) -> Self:

# after
def logmar_to_etdrs(self, target: str, *, source: str, round_digits: int | None = None) -> Self:
```

- Weakness of A: the output of each existing pipeline changes in the last decimals, and
  the tests that hold rounded values change. TA-F02 must be corrected in the same change:
  at full precision `logmar_to_etdrs` stores 64.99999999999999 for logMAR 0.40, and
  `bcva_criterion` then misses "65 or more".

Outcome B: keep the rounding, and say so.

- Where: `docs/adr/0025-...md` and the six docstrings.
- What: one line in ADR-0025 that names the six verbs as an exception and gives the
  reason (an ETDRS score is a count of letters, a Centiloid is reported with 2 decimals).
  Each docstring gets the sentence "the stored value is rounded; admiral does not round;
  `round_digits=None` gives the admiral value".
- Weakness of B: the compare against admiral still differs by default, and the flag of
  example 1 stays "Y". The programmer must know that he must write `round_digits=None`.

**Result once corrected.**

Outcome A, the same calls. Expected output, not a run:

```text
┌─────────┬────────┬───────┬────────┐
│ USUBJID ┆ LOGMAR ┆ ETDRS ┆ GE70FL │
│ ---     ┆ ---    ┆ ---   ┆ ---    │
│ str     ┆ f64    ┆ f64   ┆ str    │
╞═════════╪════════╪═══════╪════════╡
│ S001    ┆ 0.301  ┆ 69.95 ┆ null   │
└─────────┴────────┴───────┴────────┘
┌─────────┬──────┬─────────┐
│ USUBJID ┆ SUVR ┆ AVAL    │
│ ---     ┆ ---  ┆ ---     │
│ str     ┆ f64  ┆ f64     │
╞═════════╪══════╪═════════╡
│ S001    ┆ 1.25 ┆ 51.5775 │
│ S002    ┆ 1.11 ┆ 25.9477 │
└─────────┴──────┴─────────┘
┌─────────┬───────┬──────────┬──────────┬────────┐
│ USUBJID ┆ BFPCT ┆ WAISTHIP ┆ WAISTHGT ┆ LOGMAR │
│ ---     ┆ ---   ┆ ---      ┆ ---      ┆ ---    │
│ str     ┆ f64   ┆ f64      ┆ f64      ┆ f64    │
╞═════════╪═══════╪══════════╪══════════╪════════╡
│ S001    ┆ 28.85 ┆ 0.938144 ┆ 0.52907  ┆ 0.24   │
└─────────┴───────┴──────────┴──────────┴────────┘
```

These are the values that the six verbs give today with `round_digits=None` (run in
`fix_sim.py`). 51.5775 is the admiralneuro value.

Outcome B: the output is the same as "Code today". Only ADR-0025 and the docstrings change.

All six sub-cases:

| Call | Today | Once corrected (outcome A) |
| --- | --- | --- |
| `logmar_to_etdrs("ETDRS", source="LOGMAR")`, logMAR 0.301 | 70.0 | 69.95 |
| `etdrs_to_logmar("LOGMAR", source="ETDRS")`, 73 letters | 0.24 | 0.24 (no visible change: the exact value has 2 decimals) |
| `centiloid("AVAL", suvr_col="SUVR", tracer=..., pipeline=...)`, SUVR 1.25 | 51.58 | 51.5775 |
| `body_fat_pct("BFPCT", ...)`, BMI 27, age 55, male | 28.9 | 28.85 |
| `waist_hip_ratio("WAISTHIP", ...)`, 91 / 97 | 0.938 | 0.9381443298969072 |
| `waist_height_ratio("WAISTHGT", ...)`, 91 / 172 | 0.529 | 0.5290697674418605 |

---

### TA-F06. Medium. `onco.aval_resp`, `onco.tumor_response_flag`: an unknown response text gives null with no error

**The issue.**

1. The programmer reads the overall response from RS and writes
   `aval_resp("AVAL", source="AVALC")` and `tumor_response_flag("RSPFL", source="AVALC")`.
2. S002 has `"PR "` with a blank at the end. S003 has `"pr"`. S004 has the iRECIST code
   `"iCPD"`.
3. Fleet gives AVAL null and RSPFL null for the three subjects. There is no error and no
   warning.
4. The module docstring of `onco_namespace.py` (lines 17 to 19) says: "iRECIST codes are
   not supported, and another value raises." The three other verbs do that:
   `best_overall_response`, `confirmed_response_flag` and `filter_pd` stop with a clear
   `DerivationError` on the same data (the code below shows the message).
5. Downstream: S002 and S003 are responders by RECIST 1.1, but they have no RSPFL. They
   are not in the numerator of a response count that uses the flag. The value looks like
   a subject with no response.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

# pl.DataFrame is used here: from_repr removes the trailing blank of "PR ".
adrs = pl.DataFrame(
    {
        "USUBJID": ["S001", "S002", "S003", "S004"],
        "AVALC": ["PR", "PR ", "pr", "iCPD"],
    }
)
out = (
    adrs.adam.onco.aval_resp("AVAL", source="AVALC")
    .tumor_response_flag("RSPFL", source="AVALC")
    .to_frame()
)
print(out)

# The three other onco verbs stop on the same data.
try:
    adrs.with_columns(ADT=pl.date(2024, 1, 1)).adam.onco.filter_pd(
        response_col="AVALC", date_col="ADT"
    ).to_frame()
except Exception as err:
    print(type(err).__name__, ":", err)
```

```text
┌─────────┬───────┬──────┬───────┐
│ USUBJID ┆ AVALC ┆ AVAL ┆ RSPFL │
│ ---     ┆ ---   ┆ ---  ┆ ---   │
│ str     ┆ str   ┆ f64  ┆ str   │
╞═════════╪═══════╪══════╪═══════╡
│ S001    ┆ PR    ┆ 2.0  ┆ Y     │
│ S002    ┆ PR    ┆ null ┆ null  │
│ S003    ┆ pr    ┆ null ┆ null  │
│ S004    ┆ iCPD  ┆ null ┆ null  │
└─────────┴───────┴──────┴───────┘
DerivationError : filter_pd(): unknown response values ['PR ', 'iCPD', 'pr']; known: CR, PR, SD, NON-CR/NON-PD, PD, NE, MISSING, ND, UNK. Recode them first (trim blanks, upper case); iRECIST codes are not supported.
```

**Proposed solution.**

- Where: `src/fleet/adam/onco_namespace.py:194` (`aval_resp`) and `:229`
  (`tumor_response_flag`).
- What: the same `_check_responses` call that `best_overall_response` makes at lines
  314 to 318. For `tumor_response_flag`, the values of `responses=` are also known values.

```python
# aval_resp, before
return self._chain(_resp_num_expr(source).cast(pl.Float64).alias(target))

# after
if source in self._lazy.collect_schema().names():
    values = self._lazy.select(pl.col(source).unique()).collect().get_column(source)
    _check_responses("aval_resp", values)
return self._chain(_resp_num_expr(source).cast(pl.Float64).alias(target))
```

- Weakness: the verb reads the distinct values of the column before the chain continues,
  as `best_overall_response` does. A study that uses `tumor_response_flag` on a column
  that is not RECIST (the verb is grandfathered as a generic flag in ADR-0009) must give
  its values in `responses=`. The `aval_resp` docstring line "Other/null values produce
  null" must change to "ND, UNK and null give null; another value raises".

**Result once corrected.**

The same call. Expected output, not a run:

```text
DerivationError: aval_resp(): unknown response values ['PR ', 'iCPD', 'pr']; known: CR, PR,
SD, NON-CR/NON-PD, PD, NE, MISSING, ND, UNK. Recode them first (trim blanks, upper case);
iRECIST codes are not supported.
```

After the programmer trims and upper-cases AVALC, S002 and S003 get AVAL 2.0 and RSPFL "Y",
as admiralonco `aval_resp("PR")` = 2.

---

### TA-F07. Medium. `metabolic.body_fat_pct`: the adult equation is applied to a child

**The issue.**

1. The programmer writes `body_fat_pct("BFPCT", bmi_col="BMI", age_col="AGE",
   sex_col="SEX")` on an ADVS that holds adolescents and adults.
2. S001 is a girl of 10 years with BMI 18.5. Fleet gives 19.1.
3. The verb cites Deurenberg, Weststrate and Seidell (Br J Nutr 1991;65:105-114). The
   abstract of this paper gives two equations (I read it on PubMed, PMID 2043597):
   - Adults: BF% = 1.20 × BMI + 0.23 × age - 10.8 × sex - 5.4. This is the Fleet code.
   - Children of 15 years and younger: BF% = 1.51 × BMI - 0.70 × age - 3.6 × sex + 1.4.
4. For S001 the child equation gives 1.51 × 18.5 - 0.70 × 10 + 1.4 = 22.3. Fleet gives
   19.1, with no message.
5. The docstring also says "admiralmetabolic ships the same rule". This is not correct.
   The NAMESPACE file of admiralmetabolic exports two functions only:
   `derive_param_waisthgt` and `derive_param_waisthip`.
6. Downstream: in a study with subjects of 12 to 17 years (usual in obesity studies), the
   body fat of each subject of 15 years or younger is about 3 to 6 points too low. A QC
   programmer who reads the paper gets a different value.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

advs = pl.from_repr("""
┌─────────┬──────┬─────┬─────┐
│ USUBJID ┆ BMI  ┆ AGE ┆ SEX │
│ ---     ┆ ---  ┆ --- ┆ --- │
│ str     ┆ f64  ┆ i64 ┆ str │
╞═════════╪══════╪═════╪═════╡
│ S001    ┆ 18.5 ┆ 10  ┆ F   │
│ S002    ┆ 18.5 ┆ 15  ┆ M   │
│ S003    ┆ 18.5 ┆ 16  ┆ M   │
└─────────┴──────┴─────┴─────┘
""")
out = (
    advs.adam.metabolic.body_fat_pct("BFPCT", bmi_col="BMI", age_col="AGE", sex_col="SEX")
    .to_frame()
)
print(out)
```

```text
┌─────────┬──────┬─────┬─────┬───────┐
│ USUBJID ┆ BMI  ┆ AGE ┆ SEX ┆ BFPCT │
│ ---     ┆ ---  ┆ --- ┆ --- ┆ ---   │
│ str     ┆ f64  ┆ i64 ┆ str ┆ f64   │
╞═════════╪══════╪═════╪═════╪═══════╡
│ S001    ┆ 18.5 ┆ 10  ┆ F   ┆ 19.1  │
│ S002    ┆ 18.5 ┆ 15  ┆ M   ┆ 9.5   │
│ S003    ┆ 18.5 ┆ 16  ┆ M   ┆ 9.7   │
└─────────┴──────┴─────┴─────┴───────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/metabolic_namespace.py:170-186`.
- What: this is a clinical decision for Mahdi. Option 1 (my recommendation): use the child
  equation of the same paper for an age of 15 or less. Option 2: give null for an age of
  15 or less and say so in the docstring.

```python
# before
expr = 1.2 * pl.col(bmi_col) + 0.23 * pl.col(age_col) - 10.8 * sex_num - 5.4

# after (option 1)
bmi, age = pl.col(bmi_col), pl.col(age_col)
adult = 1.2 * bmi + 0.23 * age - 10.8 * sex_num - 5.4
child = 1.51 * bmi - 0.70 * age - 3.6 * sex_num + 1.4
expr = pl.when(age <= 15).then(child).otherwise(adult)
```

- Also remove the sentence "admiralmetabolic ships the same rule" from `References:`.
- Weakness: the value of each subject of 15 years or younger changes. The age must be in
  completed years; a decimal age of 15.5 goes to the adult equation.

**Result once corrected.**

The same call, option 1. Expected output, not a run:

```text
┌─────────┬──────┬─────┬─────┬───────┐
│ USUBJID ┆ BMI  ┆ AGE ┆ SEX ┆ BFPCT │
│ ---     ┆ ---  ┆ --- ┆ --- ┆ ---   │
│ str     ┆ f64  ┆ i64 ┆ str ┆ f64   │
╞═════════╪══════╪═════╪═════╪═══════╡
│ S001    ┆ 18.5 ┆ 10  ┆ F   ┆ 22.3  │
│ S002    ┆ 18.5 ┆ 15  ┆ M   ┆ 15.2  │
│ S003    ┆ 18.5 ┆ 16  ┆ M   ┆ 9.7   │
└─────────┴──────┴─────┴─────┴───────┘
```

22.3 and 15.2 come from the child equation of the paper (22.335 and 15.235 before
rounding to 1 decimal). 9.7 is the adult equation and does not change. With option 2, the
first two rows are null. If TA-F05 outcome A is taken, the values are 22.335, 15.235
and 9.68.

---

### TA-F08. Medium. Five verbs: a value in the wrong unit gives a result with no message

**The issue.**

1. Five verbs take a number in a fixed unit that the docstring states: `vaccine.fever_flag`
   (°C), `metabolic.visceral_fat_flag` (cm), `metabolic.waist_height_ratio` (the same unit
   for the two columns), `peds.corrected_age` and `peds.prematurity_flag` (weeks).
2. No verb reads a unit column, and no verb checks that the value is possible in the unit.
3. Sub-case 1: a diary collected in Fahrenheit. 98.6 is a normal temperature. Fleet
   compares 98.6 with 38.0 and gives FEVFL "Y". Each subject has fever.
4. Sub-case 2: a waist of 44 inches is 112 cm. The limit for a man is 102 cm (Grundy 2005,
   cited). Fleet compares 44 with 102 and gives no flag. A height in metres gives a
   waist-to-height ratio of 62.222.
5. Sub-case 3: a gestational age in days. 196 days are 28 weeks. Fleet reads 196 weeks:
   no correction of the age, and no prematurity flag. With 28 weeks, the same child gets
   CORAGE 0.043806 and PREMFL "Y".
6. In SDTM, the unit is in VSSTRESU or in the SUPP qualifier. A site that reports in
   another unit is a usual data problem, and the standard result is not always converted.
7. Downstream: the fever rate is 100 %, or the abdominal obesity rate and the prematurity
   rate are 0 %, on the affected records. A silent wrong value is worse than an error.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)
pl.Config.set_tbl_cols(-1)

# Sub-case 1: a normal temperature in Fahrenheit.
face = pl.from_repr("""
┌─────────┬──────┐
│ USUBJID ┆ TEMP │
│ ---     ┆ ---  │
│ str     ┆ f64  │
╞═════════╪══════╡
│ S001    ┆ 98.6 │
│ S002    ┆ 37.0 │
└─────────┴──────┘
""")
print(face.adam.vaccine.fever_flag("FEVFL", temp_col="TEMP").to_frame())

# Sub-case 2: a waist of 44 inches (112 cm), and a height in metres.
advs = pl.from_repr("""
┌─────────┬────────┬───────────┬────────┬─────┐
│ USUBJID ┆ WSTCIR ┆ WSTCIR_CM ┆ HEIGHT ┆ SEX │
│ ---     ┆ ---    ┆ ---       ┆ ---    ┆ --- │
│ str     ┆ f64    ┆ f64       ┆ f64    ┆ str │
╞═════════╪════════╪═══════════╪════════╪═════╡
│ S001    ┆ 44.0   ┆ 112.0     ┆ 1.8    ┆ M   │
└─────────┴────────┴───────────┴────────┴─────┘
""")
out2 = (
    advs.adam.metabolic.visceral_fat_flag("ABDFL", waist_col="WSTCIR", sex_col="SEX")
    .waist_height_ratio("WAISTHGT", waist_col="WSTCIR_CM", height_col="HEIGHT")
    .to_frame()
)
print(out2)

# Sub-case 3: a gestational age in days (196 days are 28 weeks).
dm = pl.from_repr("""
┌─────────┬─────────┬────────┐
│ USUBJID ┆ AGEDAYS ┆ GESTAG │
│ ---     ┆ ---     ┆ ---    │
│ str     ┆ i64     ┆ f64    │
╞═════════╪═════════╪════════╡
│ S001    ┆ 100     ┆ 196.0  │
│ S002    ┆ 100     ┆ 28.0   │
└─────────┴─────────┴────────┘
""")
out3 = (
    dm.adam.peds.corrected_age("CORAGE", age_days_col="AGEDAYS", gestational_weeks_col="GESTAG")
    .prematurity_flag("PREMFL", gestational_weeks_col="GESTAG")
    .to_frame()
)
print(out3)
```

```text
┌─────────┬──────┬───────┐
│ USUBJID ┆ TEMP ┆ FEVFL │
│ ---     ┆ ---  ┆ ---   │
│ str     ┆ f64  ┆ str   │
╞═════════╪══════╪═══════╡
│ S001    ┆ 98.6 ┆ Y     │
│ S002    ┆ 37.0 ┆ null  │
└─────────┴──────┴───────┘
┌─────────┬────────┬───────────┬────────┬─────┬───────┬──────────┐
│ USUBJID ┆ WSTCIR ┆ WSTCIR_CM ┆ HEIGHT ┆ SEX ┆ ABDFL ┆ WAISTHGT │
│ ---     ┆ ---    ┆ ---       ┆ ---    ┆ --- ┆ ---   ┆ ---      │
│ str     ┆ f64    ┆ f64       ┆ f64    ┆ str ┆ str   ┆ f64      │
╞═════════╪════════╪═══════════╪════════╪═════╪═══════╪══════════╡
│ S001    ┆ 44.0   ┆ 112.0     ┆ 1.8    ┆ M   ┆ null  ┆ 62.222   │
└─────────┴────────┴───────────┴────────┴─────┴───────┴──────────┘
┌─────────┬─────────┬────────┬──────────┬────────┐
│ USUBJID ┆ AGEDAYS ┆ GESTAG ┆ CORAGE   ┆ PREMFL │
│ ---     ┆ ---     ┆ ---    ┆ ---      ┆ ---    │
│ str     ┆ i64     ┆ f64    ┆ f64      ┆ str    │
╞═════════╪═════════╪════════╪══════════╪════════╡
│ S001    ┆ 100     ┆ 196.0  ┆ 0.273785 ┆ null   │
│ S002    ┆ 100     ┆ 28.0   ┆ 0.043806 ┆ Y      │
└─────────┴─────────┴────────┴──────────┴────────┘
```

**Proposed solution.**

- Where: `vaccine_namespace.py:115-121`, `metabolic_namespace.py:121` and `:239-249`,
  `peds_namespace.py:271-274` and `:316-321`.
- What: a plausibility check on the value, with the helper `warn_on_collect` that already
  exists in `src/fleet/core/dtc.py:263`. The value that is not possible gets null, and one
  warning at collect gives the count and the first values. The pipeline stays lazy.

```python
# vaccine_namespace.py fever_flag, before
temp = pl.col(temp_col)

# after
raw = pl.col(temp_col)
temp = warn_on_collect(
    pl.when(raw.is_between(25.0, 45.0)).then(raw),
    raw.is_not_null() & ~raw.is_between(25.0, 45.0),
    lambda n, shown: (
        f"fever_flag(): {n} value(s) of {temp_col} are not a body temperature in °C, "
        f"for example {shown}. Convert the column to °C first."
    ),
    dtype=pl.Float64,
    shown=raw,
)
```

- The limits per verb are in the table below. They are an engineering choice; "ok" accepts
  them.
- Weakness: a limit is a guess. A real value outside it (a waist of 49 cm in a small
  adult) gets null and a warning. An optional `unit_col=` argument that must hold one
  expected unit is the stricter choice, but each call must then give it.

**Result once corrected.**

The same calls. Expected output, not a run:

```text
UserWarning: fever_flag(): 1 value(s) of TEMP are not a body temperature in °C, for example
[98.6]. Convert the column to °C first.
┌─────────┬──────┬───────┐
│ USUBJID ┆ TEMP ┆ FEVFL │
│ ---     ┆ ---  ┆ ---   │
│ str     ┆ f64  ┆ str   │
╞═════════╪══════╪═══════╡
│ S001    ┆ 98.6 ┆ null  │
│ S002    ┆ 37.0 ┆ null  │
└─────────┴──────┴───────┘
UserWarning: visceral_fat_flag(): 1 value(s) of WSTCIR are not a waist in cm, for example
[44.0]. Convert the column to cm first.
UserWarning: waist_height_ratio(): 1 ratio(s) are above 2, for example [62.222]. Give the two
columns in the same unit.
UserWarning: corrected_age(): 1 value(s) of GESTAG are not a gestational age in weeks, for
example [196.0].
UserWarning: prematurity_flag(): 1 value(s) of GESTAG are not a gestational age in weeks, for
example [196.0].
```

All five sub-cases:

| Call | Today | Once corrected |
| --- | --- | --- |
| `fever_flag("FEVFL", temp_col="TEMP")`, 98.6 (°F) | "Y" | null and a warning (limit: 25 to 45 °C) |
| `visceral_fat_flag("ABDFL", waist_col="WSTCIR", sex_col="SEX")`, 44.0 (inches), male | null, no message | null and a warning (limit: 50 to 250 cm) |
| `waist_height_ratio("WAISTHGT", ...)`, 112 cm and 1.8 m | 62.222 | null and a warning (limit: ratio of 2 or less) |
| `corrected_age("CORAGE", ...)`, GESTAG 196 (days) | 0.273785 (no correction) | null and a warning (limit: 20 to 45 weeks) |
| `prematurity_flag("PREMFL", ...)`, GESTAG 196 (days) | null, no message | null and a warning (limit: 20 to 45 weeks) |

`waist_hip_ratio` has the same risk and can take the same ratio limit.

---

### TA-F09. Low. `onco.confirmed_response_flag`, `onco.filter_pd`: a record with no date is dropped with no warning

**The issue.**

1. Subject T4 has PR on 2024-01-01, a PD with no date (a partial date that was not
   imputed), and PR on 2024-01-29.
2. `confirmed_response_flag` removes the record with no date from its work frame. Then
   the PR of 2024-01-01 has a PR 28 days later and nothing between. It gets CRSPFL "Y".
3. `filter_pd` finds no dated PD, so it keeps the three records.
4. ADR-0030 says the verb stops at the first PD of a group, and that it warns on a null
   response, on two assessments on one date, and on a CR followed by a PR. A null date
   has no warning.
5. The correct value is not known: the PD can be before or after the second PR. The
   programmer must see the subject and decide.
6. Downstream: a subject with a progression can be counted as a confirmed responder, and
   nobody sees it in the log.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

# The PD record has no date (a partial date that was not imputed).
adrs = pl.from_repr("""
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ T4      ┆ 2024-01-01 ┆ PR    │
│ T4      ┆ null       ┆ PD    │
│ T4      ┆ 2024-01-29 ┆ PR    │
└─────────┴────────────┴───────┘
""")
out = (
    adrs.adam.onco.confirmed_response_flag("CRSPFL", source="AVALC", date_col="ADT")
    .to_frame()
)
print(out)
print(adrs.adam.onco.filter_pd(response_col="AVALC", date_col="ADT").to_frame())
```

```text
┌─────────┬────────────┬───────┬────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ CRSPFL │
│ ---     ┆ ---        ┆ ---   ┆ ---    │
│ str     ┆ date       ┆ str   ┆ str    │
╞═════════╪════════════╪═══════╪════════╡
│ T4      ┆ 2024-01-01 ┆ PR    ┆ Y      │
│ T4      ┆ null       ┆ PD    ┆ null   │
│ T4      ┆ 2024-01-29 ┆ PR    ┆ null   │
└─────────┴────────────┴───────┴────────┘
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ T4      ┆ 2024-01-01 ┆ PR    │
│ T4      ┆ null       ┆ PD    │
│ T4      ┆ 2024-01-29 ┆ PR    │
└─────────┴────────────┴───────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/onco_namespace.py:118-150` (`_warn_response_data`) and its call
  at line 438; `filter_pd` at lines 523 to 535.
- What: a fourth check, on the frame before the null dates are removed.

```python
# confirmed_response_flag, before
_warn_response_data(scope, grps)

# after
no_date = work.filter(pl.col("__dt").is_null())
if no_date.height:
    rows = no_date.select(grps).unique(maintain_order=True).rows()
    shown = ", ".join(str(r[0] if len(r) == 1 else r) for r in rows[:5])
    warnings.warn(
        f"confirmed_response_flag(): {grps} {shown} have an assessment with no date; "
        "it is not read. Impute the date first.",
        UserWarning,
        stacklevel=2,
    )
_warn_response_data(scope, grps)
```

- The same warning goes into `filter_pd`.
- Weakness: a warning does not change the value. If Mahdi wants the strict rule (a PD
  with no date stops each confirmation of the subject), that is a clinical decision and
  ADR-0030 needs a line.

**Result once corrected.**

The same call. Expected output, not a run:

```text
UserWarning: confirmed_response_flag(): ['USUBJID'] T4 have an assessment with no date; it is
not read. Impute the date first.
┌─────────┬────────────┬───────┬────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ CRSPFL │
│ ---     ┆ ---        ┆ ---   ┆ ---    │
│ str     ┆ date       ┆ str   ┆ str    │
╞═════════╪════════════╪═══════╪════════╡
│ T4      ┆ 2024-01-01 ┆ PR    ┆ Y      │
│ T4      ┆ null       ┆ PD    ┆ null   │
│ T4      ┆ 2024-01-29 ┆ PR    ┆ null   │
└─────────┴────────────┴───────┴────────┘
```

---

### TA-F10. Low. `pk.avalcat`: `digits` does not round as R `signif()`

**The issue.**

1. The programmer writes `avalcat("AVALCAT1", conc_col="PCSTRESN", digits=3)`.
2. The docstring says: "`3` gives `"10.3"` for 10.27, as admiral's `signif(AVAL, 3)`".
3. For a value that is exactly half-way, Fleet rounds away from zero: 10.25 gives "10.3",
   0.125 with 2 digits gives "0.13", 2.5 with 1 digit gives "3".
4. R gives `signif(10.25, 3)` = 10.2, `signif(0.125, 2)` = 0.12 and `signif(2.5, 1)` = 2
   (I ran R). R rounds a half to the even digit.
5. So the sentence "as admiral's signif" is not correct for a half. The Fleet value is the
   SAS `ROUND` value, which ADR-0025 uses for all other verbs.
6. `digits=0` gives a raw Polars message through the pipeline error, not a Fleet message.
7. Downstream: AVALCAT1 is text. A compare against an admiral ADPC shows "10.3" against
   "10.2" on these records. A compare against SAS agrees.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

adpc = pl.from_repr("""
┌─────────┬──────────┬──────────┐
│ USUBJID ┆ PCSTRESN ┆ PCSTRESC │
│ ---     ┆ ---      ┆ ---      │
│ str     ┆ f64      ┆ str      │
╞═════════╪══════════╪══════════╡
│ S001    ┆ 10.25    ┆ 10.25    │
│ S002    ┆ 0.125    ┆ 0.125    │
│ S003    ┆ 2.5      ┆ 2.5      │
└─────────┴──────────┴──────────┘
""")
out = (
    adpc.adam.pk.avalcat("CAT3", conc_col="PCSTRESN", digits=3)
    .avalcat("CAT2", conc_col="PCSTRESN", digits=2)
    .avalcat("CAT1", conc_col="PCSTRESN", digits=1)
    .to_frame()
)
print(out)

try:
    adpc.adam.pk.avalcat("CAT0", conc_col="PCSTRESN", digits=0).to_frame()
except Exception as err:
    print(type(err).__name__, ":", err)
```

```text
┌─────────┬──────────┬──────────┬───────┬──────┬──────┐
│ USUBJID ┆ PCSTRESN ┆ PCSTRESC ┆ CAT3  ┆ CAT2 ┆ CAT1 │
│ ---     ┆ ---      ┆ ---      ┆ ---   ┆ ---  ┆ ---  │
│ str     ┆ f64      ┆ str      ┆ str   ┆ str  ┆ str  │
╞═════════╪══════════╪══════════╪═══════╪══════╪══════╡
│ S001    ┆ 10.25    ┆ 10.25    ┆ 10.3  ┆ 10   ┆ 10   │
│ S002    ┆ 0.125    ┆ 0.125    ┆ 0.125 ┆ 0.13 ┆ 0.1  │
│ S003    ┆ 2.5      ┆ 2.5      ┆ 2.5   ┆ 2.5  ┆ 3    │
└─────────┴──────────┴──────────┴───────┴──────┴──────┘
DerivationError : Pipeline collection failed (InvalidOperationError): digits must be an integer >= 1. Verbs in the chain: avalcat.
```

**Proposed solution.**

- Where: `src/fleet/adam/pk_namespace.py:679-681` (docstring) and `:699-701`.
- What: keep the rounding (it is the SAS rule of ADR-0025). Correct the docstring, and
  check `digits` before the chain.

```python
# docstring, before
#     digits: Significant digits of the number text (default ``None``, no rounding).
#         ``3`` gives ``"10.3"`` for 10.27, as admiral's ``signif(AVAL, 3)``.
# after
#     digits: Significant digits of the number text (default ``None``, no rounding).
#         ``3`` gives ``"10.3"`` for 10.27. A half rounds away from zero, as SAS
#         ``ROUND`` (ADR-0025): 10.25 gives ``"10.3"``, where R ``signif`` gives 10.2.

# code, added before conc_num
if digits is not None and digits < 1:
    raise DerivationError(f"avalcat(): digits={digits}. Give 1 or more significant digits.")
```

- Weakness: the difference from admiral on a half stays. It is now stated, so QC can
  accept it.

**Result once corrected.**

The same calls. The frame is the same as today. Expected output of the `digits=0` call, not
a run:

```text
DerivationError : avalcat(): digits=0. Give 1 or more significant digits.
```

---

### TA-F11. Low. PK verbs: NaN and a missing LLOQ pass with no message

**The issue.**

1. NaN is not null in Polars. A NaN comes from a user expression, for example 0 / 0 in a
   unit conversion. `load_raw_data` reads a CSV NaN as null, so the risk is in derived
   columns.
2. Sub-case 1: S001 has PCSTRESN NaN and PCSTRESC "BLQ". The BLQ rule of ADR-0015 is "no
   number and a BLQ text". Fleet reads NaN as a number, so BLQFL is null and `blq_impute`
   gives AVAL NaN.
3. Sub-case 2: `mdv` gives MDV 0 for the same record. The cited NONMEM rule is MDV 1 on an
   observation with no DV. NONMEM stops on a NaN in DV.
4. Sub-case 3: `log_conc` gives NaN and `avalcat` gives the text "NaN".
5. Sub-case 4: S002 has a BLQ text and no LLOQ. BLQFL is "Y", but
   `blq_impute(method="half_lloq")` gives null, because half of a null LLOQ is null. There
   is no warning.
6. The other namespaces already do this: `neuro`, `ophtha` and `metabolic` change NaN to
   null (`fill_nan(None)`), and the `vaccine` module docstring warns about NaN.
7. Downstream: a NaN in AVAL makes each mean NaN. A BLQ record with no imputed value is
   not in the PK summary, and nobody sees why.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)
pl.Config.set_tbl_cols(-1)
pl.Config.set_tbl_width_chars(120)

# S001: NaN from a user expression (for example 0/0), text BLQ.
# S002: BLQ text and no LLOQ on the record.
# S003: a normal record.
adpc = pl.from_repr("""
┌─────────┬──────────┬──────────┬────────┬──────┐
│ USUBJID ┆ PCSTRESN ┆ PCSTRESC ┆ PCLLOQ ┆ EVID │
│ ---     ┆ ---      ┆ ---      ┆ ---    ┆ ---  │
│ str     ┆ f64      ┆ str      ┆ f64    ┆ i64  │
╞═════════╪══════════╪══════════╪════════╪══════╡
│ S001    ┆ NaN      ┆ BLQ      ┆ 0.1    ┆ 0    │
│ S002    ┆ null     ┆ BLQ      ┆ null   ┆ 0    │
│ S003    ┆ 5.0      ┆ 5.0      ┆ 0.1    ┆ 0    │
└─────────┴──────────┴──────────┴────────┴──────┘
""")
out = (
    adpc.adam.pk.blq_flag("BLQFL", conc_col="PCSTRESN", lloq_col="PCLLOQ")
    .blq_impute("AVAL", conc_col="PCSTRESN", lloq_col="PCLLOQ", method="half_lloq")
    .mdv("MDV", conc_col="PCSTRESN", evid_col="EVID")
    .log_conc("LNAVAL", conc_col="PCSTRESN")
    .avalcat("AVALCAT1", conc_col="PCSTRESN", lloq_col="PCLLOQ")
    .to_frame()
    .drop("PCSTRESC", "EVID")
)
print(out)
```

```text
┌─────────┬──────────┬────────┬───────┬──────┬─────┬──────────┬──────────┐
│ USUBJID ┆ PCSTRESN ┆ PCLLOQ ┆ BLQFL ┆ AVAL ┆ MDV ┆ LNAVAL   ┆ AVALCAT1 │
│ ---     ┆ ---      ┆ ---    ┆ ---   ┆ ---  ┆ --- ┆ ---      ┆ ---      │
│ str     ┆ f64      ┆ f64    ┆ str   ┆ f64  ┆ i64 ┆ f64      ┆ str      │
╞═════════╪══════════╪════════╪═══════╪══════╪═════╪══════════╪══════════╡
│ S001    ┆ NaN      ┆ 0.1    ┆ null  ┆ NaN  ┆ 0   ┆ NaN      ┆ NaN      │
│ S002    ┆ null     ┆ null   ┆ Y     ┆ null ┆ 1   ┆ null     ┆ BLQ      │
│ S003    ┆ 5.0      ┆ 0.1    ┆ null  ┆ 5.0  ┆ 0   ┆ 1.609438 ┆ 5        │
└─────────┴──────────┴────────┴───────┴──────┴─────┴──────────┴──────────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/pk_namespace.py`: the `conc` expression at lines 147, 207, 453
  and 699, `log_conc` at 496, `mdv` at 560, and `blq_impute` at 211-212.
- What: change NaN to null where the concentration is read, and warn when a BLQ record has
  no LLOQ and the method needs it.

```python
# blq_flag, blqfn, blq_impute, before
conc = pl.col(conc_col).cast(pl.Float64)
# after
conc = pl.col(conc_col).cast(pl.Float64).fill_nan(None)

# mdv, before
conditions.append(pl.col(conc_col).cast(pl.Float64, strict=False).is_null())
# after
conditions.append(pl.col(conc_col).cast(pl.Float64, strict=False).fill_nan(None).is_null())

# blq_impute, after the method check (half_lloq and lloq only)
imputed = warn_on_collect(
    imputed,
    is_blq & lloq.is_null(),
    lambda n, shown: f"blq_impute(): {n} BLQ record(s) have no {lloq_col}; {target} is null.",
    dtype=pl.Float64,
)
```

- Weakness: a NaN that the programmer wanted to see as NaN becomes null. The `pk` module
  docstring needs the same NaN sentence as `vaccine`.

**Result once corrected.**

The same call. Expected output, not a run:

```text
UserWarning: blq_impute(): 1 BLQ record(s) have no PCLLOQ; AVAL is null.
┌─────────┬──────────┬────────┬───────┬──────┬─────┬──────────┬──────────┐
│ USUBJID ┆ PCSTRESN ┆ PCLLOQ ┆ BLQFL ┆ AVAL ┆ MDV ┆ LNAVAL   ┆ AVALCAT1 │
│ ---     ┆ ---      ┆ ---    ┆ ---   ┆ ---  ┆ --- ┆ ---      ┆ ---      │
│ str     ┆ f64      ┆ f64    ┆ str   ┆ f64  ┆ i64 ┆ f64      ┆ str      │
╞═════════╪══════════╪════════╪═══════╪══════╪═════╪══════════╪══════════╡
│ S001    ┆ NaN      ┆ 0.1    ┆ Y     ┆ 0.05 ┆ 1   ┆ null     ┆ BLQ      │
│ S002    ┆ null     ┆ null   ┆ Y     ┆ null ┆ 1   ┆ null     ┆ BLQ      │
│ S003    ┆ 5.0      ┆ 0.1    ┆ null  ┆ 5.0  ┆ 0   ┆ 1.609438 ┆ 5        │
└─────────┴──────────┴────────┴───────┴──────┴─────┴──────────┴──────────┘
```

All sub-cases:

| Call | Today | Once corrected |
| --- | --- | --- |
| `blq_flag("BLQFL", ...)`, PCSTRESN NaN, text "BLQ" | null | "Y" (ADR-0015: no number and a BLQ text) |
| `blq_impute("AVAL", ..., method="half_lloq")`, same record | NaN | 0.05 |
| `mdv("MDV", conc_col="PCSTRESN", evid_col="EVID")`, same record | 0 | 1 (NONMEM: no DV) |
| `log_conc("LNAVAL", conc_col="PCSTRESN")`, same record | NaN | null |
| `avalcat("AVALCAT1", ...)`, same record | "NaN" | "BLQ" |
| `blq_impute(..., method="half_lloq")`, BLQ text and PCLLOQ null | null, no message | null and a warning |

---

### TA-F12. Low. Four verbs: a wrong argument is accepted

**The issue.**

1. Sub-case 1: `mmse_category` takes three lower bounds. The programmer gives two of them
   in the wrong order (`normal_threshold=19, mild_threshold=24`). Fleet accepts it. A
   score of 22 gets "Normal" and the class "Mild" can never occur. `moca_category` does
   the same. `metabolic.bmi_category_adult` checks the order of its bounds and stops, so
   the three verbs do not agree.
2. Sub-case 2: `confirmed_response_flag(confirmation_days=-5)` is accepted. A CR one day
   after a CR then confirms it. RECIST 1.1 section 4.4.4 asks for "no less than 4 weeks".
3. Sub-case 3: `tte.aval()` on a frame with no STARTDT and no ADT gives AVAL null on each
   row. It is a call in the wrong place of the chain (before `param()`), and it must stop.
4. Sub-case 4: a partial start date as text (`"2024-01"`) gives AVAL null with no warning.
   `peds.age_days` and `peds.age_years` do the same for a partial birth date.
5. Sub-case 5: the "column not found" message of `confirmed_response_flag` lists
   `__row`, an internal column.
6. Downstream: each case gives a wrong or empty variable with no message. The programmer
   finds it late, in the compare or in the table.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

# Sub-case 1: the two MMSE cut-offs are given in the wrong order.
adqs = pl.from_repr("""
┌─────────┬──────┐
│ USUBJID ┆ AVAL │
│ ---     ┆ ---  │
│ str     ┆ f64  │
╞═════════╪══════╡
│ S001    ┆ 15.0 │
│ S002    ┆ 22.0 │
└─────────┴──────┘
""")
out1 = (
    adqs.adam.neuro.mmse_category(
        "MMSECG", score_col="AVAL", normal_threshold=19, mild_threshold=24
    )
    .to_frame()
)
print(out1)

# Sub-case 2: a negative confirmation window.
adrs = pl.from_repr("""
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ S001    ┆ 2024-01-01 ┆ CR    │
│ S001    ┆ 2024-01-02 ┆ CR    │
└─────────┴────────────┴───────┘
""")
out2 = (
    adrs.adam.onco.confirmed_response_flag(
        "CRSPFL", source="AVALC", date_col="ADT", confirmation_days=-5
    )
    .to_frame()
)
print(out2)

# Sub-case 3: aval() on a frame with no STARTDT and no ADT.
adsl = pl.from_repr("""
┌─────────┬────────────┐
│ USUBJID ┆ TRTSDT     │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S001    ┆ 2024-01-01 │
└─────────┴────────────┘
""")
print(adsl.adam.tte.aval(unit="days").to_frame())

# Sub-case 4: a partial start date as text.
part = pl.from_repr("""
┌─────────┬─────────┬────────────┐
│ USUBJID ┆ STARTDT ┆ ADT        │
│ ---     ┆ ---     ┆ ---        │
│ str     ┆ str     ┆ str        │
╞═════════╪═════════╪════════════╡
│ S001    ┆ 2024-01 ┆ 2024-02-15 │
└─────────┴─────────┴────────────┘
""")
print(part.adam.tte.aval(unit="days").to_frame())

# Sub-case 5: the error message shows an internal column.
try:
    adrs.adam.onco.confirmed_response_flag("CRSPFL", source="AVALCX", date_col="ADT").to_frame()
except Exception as err:
    print(type(err).__name__, ":", err)

# Sub-case 6: the MoCA cut-offs in the wrong order.
out6 = (
    adqs.adam.neuro.moca_category("MOCACG", score_col="AVAL", normal_threshold=18, mci_threshold=26)
    .to_frame()
)
print(out6)
```

```text
┌─────────┬──────┬──────────┐
│ USUBJID ┆ AVAL ┆ MMSECG   │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ f64  ┆ str      │
╞═════════╪══════╪══════════╡
│ S001    ┆ 15.0 ┆ Moderate │
│ S002    ┆ 22.0 ┆ Normal   │
└─────────┴──────┴──────────┘
┌─────────┬────────────┬───────┬────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ CRSPFL │
│ ---     ┆ ---        ┆ ---   ┆ ---    │
│ str     ┆ date       ┆ str   ┆ str    │
╞═════════╪════════════╪═══════╪════════╡
│ S001    ┆ 2024-01-01 ┆ CR    ┆ Y      │
│ S001    ┆ 2024-01-02 ┆ CR    ┆ null   │
└─────────┴────────────┴───────┴────────┘
┌─────────┬────────────┬──────┬───────┐
│ USUBJID ┆ TRTSDT     ┆ AVAL ┆ AVALU │
│ ---     ┆ ---        ┆ ---  ┆ ---   │
│ str     ┆ date       ┆ f64  ┆ str   │
╞═════════╪════════════╪══════╪═══════╡
│ S001    ┆ 2024-01-01 ┆ null ┆ null  │
└─────────┴────────────┴──────┴───────┘
┌─────────┬─────────┬────────────┬──────┬───────┐
│ USUBJID ┆ STARTDT ┆ ADT        ┆ AVAL ┆ AVALU │
│ ---     ┆ ---     ┆ ---        ┆ ---  ┆ ---   │
│ str     ┆ str     ┆ str        ┆ f64  ┆ str   │
╞═════════╪═════════╪════════════╪══════╪═══════╡
│ S001    ┆ 2024-01 ┆ 2024-02-15 ┆ null ┆ null  │
└─────────┴─────────┴────────────┴──────┴───────┘
DerivationError : confirmed_response_flag(): column(s) ['AVALCX'] not found. Available: ['__row', 'USUBJID', 'ADT', 'AVALC']
┌─────────┬──────┬──────────┐
│ USUBJID ┆ AVAL ┆ MOCACG   │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ f64  ┆ str      │
╞═════════╪══════╪══════════╡
│ S001    ┆ 15.0 ┆ Impaired │
│ S002    ┆ 22.0 ┆ Normal   │
└─────────┴──────┴──────────┘
```

**Proposed solution.**

- Where: `neuro_namespace.py:191` and `:298`; `onco_namespace.py:410-419`;
  `tte_namespace.py:364-378`.
- What: check the argument at the start of the verb, with a `DerivationError` that names
  the verb and the fix.

```python
# neuro_namespace.py mmse_category, added before `score = ...`
if not normal_threshold > mild_threshold > moderate_threshold > 0:
    raise DerivationError(
        f"mmse_category(): the cut-offs {normal_threshold}, {mild_threshold}, "
        f"{moderate_threshold} do not strictly descend. Give normal > mild > moderate > 0."
    )

# onco_namespace.py confirmed_response_flag, added after the `responses` check
if confirmation_days < 0:
    raise DerivationError(
        f"confirmed_response_flag(): confirmation_days={confirmation_days}. Give 0 or more."
    )
df = self.to_frame()
_check_columns("confirmed_response_flag", df.columns, [*grps, date_col, source])
df = df.with_row_index("__row")          # the index is added after the check

# tte_namespace.py aval, added after `schema = ...`
names = set(schema.names())
if not names & {"ADT", "ADTM"} or not names & {"STARTDT", "STARTDTM"}:
    raise DerivationError(
        "aval(): the frame has no ADT/ADTM or no STARTDT/STARTDTM. Call param() first."
    )
```

- For sub-case 4, use `warn_on_collect` (see TA-F08) on "the text is not null and the
  date is null".
- Weakness: a call that passed with a wrong argument now stops. That is the aim, but an
  existing test that uses `confirmation_days=0` must still pass, so the check is `< 0`.

**Result once corrected.**

The same calls. Expected output, not a run:

| Call | Today | Once corrected |
| --- | --- | --- |
| `mmse_category("MMSECG", score_col="AVAL", normal_threshold=19, mild_threshold=24)` | 22 gets "Normal", no message | `DerivationError: mmse_category(): the cut-offs 19, 24, 10 do not strictly descend. Give normal > mild > moderate > 0.` |
| `moca_category("MOCACG", score_col="AVAL", normal_threshold=18, mci_threshold=26)` | 22 gets "Normal", no message | `DerivationError: moca_category(): the cut-offs 18, 26 do not strictly descend. Give normal > mci > 0.` |
| `confirmed_response_flag(..., confirmation_days=-5)` | CRSPFL "Y" | `DerivationError: confirmed_response_flag(): confirmation_days=-5. Give 0 or more.` |
| `adsl.adam.tte.aval(unit="days")` with no STARTDT and no ADT | AVAL null | `DerivationError: aval(): the frame has no ADT/ADTM or no STARTDT/STARTDTM. Call param() first.` |
| `aval()` with STARTDT `"2024-01"` | AVAL null, no message | AVAL null and `UserWarning: aval(): 1 value(s) of STARTDT are not a complete date, for example ['2024-01'].` |
| `confirmed_response_flag(..., source="AVALCX")` | message lists `'__row'` | `... column(s) ['AVALCX'] not found. Available: ['USUBJID', 'ADT', 'AVALC']` |

---

### TA-F13. Low. `peds.bmi_percentile_category`: a BMI of zero or below gets a class

**The issue.**

1. A BMI of 0.0 or -5.0 is a data error (a weight of 0, or a wrong derivation).
2. The docstring says that a null, NaN or infinite BMI gives null. It does not speak
   about zero or a negative value.
3. Fleet gives S001 (BMI 0.0) "Underweight" with CDC 2000 and "Severe thinness" with WHO
   2007. It gives S002 (BMI -5.0) "Underweight" with CDC and "Obesity" with WHO.
4. The cause for WHO: the z-score formula `((BMI / M) ** L - 1) / (L * S)` gives NaN for a
   negative BMI, and Polars puts NaN above each number, so the last class is taken.
5. Downstream: a data error is counted as a thin or an obese child in the table. A null
   class is the value that makes the reviewer look at the record.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

advs = pl.from_repr("""
┌─────────┬──────┬────────┬─────┐
│ USUBJID ┆ BMI  ┆ AGEMOS ┆ SEX │
│ ---     ┆ ---  ┆ ---    ┆ --- │
│ str     ┆ f64  ┆ f64    ┆ str │
╞═════════╪══════╪════════╪═════╡
│ S001    ┆ 0.0  ┆ 100.0  ┆ M   │
│ S002    ┆ -5.0 ┆ 100.0  ┆ M   │
└─────────┴──────┴────────┴─────┘
""")
out = (
    advs.adam.peds.bmi_percentile_category(
        "CDCCAT", bmi_col="BMI", age_months_col="AGEMOS", sex_col="SEX", reference="CDC2000"
    )
    .to_frame()
    .adam.peds.bmi_percentile_category(
        "WHOCAT", bmi_col="BMI", age_months_col="AGEMOS", sex_col="SEX", reference="WHO2007"
    )
    .to_frame()
)
print(out)
```

```text
┌─────────┬──────┬────────┬─────┬─────────────┬─────────────────┐
│ USUBJID ┆ BMI  ┆ AGEMOS ┆ SEX ┆ CDCCAT      ┆ WHOCAT          │
│ ---     ┆ ---  ┆ ---    ┆ --- ┆ ---         ┆ ---             │
│ str     ┆ f64  ┆ f64    ┆ str ┆ str         ┆ str             │
╞═════════╪══════╪════════╪═════╪═════════════╪═════════════════╡
│ S001    ┆ 0.0  ┆ 100.0  ┆ M   ┆ Underweight ┆ Severe thinness │
│ S002    ┆ -5.0 ┆ 100.0  ┆ M   ┆ Underweight ┆ Obesity         │
└─────────┴──────┴────────┴─────┴─────────────┴─────────────────┘
```

**Proposed solution.**

- Where: `src/fleet/adam/peds_namespace.py:417`.
- What: the BMI must be finite and above zero.

```python
# before
bmi_ok = pl.col("__bmi__").is_finite()

# after
bmi_ok = pl.col("__bmi__").is_finite() & (pl.col("__bmi__") > 0)
```

- Weakness: none for real data. The docstring sentence becomes "A null, NaN, infinite,
  zero or negative BMI ... gives null".

**Result once corrected.**

The same call. Expected output, not a run:

```text
┌─────────┬──────┬────────┬─────┬────────┬────────┐
│ USUBJID ┆ BMI  ┆ AGEMOS ┆ SEX ┆ CDCCAT ┆ WHOCAT │
│ ---     ┆ ---  ┆ ---    ┆ --- ┆ ---    ┆ ---    │
│ str     ┆ f64  ┆ f64    ┆ str ┆ str    ┆ str    │
╞═════════╪══════╪════════╪═════╪════════╪════════╡
│ S001    ┆ 0.0  ┆ 100.0  ┆ M   ┆ null   ┆ null   │
│ S002    ┆ -5.0 ┆ 100.0  ┆ M   ┆ null   ┆ null   │
└─────────┴──────┴────────┴─────┴────────┴────────┘
```

---

### TA-F14. Low. `peds.corrected_age`: the correction has no age limit

**The issue.**

1. The verb subtracts the weeks before term from the age: (age in days - 7 × (40 - GA)) /
   365.25. The formula is correct for the cited paper (American Academy of Pediatrics, Age
   terminology during the perinatal period, Pediatrics 2004;114:1362-1364).
2. S001 is 1200 days old (3.3 years) and was born at 30 weeks. Fleet gives a corrected age
   of 3.093771 years. The uncorrected age is 3.285421 years.
3. The same paper says that corrected age is for children up to 3 years of age who were
   born preterm. I state this from my knowledge of the paper. I did not read the paper
   again today (PubMed has no abstract for it), so check the sentence before you decide.
4. S002 is 30 days old and was born at 24 weeks. Fleet gives -0.224504 years. A negative
   age is correct arithmetic (the child is before the term date), but an age group
   derivation does not expect it.
5. Downstream: in a study of children up to 5 or 6 years, the older children get an age
   that is some weeks too low, and can fall in a lower age group.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)

# S001: 3.3 years old, born at 30 weeks. S002: 30 days old, born at 24 weeks.
dm = pl.from_repr("""
┌─────────┬─────────┬────────┐
│ USUBJID ┆ AGEDAYS ┆ GESTAG │
│ ---     ┆ ---     ┆ ---    │
│ str     ┆ i64     ┆ f64    │
╞═════════╪═════════╪════════╡
│ S001    ┆ 1200    ┆ 30.0   │
│ S002    ┆ 30      ┆ 24.0   │
└─────────┴─────────┴────────┘
""")
out = (
    dm.adam.peds.corrected_age("CORAGE", age_days_col="AGEDAYS", gestational_weeks_col="GESTAG")
    .to_frame()
)
print(out)
print("uncorrected age of S001 in years:", 1200 / 365.25)
```

```text
┌─────────┬─────────┬────────┬───────────┐
│ USUBJID ┆ AGEDAYS ┆ GESTAG ┆ CORAGE    │
│ ---     ┆ ---     ┆ ---    ┆ ---       │
│ str     ┆ i64     ┆ f64    ┆ f64       │
╞═════════╪═════════╪════════╪═══════════╡
│ S001    ┆ 1200    ┆ 30.0   ┆ 3.093771  │
│ S002    ┆ 30      ┆ 24.0   ┆ -0.224504 │
└─────────┴─────────┴────────┴───────────┘
uncorrected age of S001 in years: 3.2854209445585214
```

**Proposed solution.**

- Where: `src/fleet/adam/peds_namespace.py:226-274`.
- What: this is a clinical decision for Mahdi. The proposal: a new argument
  `max_age_years` with the default 3. Above it, the verb gives the age with no
  correction. `None` removes the limit. The docstring states that a negative value is
  possible before the term date.

```python
# before
premature_days = pl.when(ga >= term_weeks).then(0.0).otherwise(7 * (term_weeks - ga))

# after (max_age_years: float | None = 3 in the signature)
premature_days = pl.when(ga >= term_weeks).then(0.0).otherwise(7 * (term_weeks - ga))
if max_age_years is not None:
    too_old = pl.col(age_days_col) / 365.25 > max_age_years
    premature_days = pl.when(too_old).then(0.0).otherwise(premature_days)
```

- Weakness: the default changes the value of each preterm child above 3 years. A SAP that
  corrects up to 2 years, or with no limit, must give the argument.

**Result once corrected.**

The same call, with the default `max_age_years=3`. Expected output, not a run:

```text
┌─────────┬─────────┬────────┬───────────┐
│ USUBJID ┆ AGEDAYS ┆ GESTAG ┆ CORAGE    │
│ ---     ┆ ---     ┆ ---    ┆ ---       │
│ str     ┆ i64     ┆ f64    ┆ f64       │
╞═════════╪═════════╪════════╪═══════════╡
│ S001    ┆ 1200    ┆ 30.0   ┆ 3.285421  │
│ S002    ┆ 30      ┆ 24.0   ┆ -0.224504 │
└─────────┴─────────┴────────┴───────────┘
```

---

### TA-F15. Low. `onco.best_overall_response`: text dates give a Polars deprecation warning

**The issue.**

1. The docstring says that `date_col` is "Date or ISO text". The programmer gives ADT and
   RANDDT as text.
2. The result is correct (BOR "SD"). But Polars prints "Casting from String to Date is
   deprecated and will be removed in Polars 2.0" on each call.
3. A text date with a time (`2024-03-01T10:00`) or a partial date (`2024-03`) stops with a
   raw Polars conversion message. `confirmed_response_flag` and `filter_pd` give a Fleet
   message for the same input: "ADT must be a complete date (YYYY-MM-DD); got '2024-03'".
4. The package pins `polars<2` today (PR #185). When the pin is lifted, the verb stops
   working for text dates.
5. Downstream: no wrong value. The cost is a noisy log, and a message that a beginner in
   Polars cannot read.

**Code today.**

```python
import warnings

import polars as pl
import fleet  # noqa: F401

pl.Config.set_tbl_hide_dataframe_shape(True)
warnings.simplefilter("once")

adrs = pl.from_repr("""
┌─────────┬────────────┬───────┬────────────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ RANDDT     │
│ ---     ┆ ---        ┆ ---   ┆ ---        │
│ str     ┆ str        ┆ str   ┆ str        │
╞═════════╪════════════╪═══════╪════════════╡
│ S001    ┆ 2024-03-01 ┆ SD    ┆ 2024-01-01 │
└─────────┴────────────┴───────┴────────────┘
""")
out = (
    adrs.adam.onco.best_overall_response(
        "BOR", source="AVALC", date_col="ADT", reference_date="RANDDT", min_sd_days=42
    )
    .to_frame()
)
print(out)

# A text date with a time, or a partial date.
for bad in ("2024-03-01T10:00", "2024-03"):
    try:
        adrs.with_columns(ADT=pl.lit(bad)).adam.onco.best_overall_response(
            "BOR", source="AVALC", date_col="ADT", reference_date="RANDDT", min_sd_days=42
        ).to_frame()
    except Exception as err:
        print(type(err).__name__, ":", err)
```

```text
sys:1: DeprecationWarning: Casting from String to Date is deprecated and will be removed in Polars 2.0.
Use `str.to_date()` instead.
┌─────────┬────────────┬───────┬────────────┬─────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ RANDDT     ┆ BOR │
│ ---     ┆ ---        ┆ ---   ┆ ---        ┆ --- │
│ str     ┆ str        ┆ str   ┆ str        ┆ str │
╞═════════╪════════════╪═══════╪════════════╪═════╡
│ S001    ┆ 2024-03-01 ┆ SD    ┆ 2024-01-01 ┆ SD  │
└─────────┴────────────┴───────┴────────────┴─────┘
DerivationError : Pipeline collection failed (InvalidOperationError): conversion from `str` to `date` failed in column 'ADT' for 1 out of 1 values: ["2024-03-01T10:00"]. Verbs in the chain: best_overall_response.
DerivationError : Pipeline collection failed (InvalidOperationError): conversion from `str` to `date` failed in column 'ADT' for 1 out of 1 values: ["2024-03"]. Verbs in the chain: best_overall_response.
```

**Proposed solution.**

- Where: `src/fleet/adam/onco_namespace.py:320-324`.
- What: read the two columns with `str.to_date` when they are text, with the same message
  as `_as_date`. The verb stays lazy.

```python
# before
early = (
    pl.col(date_col).cast(pl.Date)
    < pl.col(reference_date).cast(pl.Date) + pl.duration(days=min_sd_days)
).fill_null(True)

# after
schema = self._lazy.collect_schema()

def _day(col: str) -> pl.Expr:
    if schema.get(col) == pl.String:
        return pl.col(col).str.to_date("%Y-%m-%d", strict=True)
    return pl.col(col).cast(pl.Date)

early = (_day(date_col) < _day(reference_date) + pl.duration(days=min_sd_days)).fill_null(True)
```

- Weakness: `strict=True` still gives a Polars message for a bad text, inside the Fleet
  pipeline error. For the Fleet message of `_as_date`, the verb must collect the two
  columns first, as `confirmed_response_flag` does.

**Result once corrected.**

The same call. Expected output, not a run: the same frame, with no warning.

```text
┌─────────┬────────────┬───────┬────────────┬─────┐
│ USUBJID ┆ ADT        ┆ AVALC ┆ RANDDT     ┆ BOR │
│ ---     ┆ ---        ┆ ---   ┆ ---        ┆ --- │
│ str     ┆ str        ┆ str   ┆ str        ┆ str │
╞═════════╪════════════╪═══════╪════════════╪═════╡
│ S001    ┆ 2024-03-01 ┆ SD    ┆ 2024-01-01 ┆ SD  │
└─────────┴────────────┴───────┴────────────┴─────┘
```

---

### TA-F16. Low. 20 verbs: no `References:` section in the docstring

**The issue.**

1. The hard rule in `AGENTS.md` says: a clinical verb "must cite the rule under
   `References:`". ADR-0009 says: "The citation is what a QC programmer checks against the
   SAP."
2. Of the 48 verbs in the eight namespaces, 20 have no `References:` section.
3. ADR-0009 applies the bar to new verbs only, and it lists eight grandfathered verbs.
   Six of the 20 are in that list. The other 14 are not in the list.
4. Seven of the 14 encode a rule that a programmer can get wrong. They are the important
   sub-cases:
   - `pk.blq_impute`: the BLQ substitution methods (LLOQ / 2, 0, LLOQ, missing).
   - `pk.amt` and `pk.cmt`: the NONMEM rule that EVID 1 and 4 are dose records.
   - `pk.avalcat`: the BLQ rule of ADR-0015 and the rounding of the text.
   - `pk.blqfn`: the same BLQ rule as `blq_flag`, which has a reference.
   - `pk.mrrlt`: MRRLT = max(ARRLT, 0), from the admiral ADPC template.
   - `tte.aval`: AVAL = ADT - STARTDT + 1 and the 30.4375 and 365.25 day units. The text
     names admiral `derive_vars_duration`, but not under `References:`.
5. Downstream: no wrong value. A QC programmer has no source to check these verbs against,
   and `fleet docs` shows no reference for them.

**Code today.**

```python
import polars as pl
import fleet  # noqa: F401

frame = pl.DataFrame({"USUBJID": ["S001"]})
namespaces = {
    "onco": frame.adam.onco,
    "tte": frame.adam.tte,
    "pk": frame.adam.pk,
    "vaccine": frame.adam.vaccine,
    "peds": frame.adam.peds,
    "neuro": frame.adam.neuro,
    "ophtha": frame.adam.ophtha,
    "metabolic": frame.adam.metabolic,
}
for name, ns in namespaces.items():
    own = [v for v in vars(type(ns)) if not v.startswith("_") and callable(getattr(ns, v))]
    missing = [v for v in own if "References:" not in (getattr(ns, v).__doc__ or "")]
    print(f"{name:10s} {len(own):2d} verbs, no References: {', '.join(missing) or 'none'}")
```

```text
onco        5 verbs, no References: tumor_response_flag
tte         3 verbs, no References: aval, km_data
pk         14 verbs, no References: blq_impute, nominal_time, predose_flag, dose_normalized, evid, mrrlt, blqfn, log_conc, amt, cmt, avalcat, anl_flag
vaccine     5 verbs, no References: none
peds        6 verbs, no References: age_days
neuro       5 verbs, no References: panss_total
ophtha      5 verbs, no References: bcva_criterion
metabolic   5 verbs, no References: waist_hip_ratio, waist_height_ratio
```

**Proposed solution.**

- Where: the docstrings of the 20 verbs in `pk_namespace.py`, `tte_namespace.py`,
  `onco_namespace.py`, `peds_namespace.py`, `neuro_namespace.py`, `ophtha_namespace.py`
  and `metabolic_namespace.py`.
- What: add a `References:` section. For a grandfathered verb, the text of
  `seroresponse_flag` is the model: "No standard fixes the rule; the caller supplies the
  threshold (ADR-0009 keeps the verb as grandfathered)."

```python
# pk_namespace.py blq_impute, added at the end of the docstring
#         References:
#             ADR-0015: a record is BLQ on a number below the LLOQ, or on no number and a
#             BLQ text. No CDISC standard fixes the substitution; LLOQ/2 and 0 are analysis
#             conventions (ADaMIG-NCA 1.0 leaves the rule to the SAP). Check the SAP.

# pk_namespace.py amt and cmt
#         References:
#             NONMEM users guide: EVID 1 is a dose record and EVID 4 is a reset and dose
#             record; AMT is given on dose records only.

# tte_namespace.py aval
#         References:
#             admiral ``derive_vars_duration`` (pharmaverse): ``add_one = TRUE`` adds one
#             day to a duration of zero or more; one month = 30.4375 days, one year =
#             365.25 days. ADR-0043.
```

- Then consider the test that ADR-0009 deferred: a unit test that fails when a verb has no
  `References:` section.
- Weakness: a reference that nobody checks is worse than no reference. Each new text must
  be read against its source, as this QC did for the existing ones (two were wrong, see
  TA-F07 and TA-F10).

**Result once corrected.**

The same script. Expected output, not a run:

```text
onco        5 verbs, no References: none
tte         3 verbs, no References: none
pk         14 verbs, no References: none
vaccine     5 verbs, no References: none
peds        6 verbs, no References: none
neuro       5 verbs, no References: none
ophtha      5 verbs, no References: none
metabolic   5 verbs, no References: none
```

All 20 sub-cases, and one more row:

| Verb | Today | Once corrected (text of the reference) |
| --- | --- | --- |
| `pk.blq_impute` | no section | ADR-0015; the substitution is an analysis convention, check the SAP |
| `pk.blqfn` | no section | The same as `blq_flag`: SDTMIG 3.4 PC, ADaM popPK 1.0 BLQFL, ADR-0015 |
| `pk.avalcat` | no section | ADR-0015 (BLQ rule, source text kept); rounding as SAS `ROUND`, ADR-0025 |
| `pk.amt` | no section | NONMEM users guide: AMT on EVID 1 and 4 |
| `pk.cmt` | no section | NONMEM users guide: CMT by EVID; the compartment numbers come from the model |
| `pk.mrrlt` | no section | admiral ADPC template: MRRLT = max(ARRLT, 0) |
| `tte.aval` | text names admiral, no section | admiral `derive_vars_duration`, ADR-0043 |
| `tte.km_data` | no section | CNSR = 0 is the event (ADaM BDS-TTE v1.0); no estimate is computed |
| `pk.log_conc` | no section | Convention: the log of zero or a negative value is missing, as SAS `LOG` |
| `pk.predose_flag` | no section | No standard fixes the window; the caller supplies it; check the SAP |
| `pk.dose_normalized` | no section | Convention: concentration / dose; a dose of 0 gives missing |
| `pk.nominal_time` | no section | Unit conversion only (chain verb by ADR-0009); say so |
| `pk.evid` | no section | NONMEM users guide: EVID 0 is an observation |
| `pk.anl_flag` | no section | ADaMIG v1.3 ANLzzFL; the rule comes from the SAP |
| `onco.tumor_response_flag` | no section, grandfathered | RECIST 1.1: CR and PR are the objective responses; the caller supplies the list |
| `peds.age_days` | no section, grandfathered | One date difference (ADR-0009 grandfathered) |
| `neuro.panss_total` | no section, grandfathered | Kay SR et al. Schizophr Bull. 1987;13:261-276: total = positive + negative + general |
| `ophtha.bcva_criterion` | no section, grandfathered | The caller supplies the threshold (ADR-0009 grandfathered) |
| `metabolic.waist_hip_ratio` | no section, grandfathered | admiralmetabolic `derive_param_waisthip` |
| `metabolic.waist_height_ratio` | no section, grandfathered | admiralmetabolic `derive_param_waisthgt` |
| `peds.age_months` | has a section | See TA-F03: the text must follow the rule that is chosen |

The last row is not one of the 20. It is in the table because its text changes with TA-F03.
The references in the right column are proposals. The Kay 1987 citation and the SAS `LOG`
sentence are from my knowledge and were not checked against the source today.

## Part 6. Tables, listings and graphs (TLG)


Scope: `src/fleet/tlg/` at commit f9d546a, branch perf/207-flag-ranked-sort. Method: small ADaM inputs, the user-facing API, and an independent result (by hand, plain Polars, and R with {cards} 0.8.0 and base R `quantile(type = 2)`).

Each "Code today" block was run as it is printed. The text block below it is the real output. Each "Result once corrected" block is the expected output, not a run, unless the text says "I ran".

No blocker was found: on clean data, each number of each template was equal to the independent result. The findings below are cases where a table loses a record, hides a denominator, or does not follow an ADR, most severe first.

### TLG-F01. High. `every summary template`: an analysis record with a null arm is left out of every column, with no message

**The issue.**

1. The programmer writes an AE table by `TRTA`. One ADAE record of a subject in the population has a null `TRTA` (an event in a washout period of a crossover, or an event before the first dose).
2. Fleet counts the record in no arm column. It also leaves the record out of the `Total` pool. Fleet gives no warning and no log note.
3. This is wrong for a QC programmer. ADR-0038 says that a null arm on ADSL is left out "with one `UserWarning`", because a missing value must not be dropped without a sign. SAS PROC FREQ prints "Frequency Missing = 1" in the same case. Fleet gives the warning for ADSL only, not for the analysis dataset.
4. Downstream: the "Total" column of a CSR table is low by one subject, and the log of the run is clean. When the full `TRTA` column is null (a wrong merge), the table shows 0 in every cell and the log is still clean. I ran this case also.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AESocPtSpec, GroupPool
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ B      │
│ S04     ┆ B      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      ┆ ---      │
│ str     ┆ str  ┆ str      ┆ str      │
╞═════════╪══════╪══════════╪══════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE │
│ S02     ┆ null ┆ NERVOUS  ┆ HEADACHE │
│ S03     ┆ B    ┆ NERVOUS  ┆ HEADACHE │
└─────────┴──────┴──────────┴──────────┘
""")
spec = AESocPtSpec(adsl_group_col="TRT01A", pools=[GroupPool(label="Total", arms="*")])
ard = adae.tlg.ae.t_soc_pt(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=2) | B (N=2) | Total (N=4)
NERVOUS | 1 (50.0%) | 1 (50.0%) | 2 (50.0%)
  HEADACHE | 1 (50.0%) | 1 (50.0%) | 2 (50.0%)
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1586`, in `summarize_ard`, after `restrict_to_population` and before `resolve_arms`. The lab abnormality table has its own loop, so add the same call in `src/fleet/tlg/lb_namespace.py` before `resolve_arms` in `t_abnormal`.

```python
# before
data_arms = set(df[group_col].drop_nulls().unique().to_list())

# after
no_arm = df.filter(pl.col(group_col).is_null())
if no_arm.height:
    ids = no_arm["USUBJID"].unique(maintain_order=True)
    warnings.warn(
        f"{group_col} is null for {no_arm.height} record(s) of {ids.len()} subject(s) in the "
        f"analysis dataset; they are in no column: {ids.head(5).to_list()}.",
        UserWarning,
        stacklevel=3,
    )
data_arms = set(df[group_col].drop_nulls().unique().to_list())
```

Weakness: a study that keeps pre-treatment events with a null `TRTA` gets the warning on each run until it sets a dataset filter such as `TRTEMFL = 'Y'`.

**Result once corrected.** Expected, not run. The cells do not change. The run gives one warning:

```text
UserWarning: TRTA is null for 1 record(s) of 1 subject(s) in the analysis dataset; they are in no column: ['S02'].
row | A (N=2) | B (N=2) | Total (N=4)
NERVOUS | 1 (50.0%) | 1 (50.0%) | 2 (50.0%)
  HEADACHE | 1 (50.0%) | 1 (50.0%) | 2 (50.0%)
```

Independent calculation: ADAE holds HEADACHE for 3 subjects (S01, S02, S03). The table shows 2. The warning accounts for the third subject.

### TLG-F02. Medium. `dtht01 / df.tlg.ds.t_deaths`: the cause-of-death percentages use a denominator that the table does not show

**The issue.**

1. The programmer writes `adsl.tlg.ds.t_deaths()` and renders the table.
2. The column header shows the population N (`A (N=4)`). The first row uses this N: 1 death of 4 subjects is 25.0%. The cause rows use a different denominator, the number of deaths in the arm: `ADVERSE EVENT 1 (100.0%)`.
3. The table does not show the second denominator. The ARD has no row for it: Fleet removes the N rows of the cause block (`ds_namespace.py:281`). ADR-0039 says that a cell with its own denominator prints `n/N (%)`, as the LBT04 cells do. The deaths table does not follow this rule.
4. Downstream: a reviewer reads `1 (100.0%)` below `N=4`. A QC programmer who computes 1/4 = 25.0% gets a PROC COMPARE difference and cannot find the Fleet denominator in the ARD.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┬───────┬─────────────────────┐
│ USUBJID ┆ TRT01A ┆ DTHFL ┆ DTHCAT              │
│ ---     ┆ ---    ┆ ---   ┆ ---                 │
│ str     ┆ str    ┆ str   ┆ str                 │
╞═════════╪════════╪═══════╪═════════════════════╡
│ S01     ┆ A      ┆ Y     ┆ ADVERSE EVENT       │
│ S02     ┆ A      ┆ null  ┆ null                │
│ S03     ┆ A      ┆ null  ┆ null                │
│ S04     ┆ A      ┆ null  ┆ null                │
│ S05     ┆ B      ┆ Y     ┆ ADVERSE EVENT       │
│ S06     ┆ B      ┆ Y     ┆ PROGRESSIVE DISEASE │
│ S07     ┆ B      ┆ null  ┆ null                │
│ S08     ┆ B      ┆ null  ┆ null                │
└─────────┴────────┴───────┴─────────────────────┘
""")
ard = adsl.tlg.ds.t_deaths()

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
print(ard.filter(pl.col("variable") == "DTHCAT").select("group1_level", "variable_level", "stat_name", "stat"))
```

```text
row | A (N=4) | B (N=4)
Total Number of Deaths | 1 (25.0%) | 2 (50.0%)
ADVERSE EVENT | 1 (100.0%) | 1 (50.0%)
PROGRESSIVE DISEASE | 0 | 1 (50.0%)
shape: (8, 4)
┌──────────────┬─────────────────────┬───────────┬───────┐
│ group1_level ┆ variable_level      ┆ stat_name ┆ stat  │
│ ---          ┆ ---                 ┆ ---       ┆ ---   │
│ str          ┆ str                 ┆ str       ┆ f64   │
╞══════════════╪═════════════════════╪═══════════╪═══════╡
│ A            ┆ ADVERSE EVENT       ┆ n         ┆ 1.0   │
│ A            ┆ ADVERSE EVENT       ┆ pct       ┆ 100.0 │
│ A            ┆ PROGRESSIVE DISEASE ┆ n         ┆ 0.0   │
│ A            ┆ PROGRESSIVE DISEASE ┆ pct       ┆ 0.0   │
│ B            ┆ ADVERSE EVENT       ┆ n         ┆ 1.0   │
│ B            ┆ ADVERSE EVENT       ┆ pct       ┆ 50.0  │
│ B            ┆ PROGRESSIVE DISEASE ┆ n         ┆ 1.0   │
│ B            ┆ PROGRESSIVE DISEASE ┆ pct       ┆ 50.0  │
└──────────────┴─────────────────────┴───────────┴───────┘
```

**Proposed solution.** Location: `src/fleet/tlg/ds_namespace.py:279-282`, in `t_deaths`. Keep the deaths denominator as a per-cell `N` row for each cause level. The renderer then prints the ADR-0039 form `n/N (%)` with no other change (`render/_models.py:307`).

```python
# before
causes = causes.filter(~((pl.col("variable") == "") & (pl.col("stat_name") == "N")))
return pl.concat([total, causes], how="vertical_relaxed")

# after
is_big_n = (pl.col("variable") == "") & (pl.col("stat_name") == "N")
deaths_n = causes.filter(is_big_n).select("group1_level", pl.col("stat").alias("__deaths"))
levels = causes.filter(~is_big_n & (pl.col("stat_name") == "n"))
per_cell_n = levels.join(deaths_n, on="group1_level").with_columns(
    stat_name=pl.lit("N"), stat_label=pl.lit("N deaths"), stat=pl.col("__deaths"), fmt_fn=pl.lit("xx")
).drop("__deaths")
causes = format_ard(pl.concat([causes.filter(~is_big_n), per_cell_n], how="vertical_relaxed"))
return pl.concat([total, causes], how="vertical_relaxed")
```

Weakness: the golden ARD of `dtht01` gets one more row for each arm and cause, and the rendered cause cells change from `n (%)` to `n/N (%)`.

**Result once corrected.** Expected, not run:

```text
row | A (N=4) | B (N=4)
Total Number of Deaths | 1 (25.0%) | 2 (50.0%)
ADVERSE EVENT | 1/1 (100.0%) | 1/2 (50.0%)
PROGRESSIVE DISEASE | 0/1 | 1/2 (50.0%)
```

Independent calculation: arm A has 1 death (S01, adverse event), so 1/1. Arm B has 2 deaths (S05 adverse event, S06 progressive disease), so 1/2 = 50.0% for each cause.

### TLG-F03. Medium. `TLGBuilder.template`: a template id of another namespace is accepted, and a different table is made

**The issue.**

1. The programmer wants the demographics table and writes `adsl.tlg.ds.template("dmt01").to_ard()`. The id `dmt01` belongs to `df.tlg.dm`, not to `df.tlg.ds`.
2. Fleet gives no error. It makes the disposition table (`dst01`): the ARD context is `t_ds_disposition`. The spec from `.to_spec()` is a `DSDispositionSpec` that carries `template: dmt01`.
3. The builder docstring says that an id of a different namespace raises `SchemaError`. The check compares only the method name. Nine namespaces have a method `t_summary`, so the check passes for `dmt01`, `dst01`, `cmt01a`, `mht01`, `ext01`, `vst01`, `lbt01` and `egt01` on any of them (I also ran `mht01` on `df.tlg.ae`: it gives the AE summary). The id `lbt02` (method `t_chg`) on `df.tlg.ae` raises correctly; I ran this also.
4. Downstream: the output file is named after the wrong template. When the spec is saved with `to_yaml()`, `load_spec` reads `template: dmt01` and applies the demographics spec class to disposition fields.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

adsl = pl.from_repr("""\
┌─────────┬────────┬─────┬─────┬──────────────┬───────────────┐
│ USUBJID ┆ TRT01A ┆ SEX ┆ AGE ┆ EOSSTT       ┆ DCSREAS       │
│ ---     ┆ ---    ┆ --- ┆ --- ┆ ---          ┆ ---           │
│ str     ┆ str    ┆ str ┆ i64 ┆ str          ┆ str           │
╞═════════╪════════╪═════╪═════╪══════════════╪═══════════════╡
│ S01     ┆ A      ┆ F   ┆ 34  ┆ COMPLETED    ┆ null          │
│ S02     ┆ A      ┆ M   ┆ 51  ┆ DISCONTINUED ┆ ADVERSE EVENT │
│ S03     ┆ B      ┆ F   ┆ 47  ┆ COMPLETED    ┆ null          │
└─────────┴────────┴─────┴─────┴──────────────┴───────────────┘
""")
builder = adsl.tlg.ds.template("dmt01")  # dmt01 is the demographics table of df.tlg.dm
ard = builder.to_ard()
spec = builder.to_spec()
print(type(spec).__name__, "| template:", spec.template, "| context:", ard["context"].unique().to_list())
print("row variables:", ard["variable"].unique(maintain_order=True).to_list())
```

```text
DSDispositionSpec | template: dmt01 | context: ['t_ds_disposition']
row variables: ['', 'EOSSTT', 'DCSREAS']
```

**Proposed solution.** Location: `src/fleet/tlg/_builder.py:331-336`, in `TLGBuilder.template`. Compare the namespace of the template with the namespace of the builder.

```python
# before
spec_classes = getattr(self._namespace_cls, "_builder_specs", {})
if meta.method not in spec_classes:
    raise SchemaError(...)

# after
from ._runner import NAMESPACE_CLASSES

spec_classes = getattr(self._namespace_cls, "_builder_specs", {})
owner = NAMESPACE_CLASSES.get(meta.namespace)
if owner is not self._namespace_cls or meta.method not in spec_classes:
    raise SchemaError(...)
```

Weakness: the import must stay inside the function, because `_runner` imports the namespace modules and these import `_builder`.

**Result once corrected.** Expected, not run:

```text
SchemaError: Template 'dmt01' (dm.t_summary) does not belong to this namespace (t_ds_disposition).
```

Independent check: the catalogue (`adsl.tlg.catalog()`) lists `dmt01` with namespace `dm` and `dst01` with namespace `ds`.

### TLG-F04. Medium. `label_col (vst01, lbt01, lbt02, egt01, egt03, ext01)`: two parameter codes with one label are merged, and the rendered table shows only the last one

**The issue.**

1. The programmer sets `label_col="PARAM"` so that the stub shows the parameter name. In the data, two `PARAMCD` values have the same `PARAM` text (here `DIABP` and `SYSBP` with "Blood Pressure (mmHg)"; a truncated or badly derived label gives the same case).
2. Fleet replaces the code by the label in the ARD. The ARD then has two rows with the same key and different values (mean 85.0 and mean 130.0). The renderer keeps one value for each key: the table shows one block with mean 130.0. The diastolic block is lost. Fleet gives no error.
3. Fleet already refuses the opposite case (one code with two labels) in `_apply_label_col`, with the reason "ADaM maps one PARAMCD to one PARAM". The same ADaM rule applies in this direction.
4. Downstream: a parameter is absent from the rendered table and the ARD has duplicate keys, so a PROC COMPARE with an ID statement on the ARD stops.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import Statistic, VSSummarySpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
└─────────┴────────┘
""")
advs = pl.from_repr("""\
┌─────────┬──────┬─────────┬───────────────────────┬────────┬───────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ PARAM                 ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---  ┆ ---     ┆ ---                   ┆ ---    ┆ ---   │
│ str     ┆ str  ┆ str     ┆ str                   ┆ str    ┆ f64   │
╞═════════╪══════╪═════════╪═══════════════════════╪════════╪═══════╡
│ S01     ┆ A    ┆ DIABP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 80.0  │
│ S02     ┆ A    ┆ DIABP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 90.0  │
│ S01     ┆ A    ┆ SYSBP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 120.0 │
│ S02     ┆ A    ┆ SYSBP   ┆ Blood Pressure (mmHg) ┆ Week 2 ┆ 140.0 │
└─────────┴──────┴─────────┴───────────────────────┴────────┴───────┘
""")
spec = VSSummarySpec(
    adsl_group_col="TRT01A", label_col="PARAM", statistics=[Statistic.N_SUBJECTS, Statistic.MEAN]
)
ard = advs.tlg.vs.t_summary(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
print(ard.filter(pl.col("stat_name") == "mean").select("group2_level", "variable_level", "stat_name", "stat"))
```

```text
row | A (N=2)
Blood Pressure (mmHg) | 
  Week 2 | 
    n | 2
    Mean | 130.0
shape: (2, 4)
┌───────────────────────┬────────────────┬───────────┬───────┐
│ group2_level          ┆ variable_level ┆ stat_name ┆ stat  │
│ ---                   ┆ ---            ┆ ---       ┆ ---   │
│ str                   ┆ str            ┆ str       ┆ f64   │
╞═══════════════════════╪════════════════╪═══════════╪═══════╡
│ Blood Pressure (mmHg) ┆ Week 2         ┆ mean      ┆ 85.0  │
│ Blood Pressure (mmHg) ┆ Week 2         ┆ mean      ┆ 130.0 │
└───────────────────────┴────────────────┴───────────┴───────┘
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1948`, in `_apply_label_col`, after the existing check on conflicts.

```python
# after the existing "conflicts" block
shared = (
    pairs.group_by(label_col, maintain_order=True)
    .agg(pl.col(field))
    .filter(pl.col(field).list.len() > 1)
)
if shared.height:
    label, codes = shared.row(0)
    raise SchemaError(
        f"{label_col} {label!r} is the label of {len(codes)} {field} values: "
        f"{[level_text(c) for c in codes]}. Their rows would merge in the table: "
        f"give each {field} its own {label_col}, or remove label_col."
    )
```

Weakness: a study that has such labels on purpose must correct `PARAM` before the table runs.

**Result once corrected.** Expected, not run:

```text
SchemaError: PARAM 'Blood Pressure (mmHg)' is the label of 2 PARAMCD values: ['DIABP', 'SYSBP']. Their rows would merge in the table: give each PARAMCD its own PARAM, or remove label_col.
```

Independent calculation (the same call without `label_col`, run): DIABP Week 2 has n = 2 and mean (80 + 90) / 2 = 85.0. SYSBP Week 2 has n = 2 and mean (120 + 140) / 2 = 130.0.

### TLG-F05. Medium. `statistics n_pct with continuous statistics`: the percentage divides the number of values by N, and can be more than 100

**The issue.**

1. The programmer adds `n_pct` to a continuous table to show how many subjects have a value (here an ECG table with replicate records: 3 records for S01, 2 for S02, and N = 4).
2. On a table with continuous statistics, `n` is the number of non-missing values (ADR-0016, PROC MEANS N). This is correct: n = 5. But Fleet computes `pct` from the same n: 5 / 4 = 125.0%.
3. A percentage is a count of subjects divided by the population N in every other Fleet table. Two subjects of four have a value, so the percentage is 50.0%. ADR-0016 names "a percentage could pass 100" as a wrong number with no message.
4. Downstream: `n (%)` shows `5 (125.0%)` in the CSR table. With one record for each subject the cell is correct, so the fault shows only on data with replicates or unscheduled records.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import EGSummarySpec, Statistic
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
│ S04     ┆ A      │
└─────────┴────────┘
""")
adeg = pl.from_repr("""\
┌─────────┬──────┬─────────┬────────┬───────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---  ┆ ---     ┆ ---    ┆ ---   │
│ str     ┆ str  ┆ str     ┆ str    ┆ f64   │
╞═════════╪══════╪═════════╪════════╪═══════╡
│ S01     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 410.0 │
│ S01     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 414.0 │
│ S01     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 418.0 │
│ S02     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 430.0 │
│ S02     ┆ A    ┆ QTCF    ┆ Week 2 ┆ 434.0 │
└─────────┴──────┴─────────┴────────┴───────┘
""")
spec = EGSummarySpec(
    adsl_group_col="TRT01A",
    statistics=[Statistic.N_SUBJECTS, Statistic.N_PCT, Statistic.MEAN],
)
ard = adeg.tlg.eg.t_summary(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=4)
QTCF | 
  Week 2 | 
    n (%) | 5 (125.0%)
    Mean | 421.2
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1547`, in `summarize_ard`, next to the other statistic checks. Stop when `n_pct` is asked together with continuous statistics.

```python
# after (new check)
if cont_requested and Statistic.N_PCT in stats:
    raise SchemaError(
        "n_pct does not apply to a table with continuous statistics: there n is the "
        "count of non-missing values (PROC MEANS N), not a count of subjects. Remove "
        "n_pct, or make a count table of the subjects with a value."
    )
```

Weakness: a spec that uses `n_pct` on a continuous table with one record for each subject stops also, although its numbers were correct.

**Result once corrected.** Expected, not run:

```text
SchemaError: n_pct does not apply to a table with continuous statistics: there n is the count of non-missing values (PROC MEANS N), not a count of subjects. Remove n_pct, or make a count table of the subjects with a value.
```

Independent calculation (plain Polars, run): arm A has 2 subjects with a value, 5 values, mean 421.2. The subject percentage is 2 / 4 = 50.0%.

### TLG-F06. Medium. `lbt03 / df.tlg.lb.t_shift`: a subject with no baseline range indicator is left out, with no row and no message

**The issue.**

1. The programmer writes the shift table. Subject S03 has a post-baseline result (`ANRIND = HIGH`) and no baseline (`BNRIND` is null).
2. Fleet drops S03. The `ALT` row shows 2 subjects. The table has no "Missing" baseline row, and Fleet gives no warning.
3. ADR-0038 has the title "A missing value is counted, not dropped": a null category gets a "Missing" row so that the rows add up. The shift table sets `missing` as a field that it does not use, and filters `BNRIND` nulls in `lb_namespace.py:447`. A common shift shell has a "Missing" baseline category for this reason.
4. Downstream: the reader cannot see that a subject with a high post-baseline value is not in the table. The shift counts do not add up to the number of subjects with a post-baseline result.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import LBShiftSpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
└─────────┴────────┘
""")
adlb = pl.from_repr("""\
┌─────────┬──────┬─────────┬──────────┬───────┬─────────┬────────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT   ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---      ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str      ┆ str   ┆ str     ┆ str    ┆ str    │
╞═════════╪══════╪═════════╪══════════╪═══════╪═════════╪════════╪════════╡
│ S01     ┆ A    ┆ ALT     ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S01     ┆ A    ┆ ALT     ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
│ S02     ┆ A    ┆ ALT     ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S02     ┆ A    ┆ ALT     ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ NORMAL │
│ S03     ┆ A    ┆ ALT     ┆ Week 2   ┆ null  ┆ Y       ┆ null   ┆ HIGH   │
└─────────┴──────┴─────────┴──────────┴───────┴─────────┴────────┴────────┘
""")
ard = adlb.tlg.lb.t_shift(adsl=adsl, spec=LBShiftSpec(adsl_group_col="TRT01A"))

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=3)
ALT | 2
  NORMAL to HIGH | 1
  NORMAL to NORMAL | 1
```

**Proposed solution.** Location: `src/fleet/tlg/lb_namespace.py:447`, in `t_shift`.

```python
# before
shift = worst.filter(pl.col("BNRIND").is_not_null()).with_columns(
    (pl.col("BNRIND").cast(pl.Utf8) + " to " + pl.col("ANRIND").cast(pl.Utf8)).alias("SHIFT")
)

# after
shift = worst.with_columns(
    (
        pl.col("BNRIND").cast(pl.Utf8).fill_null(MISSING_LABEL)
        + " to "
        + pl.col("ANRIND").cast(pl.Utf8)
    ).alias("SHIFT")
)
```

`MISSING_LABEL` is in `_specs.py:326`. Weakness: the golden ARD of `lbt03` changes for data with a null `BNRIND`, and a SAP that excludes these subjects must now set a dataset filter (`BNRIND` is not null).

**Result once corrected.** Expected, not run:

```text
row | A (N=3)
ALT | 3
  Missing to HIGH | 1
  NORMAL to HIGH | 1
  NORMAL to NORMAL | 1
```

Independent calculation: three subjects have a post-baseline ALT record. Worst post-baseline: S01 HIGH (baseline NORMAL), S02 NORMAL (baseline NORMAL), S03 HIGH (no baseline). 1 + 1 + 1 = 3.

### TLG-F07. Medium. `listings, Column.format`: a number in a listing rounds by the Python rule, not half away from zero

**The issue.**

1. The programmer prints a numeric listing column with two decimals: `Column(field="AVAL", format="{:.2f}")`.
2. Fleet prints 0.125 as `0.12` and 2.675 as `2.67`. The same values in a table (`apply_fmt_fn`, pattern `xx.xx`) print `0.13` and `2.68`.
3. ADR-0037 says: "We decided to round half away from zero as the only rule", because a SAS QC program fails PROC COMPARE on the tie cells. The listing path (`_ard.py:1818`) uses the Python `format`, the rule that ADR-0037 replaced. The SAS format `8.2` prints 0.13 and 2.68.
4. Downstream: a listing value and the table value of the same record differ in the last digit, and a SAS QC listing differs from the Fleet listing on each tie.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AEListingSpec, Column, apply_fmt_fn

adlb = pl.from_repr("""\
┌─────────┬──────┬─────────┬───────┐
│ USUBJID ┆ TRTA ┆ AEDECOD ┆ AVAL  │
│ ---     ┆ ---  ┆ ---     ┆ ---   │
│ str     ┆ str  ┆ str     ┆ f64   │
╞═════════╪══════╪═════════╪═══════╡
│ S01     ┆ A    ┆ X       ┆ 0.125 │
│ S02     ┆ A    ┆ X       ┆ 2.675 │
│ S03     ┆ A    ┆ X       ┆ 2.5   │
└─────────┴──────┴─────────┴───────┘
""")
spec = AEListingSpec(
    columns=[
        Column(field="USUBJID"),
        Column(field="AVAL", label="xx.xx", format="{:.2f}"),
    ],
    sort_by=["USUBJID"],
)
print(adlb.tlg.ae.l_listing(spec=spec))
print("table rule:", [apply_fmt_fn(v, "xx.xx") for v in adlb["AVAL"]])
```

```text
shape: (3, 2)
┌─────────┬───────┐
│ USUBJID ┆ xx.xx │
│ ---     ┆ ---   │
│ str     ┆ str   │
╞═════════╪═══════╡
│ S01     ┆ 0.12  │
│ S02     ┆ 2.67  │
│ S03     ┆ 2.50  │
└─────────┴───────┘
table rule: ['0.13', '2.68', '2.50']
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1804-1823`, in `_format_listing_column`. Send a fixed-decimal format through the ADR-0037 function.

```python
# before
out.append(value.strftime(fmt) if temporal else fmt.format(value))

# after
fixed = re.fullmatch(r"\{:\.(\d+)f\}", fmt)
if fixed and isinstance(value, (int, float)):
    out.append(_round_half_away(float(value), int(fixed.group(1))))
else:
    out.append(value.strftime(fmt) if temporal else fmt.format(value))
```

Weakness: only the plain form `{:.Nf}` gets the SAS rule. A format with a width or a sign (`{:8.2f}`, `{:+.1f}`) keeps the Python rule until it is handled also.

**Result once corrected.** Expected, not run:

```text
┌─────────┬───────┐
│ USUBJID ┆ xx.xx │
╞═════════╪═══════╡
│ S01     ┆ 0.13  │
│ S02     ┆ 2.68  │
│ S03     ┆ 2.50  │
└─────────┴───────┘
```

Independent calculation: 0.125 and 2.675 are ties at two decimals. Half away from zero gives 0.13 and 2.68, the values that `apply_fmt_fn` prints today for the tables.

### TLG-F08. Medium (ADR question). `adsl_group_col (event and findings templates)`: a subject counted in an arm that is not its ADSL arm gives n larger than N, with no message

**The issue.**

1. The programmer makes an AE table by `TRTA`, with the big N from ADSL by `TRT01A` (`adsl_group_col="TRT01A"`). Subject S03 has `TRT01A = B` on ADSL and `TRTA = A` on ADAE (a data error in a parallel study, or a real second period in a crossover).
2. Fleet counts S03 in the numerator of arm A. The N of arm A comes from ADSL and does not include S03. The cell is `3 (150.0%)`. Fleet gives no warning.
3. ADR-0046 accepts this for a crossover: "In a crossover the N is then the period 1 count. The SAP must support it". The ADR does not cover the parallel study, where the same result is a data error. ADR-0016 treats "a percentage could pass 100" as a wrong number with no message. The two ADRs do not agree for this case, so I mark it as an ADR question.
4. Downstream: when n stays below N the percentage looks valid and is wrong. The fault shows only when a cell passes 100%.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AEOverviewSpec, OverallStat
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ B      │
│ S04     ┆ B      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ str  ┆ str      │
╞═════════╪══════╪══════════╡
│ S01     ┆ A    ┆ HEADACHE │
│ S02     ┆ A    ┆ HEADACHE │
│ S03     ┆ A    ┆ HEADACHE │
└─────────┴──────┴──────────┘
""")
spec = AEOverviewSpec(
    adsl_group_col="TRT01A",
    header_rows=[OverallStat(label="Subjects with at least one adverse event")],
    required_columns=["USUBJID", "TRTA"],
)
ard = adae.tlg.ae.t_overview(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=2) | B (N=2)
Subjects with at least one adverse event | 3 (150.0%) | 0
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1586-1597`, in `summarize_ard`, after `resolve_arms`. Compare the arm of each analysis record with the ADSL arm of its subject and give one warning.

```python
# after resolve_arms(...)
if adsl is not None:
    adsl_arm = adsl.select("USUBJID", pl.col(adsl_group_col or group_col).cast(pl.Utf8).alias("__adsl_arm"))
    moved = (
        df.select("USUBJID", group_col).unique()
        .join(adsl_arm, on="USUBJID", how="left")
        .filter(pl.col(group_col) != pl.col("__adsl_arm"))
    )
    if moved.height:
        ids = moved["USUBJID"].unique(maintain_order=True)
        warnings.warn(
            f"{ids.len()} subject(s) count in a {group_col} arm that is not their ADSL arm: "
            f"{ids.head(5).to_list()}. n can be larger than N in that arm.",
            UserWarning,
            stacklevel=2,
        )
```

Weakness: each crossover table gives this warning, although the SAP accepts the period 1 N.

**Result once corrected.** Expected, not run. The cells do not change. The run gives one warning:

```text
UserWarning: 1 subject(s) count in a TRTA arm that is not their ADSL arm: ['S03']. n can be larger than N in that arm.
row | A (N=2) | B (N=2)
Subjects with at least one adverse event | 3 (150.0%) | 0
```

Independent calculation: ADSL has S01 and S02 in arm A (N = 2). ADAE has events with `TRTA = A` for S01, S02 and S03 (n = 3). 3 / 2 = 150.0%.

### TLG-F09. Low. `aet03, aet04, aet05 (worst-case tables)`: the intensity rows sort as text, not in the order that the spec gives

**The issue.**

1. The programmer gives the study terms in clinical order: `severity_order=["Mild", "Moderate", "Severe", "Life-threatening"]`.
2. Fleet uses this order to find the worst record of each subject. The counts are correct. But the rows print as text: `Life-threatening` is above `Mild`.
3. ADR-0049 has the title "A table orders its rows and columns as the shell". It lets a field sort as text only when no order is known. Here the spec holds the order. With the default terms (MILD, MODERATE, SEVERE, grades 1 to 5, N and Y) the text order is equal to the clinical order, so the fault shows only with sponsor terms.
4. Downstream: the table does not follow the shell row order, and a line-by-line compare with a SAS output fails. The programmer must add `AESEVN` to ADAE to get the order (I ran this: with `AESEVN` the order is correct).

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AESeveritySpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
│ S04     ┆ A      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┬──────────────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AESEV            │
│ ---     ┆ ---  ┆ ---      ┆ ---              │
│ str     ┆ str  ┆ str      ┆ str              │
╞═════════╪══════╪══════════╪══════════════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ Mild             │
│ S02     ┆ A    ┆ NERVOUS  ┆ Moderate         │
│ S03     ┆ A    ┆ NERVOUS  ┆ Severe           │
│ S04     ┆ A    ┆ NERVOUS  ┆ Life-threatening │
│ S04     ┆ A    ┆ NERVOUS  ┆ Mild             │
└─────────┴──────┴──────────┴──────────────────┘
""")
spec = AESeveritySpec(
    adsl_group_col="TRT01A",
    severity_order=["Mild", "Moderate", "Severe", "Life-threatening"],
)
ard = adae.tlg.ae.t_severity(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=4)
NERVOUS | 4 (100.0%)
  Life-threatening | 1 (25.0%)
  Mild | 1 (25.0%)
  Moderate | 1 (25.0%)
  Severe | 1 (25.0%)
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1688-1714` (the leaf of a worst-case table in `summarize_ard`) and `_level_rows` at line 1178. When `leaf_rank` is set and the last field has no order column, add a rank column and use it as the order column.

```python
# after the worst_case(...) call, inside "if is_leaf and leaf_rank is not None"
if fields[-1] not in order_cols:
    rank = {value: idx for idx, value in enumerate(order)}
    frame = frame.with_columns(
        pl.col(fields[-1]).cast(pl.Utf8)
        .replace_strict(rank, default=None, return_dtype=pl.Int32)
        .alias("__rank_order")
    )
    order_cols = {**order_cols, fields[-1]: "__rank_order"}
```

Weakness: a study that used the text order on purpose must now set `Row(order_by=...)`.

**Result once corrected.** Expected, not run (equal to the output that I got today with an `AESEVN` column):

```text
row | A (N=4)
NERVOUS | 4 (100.0%)
  Mild | 1 (25.0%)
  Moderate | 1 (25.0%)
  Severe | 1 (25.0%)
  Life-threatening | 1 (25.0%)
```

Independent calculation: worst intensity of S01 Mild, S02 Moderate, S03 Severe, S04 Life-threatening (S04 has also a Mild event). One subject in each row, 1 / 4 = 25.0%.

### TLG-F10. Low. `lbt03 / df.tlg.lb.t_shift`: a subject with a low value and a high value after baseline counts as high only, with no note

**The issue.**

1. The programmer writes the shift table. Subject S01 has a `LOW` glucose at Week 2 and a `HIGH` glucose at Week 4.
2. Fleet takes one worst value for each subject from `anrind_order` (NORMAL, LOW, HIGH, LOW LOW, HIGH HIGH). S01 counts in `NORMAL to HIGH`. The low value of S01 is in no cell.
3. Low and high are two directions, not two steps of one scale. A common shell gives the worst low and the worst high in two blocks, or one block for each visit. The field description says "worst-case rank", but the table output has no sign that a low value was hidden.
4. Downstream: a medical reviewer who counts subjects with a post-baseline low value gets 1 from the table; the data have 2.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import LBShiftSpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
└─────────┴────────┘
""")
adlb = pl.from_repr("""\
┌─────────┬──────┬─────────┬──────────┬───────┬─────────┬────────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT   ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---      ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str      ┆ str   ┆ str     ┆ str    ┆ str    │
╞═════════╪══════╪═════════╪══════════╪═══════╪═════════╪════════╪════════╡
│ S01     ┆ A    ┆ GLUC    ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S01     ┆ A    ┆ GLUC    ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ LOW    │
│ S01     ┆ A    ┆ GLUC    ┆ Week 4   ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
│ S02     ┆ A    ┆ GLUC    ┆ Baseline ┆ Y     ┆ null    ┆ NORMAL ┆ NORMAL │
│ S02     ┆ A    ┆ GLUC    ┆ Week 2   ┆ null  ┆ Y       ┆ NORMAL ┆ LOW    │
└─────────┴──────┴─────────┴──────────┴───────┴─────────┴────────┴────────┘
""")
ard = adlb.tlg.lb.t_shift(adsl=adsl, spec=LBShiftSpec(adsl_group_col="TRT01A"))

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=2)
GLUC | 2
  NORMAL to HIGH | 1
  NORMAL to LOW | 1
```

**Proposed solution.** Location: `src/fleet/tlg/lb_namespace.py:439-446`, in `t_shift`, before `worst_case`. Give one warning with the number of subjects that have values in the two directions.

```python
# after "post = prepare_frame(...)"
low = [v for v in spec.anrind_order if "LOW" in v.upper()]
high = [v for v in spec.anrind_order if "HIGH" in v.upper()]
both = (
    post.group_by("USUBJID", "PARAMCD")
    .agg(pl.col("ANRIND").is_in(low).any().alias("lo"), pl.col("ANRIND").is_in(high).any().alias("hi"))
    .filter(pl.col("lo") & pl.col("hi"))
)
if both.height:
    warnings.warn(
        f"{both.height} subject-parameter pair(s) have a low and a high post-baseline value; "
        "each counts once, at the higher rank of anrind_order.",
        UserWarning,
        stacklevel=2,
    )
```

Weakness: the warning reads the direction from the text of the code (LOW, HIGH). A study with other codes gets no warning.

**Result once corrected.** Expected, not run. The cells do not change. The run gives one warning:

```text
UserWarning: 1 subject-parameter pair(s) have a low and a high post-baseline value; each counts once, at the higher rank of anrind_order.
row | A (N=2)
GLUC | 2
  NORMAL to HIGH | 1
  NORMAL to LOW | 1
```

Independent calculation: subjects with a post-baseline LOW: S01 and S02 (2). Subjects with a post-baseline HIGH: S01 (1). The table shows 1 and 1.

### TLG-F11. Low. `dst01 / df.tlg.ds.t_summary`: the status rows and the reason rows print as one list with no headings

**The issue.**

1. The programmer writes `adsl.tlg.ds.t_summary()` with the default spec and renders the table.
2. Fleet prints the levels of `EOSSTT` and then the levels of `DCSREAS` at the same indent, with no heading. The row `Missing` (a null `EOSSTT`) is directly above `ADVERSE EVENT`.
3. The default rows of `DSDispositionSpec` have no label (`ds_namespace.py:68`), and the renderer makes a block heading only from a label. The demographics table has labels and prints headings (`Sex`, `Race`).
4. Downstream: the reader cannot see that `Missing` is a status and that `ADVERSE EVENT` is a reason. The numbers are correct.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┬──────────────┬───────────────────────┐
│ USUBJID ┆ TRT01A ┆ EOSSTT       ┆ DCSREAS               │
│ ---     ┆ ---    ┆ ---          ┆ ---                   │
│ str     ┆ str    ┆ str          ┆ str                   │
╞═════════╪════════╪══════════════╪═══════════════════════╡
│ S01     ┆ A      ┆ COMPLETED    ┆ null                  │
│ S02     ┆ A      ┆ DISCONTINUED ┆ ADVERSE EVENT         │
│ S03     ┆ A      ┆ null         ┆ null                  │
│ S04     ┆ B      ┆ COMPLETED    ┆ null                  │
│ S05     ┆ B      ┆ DISCONTINUED ┆ WITHDRAWAL BY SUBJECT │
│ S06     ┆ B      ┆ DISCONTINUED ┆ ADVERSE EVENT         │
└─────────┴────────┴──────────────┴───────────────────────┘
""")
ard = adsl.tlg.ds.t_summary()

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=3) | B (N=3)
COMPLETED | 1 (33.3%) | 1 (33.3%)
DISCONTINUED | 1 (33.3%) | 2 (66.7%)
Missing | 1 (33.3%) | 0
ADVERSE EVENT | 1 (33.3%) | 1 (33.3%)
WITHDRAWAL BY SUBJECT | 0 | 1 (33.3%)
```

**Proposed solution.** Location: `src/fleet/tlg/ds_namespace.py:68`.

```python
# before
rows: list[Row] = Field(default_factory=lambda: [Row(field="EOSSTT"), Row(field="DCSREAS")])

# after
rows: list[Row] = Field(
    default_factory=lambda: [
        Row(field="EOSSTT", label="End of Study Status"),
        Row(field="DCSREAS", label="Reason for Discontinuation"),
    ]
)
```

Weakness: the golden ARD of `dst01` changes in the `variable_label` column.

**Result once corrected.** Expected (I ran the same call with these two labels in the spec):

```text
row | A (N=3) | B (N=3)
End of Study Status |  | 
  COMPLETED | 1 (33.3%) | 1 (33.3%)
  DISCONTINUED | 1 (33.3%) | 2 (66.7%)
  Missing | 1 (33.3%) | 0
Reason for Discontinuation |  | 
  ADVERSE EVENT | 1 (33.3%) | 1 (33.3%)
  WITHDRAWAL BY SUBJECT | 0 | 1 (33.3%)
```

Independent calculation: arm A has 3 subjects: one completed, one discontinued (adverse event), one with no status. Arm B has 3 subjects: one completed, two discontinued (one withdrawal, one adverse event).

### TLG-F12. Low. `lbl01 / df.tlg.lb.l_listing`: the default sort puts Week 12 before Week 2

**The issue.**

1. The programmer writes `adlb.tlg.lb.l_listing()` with the default spec.
2. Fleet sorts by `USUBJID`, `PARAM`, `AVISIT`. `AVISIT` is text, so the order is Week 12, Week 2, Week 24, Week 4.
3. ADR-0049 found the same fault in the tables ("Week 12 printed before Week 2") and decided that `AVISIT` sorts by `AVISITN` when the dataset has it. The listing did not get this rule. In SAS the listing is sorted `BY USUBJID PARAM AVISITN`.
4. Downstream: the listing of a subject is not in time order. No value is wrong.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401

adlb = pl.from_repr("""\
┌─────────┬──────┬─────────┬───────────┬─────────┬─────────┬──────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ PARAM     ┆ AVISIT  ┆ AVISITN ┆ AVAL ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---       ┆ ---     ┆ ---     ┆ ---  ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str       ┆ str     ┆ i64     ┆ f64  ┆ str    │
╞═════════╪══════╪═════════╪═══════════╪═════════╪═════════╪══════╪════════╡
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 2  ┆ 2       ┆ 61.0 ┆ HIGH   │
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 4  ┆ 4       ┆ 75.0 ┆ HIGH   │
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 12 ┆ 12      ┆ 88.0 ┆ HIGH   │
│ S01     ┆ A    ┆ ALT     ┆ ALT (U/L) ┆ Week 24 ┆ 24      ┆ 64.0 ┆ HIGH   │
└─────────┴──────┴─────────┴───────────┴─────────┴─────────┴──────┴────────┘
""")
print(adlb.tlg.lb.l_listing().select("Subject", "Parameter", "Analysis Visit", "Result"))
```

```text
shape: (4, 4)
┌─────────┬───────────┬────────────────┬────────┐
│ Subject ┆ Parameter ┆ Analysis Visit ┆ Result │
│ ---     ┆ ---       ┆ ---            ┆ ---    │
│ str     ┆ str       ┆ str            ┆ f64    │
╞═════════╪═══════════╪════════════════╪════════╡
│ S01     ┆ ALT (U/L) ┆ Week 12        ┆ 88.0   │
│ S01     ┆ ALT (U/L) ┆ Week 2         ┆ 61.0   │
│ S01     ┆ ALT (U/L) ┆ Week 24        ┆ 64.0   │
│ S01     ┆ ALT (U/L) ┆ Week 4         ┆ 75.0   │
└─────────┴───────────┴────────────────┴────────┘
```

**Proposed solution.** Location: `src/fleet/tlg/lb_namespace.py:148-149` (default `sort_by`) and `l_listing` at the call of `listing_frame`. Use `AVISITN` in the default sort and keep `AVISIT` as the fallback, as is done for `PARAM` and `PARAMCD`.

```python
# before
sort_by: list[str] = Field(default_factory=lambda: ["USUBJID", "PARAM", "AVISIT"], ...)
return listing_frame(df, spec, fallback={"PARAM": "PARAMCD"})

# after
sort_by: list[str] = Field(default_factory=lambda: ["USUBJID", "PARAM", "AVISITN"], ...)
return listing_frame(df, spec, fallback={"PARAM": "PARAMCD", "AVISITN": "AVISIT"})
```

Weakness: two records of one visit (a scheduled and an unscheduled record with one `AVISITN`) keep the input order, so add `ADT` to the sort when the dataset has it.

**Result once corrected.** Expected (I ran the same call with `sort_by=["USUBJID", "PARAM", "AVISITN"]`):

```text
│ S01     ┆ ALT (U/L) ┆ Week 2         ┆ 61.0   │
│ S01     ┆ ALT (U/L) ┆ Week 4         ┆ 75.0   │
│ S01     ┆ ALT (U/L) ┆ Week 12        ┆ 88.0   │
│ S01     ┆ ALT (U/L) ┆ Week 24        ┆ 64.0   │
```

Independent calculation: `AVISITN` is 2, 4, 12, 24 for the four records.

### TLG-F13. Low. `uncoded rule (aet01 to aet05, cmt01a, cmt02, mht01)`: a blank coding term is not treated as a null term

**The issue.**

1. The programmer reads ADAE from a CSV file or builds it in Polars. An uncoded event has a blank `AEBODSYS` and a blank `AEDECOD` (the SAS missing character value).
2. Fleet gives the event a row with an empty label. With null terms, the same event is in the row "No Coding Available".
3. ADR-0038 says for the missing level: "A blank string counts as null, so an XPT file and a Parquet file give the same table". The uncoded rule (`fill_uncoded`, `_ard.py:807`) fills null only. The docstring of the Fleet loader (`src/fleet/io/loaders.py:84`) says that a SAS file (XPT, SAS7BDAT) reads a blank as null, so the fault needs another source of the data, such as a CSV file.
4. Downstream: the table has two rows with no label, and the row "No Coding Available" of the shell is absent. The counts are correct.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AESocPtSpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      ┆ ---      │
│ str     ┆ str  ┆ str      ┆ str      │
╞═════════╪══════╪══════════╪══════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE │
│ S02     ┆ A    ┆          ┆          │
└─────────┴──────┴──────────┴──────────┘
""")
ard = adae.tlg.ae.t_soc_pt(adsl=adsl, spec=AESocPtSpec(adsl_group_col="TRT01A"))

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
null_ard = adae.with_columns(pl.col("AEBODSYS", "AEDECOD").replace("", None)).tlg.ae.t_soc_pt(
    adsl=adsl, spec=AESocPtSpec(adsl_group_col="TRT01A")
)
print("row levels with null terms:", null_ard.filter(pl.col("variable") != "")["variable_level"].unique(maintain_order=True).to_list())
```

```text
row | A (N=2)
 | 1 (50.0%)
   | 1 (50.0%)
NERVOUS | 1 (50.0%)
  HEADACHE | 1 (50.0%)
row levels with null terms: ['NERVOUS', 'No Coding Available', 'HEADACHE']
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:804-807`, in `fill_uncoded`.

```python
# before
return df.with_columns(pl.col(c).fill_null(label) for c in present)

# after
def _fill(c: str) -> pl.Expr:
    text = pl.col(c).cast(pl.Utf8)
    return pl.when(text.is_null() | (text.str.strip_chars() == "")).then(pl.lit(label)).otherwise(text).alias(c)

return df.with_columns(_fill(c) for c in present)
```

Weakness: a Categorical or Enum coding column becomes a String column, so the row order of an Enum column changes to text order.

**Result once corrected.** Expected (I ran the same call with null terms):

```text
row | A (N=2)
NERVOUS | 1 (50.0%)
  HEADACHE | 1 (50.0%)
No Coding Available | 1 (50.0%)
  No Coding Available | 1 (50.0%)
```

Independent calculation: S01 has one coded event, S02 has one uncoded event, N = 2, so 1 / 2 = 50.0% in each row.

### TLG-F14. Low. `pools`: a pool label that is equal to an arm name replaces the arm column

**The issue.**

1. The programmer defines a pool and gives it the name of an arm by mistake: `GroupPool(label="B", arms=["A", "B"])`.
2. Fleet gives no error. The table has one column `B (N=4)`. It holds the pool (arms A and B). The column of the real arm B (N = 2) is absent.
3. A pool is a new column in every shell. Fleet stops for an unknown arm in a pool and for an unknown `column_order` entry, but it does not check the label.
4. Downstream: the column header `B (N=4)` does not agree with ADSL (arm B has 2 subjects).

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AEOverviewSpec, GroupPool, OverallStat
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ B      │
│ S04     ┆ B      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ str  ┆ str      │
╞═════════╪══════╪══════════╡
│ S01     ┆ A    ┆ HEADACHE │
│ S03     ┆ B    ┆ HEADACHE │
└─────────┴──────┴──────────┘
""")
spec = AEOverviewSpec(
    adsl_group_col="TRT01A",
    header_rows=[OverallStat(label="Subjects with at least one adverse event")],
    required_columns=["USUBJID", "TRTA"],
    pools=[GroupPool(label="B", arms=["A", "B"])],
)
ard = adae.tlg.ae.t_overview(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=2) | B (N=4)
Subjects with at least one adverse event | 1 (50.0%) | 2 (50.0%)
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1092-1107`, in `_validate_pool_arms`.

```python
# after the existing loop
clash = sorted({p.label for p in pools} & valid_arms)
if clash:
    raise SchemaError(
        f"Pool label {clash[0]!r} is also an arm of {group_col} in {source}. "
        "Give the pool its own label, for example 'Total'."
    )
labels = [p.label for p in pools]
twice = sorted({lab for lab in labels if labels.count(lab) > 1})
if twice:
    raise SchemaError(f"Pool label {twice[0]!r} is used twice.")
```

Weakness: none found; a spec with this label was already wrong.

**Result once corrected.** Expected, not run:

```text
SchemaError: Pool label 'B' is also an arm of TRT01A in adsl. Give the pool its own label, for example 'Total'.
```

Independent calculation: ADSL has 2 subjects in arm A and 2 in arm B. A pool of A and B has N = 4 and must have its own column.

### TLG-F15. Low. `population filter (every template with ADSL)`: an arm that the population filter empties keeps a column with N=0

**The issue.**

1. ADSL holds screen failures in their own arm value (`TRT01A = "Screen Failure"`, `SAFFL = "N"`). The programmer sets the safety population: `adsl_filter='pl.col("SAFFL") == "Y"'`.
2. Fleet keeps a column `Screen Failure (N=0)` in the table, with 0 in each cell.
3. The code does this on purpose (`_ard.py:1359`: an emptied arm "keeps its column with N=0 rather than silently vanishing"). ADR-0049 decides this for an Enum arm only ("a category with no subject keeps its column"). For a text arm, the result differs from the SAS idiom of ADR-0016 (`where saffl = 'Y'` on both datasets), where the arm is not in the output. A safety shell has no screen-failure column.
4. Downstream: each safety table has one more column than the shell. The programmer must filter ADSL before the call (I ran this: the column is then absent).

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AEOverviewSpec, OverallStat
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────────────┬───────┐
│ USUBJID ┆ TRT01A         ┆ SAFFL │
│ ---     ┆ ---            ┆ ---   │
│ str     ┆ str            ┆ str   │
╞═════════╪════════════════╪═══════╡
│ S01     ┆ A              ┆ Y     │
│ S02     ┆ A              ┆ Y     │
│ S03     ┆ B              ┆ Y     │
│ S04     ┆ B              ┆ Y     │
│ S05     ┆ Screen Failure ┆ N     │
│ S06     ┆ Screen Failure ┆ N     │
└─────────┴────────────────┴───────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      │
│ str     ┆ str  ┆ str      │
╞═════════╪══════╪══════════╡
│ S01     ┆ A    ┆ HEADACHE │
│ S03     ┆ B    ┆ HEADACHE │
└─────────┴──────┴──────────┘
""")
spec = AEOverviewSpec(
    adsl_group_col="TRT01A",
    adsl_filter='pl.col("SAFFL") == "Y"',
    header_rows=[OverallStat(label="Subjects with at least one adverse event")],
    required_columns=["USUBJID", "TRTA"],
)
ard = adae.tlg.ae.t_overview(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=2) | B (N=2) | Screen Failure (N=0)
Subjects with at least one adverse event | 1 (50.0%) | 1 (50.0%) | 0
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1359-1362`, in `resolve_arms`. Keep an empty arm only when the arm column is an Enum or when `column_order` names it.

```python
# before
universe = set(big_n) | adsl_arms | {p.label for p in pools}

# after
keep_empty = set(categories or []) | set(column_order or [])
universe = set(big_n) | (adsl_arms & keep_empty) | {p.label for p in pools}
```

Weakness: an arm that has no subject in the population because of a data error is no longer visible as an `N=0` column; give an INFO note that names the arms that were left out.

**Result once corrected.** Expected (I ran the same call with ADSL filtered to `SAFFL = "Y"` before the call):

```text
row | A (N=2) | B (N=2)
Subjects with at least one adverse event | 1 (50.0%) | 1 (50.0%)
```

Independent calculation: the safety population has S01 and S02 in arm A and S03 and S04 in arm B. No subject of the population is in "Screen Failure".

### TLG-F16. Low. `rendered count cells`: a percentage below 100 prints as 100.0%

**The issue.**

1. In an arm of 3000 subjects, 2999 have an adverse event, and 1 has a serious event.
2. Fleet prints `1 (<0.1%)` for the small percentage: it does not print `0.0%` for a count that is not zero. But it prints `2999 (100.0%)` for 99.97%.
3. The two ends of the scale do not follow the same rule. The convention that gives `<0.1` gives `>99.9` at the other end, so that `100.0%` means all subjects.
4. Downstream: the reader understands that all 3000 subjects had an event. The ARD value (99.9667) is correct.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AEOverviewSpec, OverallStat
from fleet.tlg.render import ard_to_table_model

ids = [f"S{i:04d}" for i in range(3000)]
adsl = pl.DataFrame({"USUBJID": ids, "TRT01A": ["A"] * 3000})
adae = pl.DataFrame(
    {
        "USUBJID": ids[:2999],
        "TRTA": ["A"] * 2999,
        "AESER": ["Y"] + ["N"] * 2998,
    }
)
spec = AEOverviewSpec(
    adsl_group_col="TRT01A",
    header_rows=[
        OverallStat(label="Any AE"),
        OverallStat(label="Any serious AE", filter='pl.col("AESER") == "Y"'),
    ],
    required_columns=["USUBJID", "TRTA"],
)
ard = adae.tlg.ae.t_overview(adsl=adsl, spec=spec)

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=3000)
Any AE | 2999 (100.0%)
Any serious AE | 1 (<0.1%)
```

**Proposed solution.** Location: `src/fleet/tlg/render/_models.py:303-318`, in `_count_cell` (the raw percentage is available there), and `_merge_n_pct` at line 221.

```python
# before
cell = _merge_n_pct(n_str, pct_str) if "pct" in stats else n_str

# after
pct_raw = stats.get("pct", ("", None))[1]
cell = _merge_n_pct(n_str, pct_str) if "pct" in stats else n_str
if pct_raw is not None and pct_raw < 100 and pct_str.strip().removesuffix("%") and float(
    pct_str.strip().removesuffix("%")
) == 100.0:
    decimals = len(pct_str.split(".")[1].rstrip("%")) if "." in pct_str else 0
    cell = f"{n_str} (>{100 - 10**-decimals:.{decimals}f}%)"
```

Weakness: the rule is a display convention; a sponsor shell that prints `100.0` for 99.97% needs a switch.

**Result once corrected.** Expected, not run:

```text
row | A (N=3000)
Any AE | 2999 (>99.9%)
Any serious AE | 1 (<0.1%)
```

Independent calculation: 2999 / 3000 = 99.9667%, and 1 / 3000 = 0.0333%.

### TLG-F17. Low (ADR question). `aet02, cmt01a, cmt02, mht01`: SOC and PT rows sort by name only; a sort by descending frequency is not available

**The issue.**

1. The programmer writes the AE table by SOC and PT.
2. Fleet sorts the SOC rows and the PT rows by name: CARDIAC before NERVOUS, DIZZINESS before HEADACHE.
3. ADR-0049 decides: "A field without an order column sorts as text". This is a decision, so it is not a defect. But the template catalogue gives `template_gdsr_aet02.R` as the source of `aet02`, and the common AE shell (the NEST AET02 table is one example) sorts the SOC rows and the PT rows by descending frequency. `Row.order_by` takes only a column of the dataset, so the programmer must compute a frequency rank and merge it into ADAE before the call.
4. Downstream: the table does not follow the row order of the common AE shell.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AESocPtSpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
│ S04     ┆ A      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┬──────────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD      │
│ ---     ┆ ---  ┆ ---      ┆ ---          │
│ str     ┆ str  ┆ str      ┆ str          │
╞═════════╪══════╪══════════╪══════════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE     │
│ S02     ┆ A    ┆ NERVOUS  ┆ HEADACHE     │
│ S03     ┆ A    ┆ NERVOUS  ┆ HEADACHE     │
│ S03     ┆ A    ┆ NERVOUS  ┆ DIZZINESS    │
│ S04     ┆ A    ┆ CARDIAC  ┆ PALPITATIONS │
└─────────┴──────┴──────────┴──────────────┘
""")
ard = adae.tlg.ae.t_soc_pt(adsl=adsl, spec=AESocPtSpec(adsl_group_col="TRT01A"))

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=4)
CARDIAC | 1 (25.0%)
  PALPITATIONS | 1 (25.0%)
NERVOUS | 3 (75.0%)
  DIZZINESS | 1 (25.0%)
  HEADACHE | 3 (75.0%)
```

**Proposed solution.** Location: `src/fleet/tlg/_specs.py:184` (`Row.order_by`) and `src/fleet/tlg/_ard.py:1173-1190` (`_level_rows`). Accept the value `"frequency"`: sort each level by its subject count in the last column of the table (the `Total` pool when it is there), descending, ties by name.

```python
# before (_level_rows)
if f in order_cols:
    sort_keys.append(pl.col(f"__ord_{i}"))

# after
if order_cols.get(f) == "frequency":
    keyed = keyed.with_columns(
        (-pl.col("USUBJID").n_unique().over(select_fields[: i + 1])).alias(f"__ord_{i}")
    )
    sort_keys.append(pl.col(f"__ord_{i}"))
elif f in order_cols:
    sort_keys.append(pl.col(f"__ord_{i}"))
```

Weakness: the column that gives the frequency (all arms, or one arm) is an SAP decision, so the field needs a second argument or a clear default.

**Result once corrected.** Expected, not run, with `Row(field="AEBODSYS", order_by="frequency")` and `Row(field="AEDECOD", order_by="frequency")`:

```text
row | A (N=4)
NERVOUS | 3 (75.0%)
  HEADACHE | 3 (75.0%)
  DIZZINESS | 1 (25.0%)
CARDIAC | 1 (25.0%)
  PALPITATIONS | 1 (25.0%)
```

Independent calculation: NERVOUS has 3 subjects (S01, S02, S03) and CARDIAC has 1 (S04). HEADACHE has 3 subjects and DIZZINESS has 1 (S03).

### TLG-F18. Low. `render_rtf, render_html`: the cells are centred; the numbers are not aligned

**The issue.**

1. The programmer renders a count table to RTF.
2. Fleet writes each arm cell with the control word `\qc` (centred). The cells `113 (94.2%)`, `8 (6.7%)` and `105 (87.5%)` are centred each on its own width, so the counts and the decimal points are not in one vertical line. The HTML renderer also centres the cells.
3. A CSR shell aligns the counts and the percentages (decimal alignment). SAS programs do this with a fixed-width format, for example `put(n, 3.) || ' (' || put(pct, 5.1) || '%)'`.
4. Downstream: the table is more difficult to read and does not agree with the layout of the shell. No value is wrong.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
import re

from fleet.tlg import AESocPtSpec
from fleet.tlg.render import ard_to_table_model, render_rtf

ids = [f"S{i:03d}" for i in range(120)]
adsl = pl.DataFrame({"USUBJID": ids, "TRT01A": ["A"] * 120})
adae = pl.DataFrame(
    {
        "USUBJID": ids[:113],
        "TRTA": ["A"] * 113,
        "AEBODSYS": ["NERVOUS"] * 113,
        "AEDECOD": ["HEADACHE"] * 105 + ["DIZZINESS"] * 8,
    }
)
ard = adae.tlg.ae.t_soc_pt(adsl=adsl, spec=AESocPtSpec(adsl_group_col="TRT01A"))
rtf = render_rtf(ard_to_table_model(ard), "/private/tmp/claude-501/-Users-aboutm-Code-Python-Fleet/19c31ba3-2c61-4ef4-b590-87ac49ee4cc1/scratchpad/tlg/out/f18.rtf")
for cell in re.findall(r"\\pard\\intbl(\\q[lcr]) (?:\\b )?([^\\]*\([^\\]*)(?:\\b0)?\\cell", rtf):
    print(cell)
```

```text
('\\qc', '113 (94.2%)')
('\\qc', '8 (6.7%)')
('\\qc', '105 (87.5%)')
```

**Proposed solution.** Location: `src/fleet/tlg/render/_models.py:221-250` (`_merge_n_pct`) or, with less effect on other renderers, `src/fleet/tlg/render/rtf.py:345` (`row_cells`). The font is Courier New, so pad the count and the percentage of each column to the largest width in that column. Use a non-breaking space (the RTF escape is already there).

```python
# after (rtf.py, before the page loop): pad every arm cell of a column to one width
def pad(col: str) -> dict[int, str]:
    parts = [re.fullmatch(r"(\d+)(?: \((.*)%\))?", r.cells.get(col, "")) for r in model.rows]
    wn = max((len(m.group(1)) for m in parts if m), default=0)
    wp = max((len(m.group(2)) for m in parts if m and m.group(2)), default=0)
    ...
```

Weakness: the padding works for a fixed-width font only, and a cell of the form `n/N (%)` or `n (%) E` needs its own pattern.

**Result once corrected.** Expected, not run (the three cells of the column, each with the same width):

```text
113 (94.2%)
  8 ( 6.7%)
105 (87.5%)
```

Independent calculation: 113 / 120 = 94.2%, 8 / 120 = 6.7%, 105 / 120 = 87.5%.

### TLG-F19. Low. `dataset_filter, adsl_filter, header-row filter`: a filter that names an absent column stops with a Polars error that does not name the spec field

**The issue.**

1. The programmer sets `dataset_filter='pl.col("TRTEMFL") == "Y"'`. ADAE has no `TRTEMFL` column.
2. The table stops, which is correct. But the error is the raw Polars `ColumnNotFoundError`. It does not say which spec field holds the name, and it is not a `SchemaError` as the other Fleet refusals are.
3. A prefilter with an absent column gives a clear Fleet message ("LBChgSpec's prefilter names columns ... but DataFrame is missing ..."). The same check is not made for `dataset_filter`, `adsl_filter` and the `filter` of a header row. I ran the three cases.
4. Downstream: in a spec with four filters, the programmer must search for the filter that has the wrong name. A script that catches `SchemaError` does not catch this error.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import AESocPtSpec

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
└─────────┴────────┘
""")
adae = pl.from_repr("""\
┌─────────┬──────┬──────────┬──────────┐
│ USUBJID ┆ TRTA ┆ AEBODSYS ┆ AEDECOD  │
│ ---     ┆ ---  ┆ ---      ┆ ---      │
│ str     ┆ str  ┆ str      ┆ str      │
╞═════════╪══════╪══════════╪══════════╡
│ S01     ┆ A    ┆ NERVOUS  ┆ HEADACHE │
└─────────┴──────┴──────────┴──────────┘
""")
spec = AESocPtSpec(adsl_group_col="TRT01A", dataset_filter='pl.col("TRTEMFL") == "Y"')
try:
    adae.tlg.ae.t_soc_pt(adsl=adsl, spec=spec)
except Exception as exc:
    print(type(exc).__name__, exc)
```

```text
ColumnNotFoundError unable to find column "TRTEMFL"; valid columns: ["USUBJID", "TRTA", "AEBODSYS", "AEDECOD"]
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1781-1783`, in `prepare_frame` (and the same for `adsl_filter` in `compute_big_n` at line 649 and the header-row filter at line 1626).

```python
# before
dataset_filter = resolve_filter(spec.dataset_filter)
if dataset_filter is not None:
    df = df.filter(dataset_filter)

# after
dataset_filter = resolve_filter(spec.dataset_filter)
if dataset_filter is not None:
    absent = [c for c in dict.fromkeys(dataset_filter.meta.root_names()) if c not in df.columns]
    if absent:
        raise SchemaError(
            f"dataset_filter names column(s) {absent} that are not in the analysis dataset. "
            f"Available: {sorted(df.columns)}"
        )
    df = df.filter(dataset_filter)
```

Weakness: code that catches `ColumnNotFoundError` today must catch `SchemaError`.

**Result once corrected.** Expected, not run:

```text
SchemaError: dataset_filter names column(s) ['TRTEMFL'] that are not in the analysis dataset. Available: ['AEBODSYS', 'AEDECOD', 'TRTA', 'USUBJID']
```

Independent check: the ADAE of the example has the columns USUBJID, TRTA, AEBODSYS and AEDECOD only.

### TLG-F20. Low. `row order (AVISITN, Row.order_by)`: an order column that is text sorts as text, with no message

**The issue.**

1. ADLB has `AVISITN` as a character column (`"0"`, `"2"`, `"12"`), for example after a CSV read with all columns as text.
2. Fleet uses `AVISITN` as the order column of `AVISIT` (ADR-0049) and sorts it as text: Baseline, Week 12, Week 2.
3. ADR-0049 calls the order column a numeric column ("AVISITN is the numeric version of AVISIT"), and the field description of `Row.order_by` says "Numeric column". Fleet does not check the type. For a numeric arm column it does stop with a message.
4. Downstream: the visits are in the wrong order, which is the fault that ADR-0049 corrected. No value is wrong.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import LBSummarySpec, Statistic

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
└─────────┴────────┘
""")
adlb = pl.from_repr("""\
┌─────────┬──────┬─────────┬──────────┬─────────┬──────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT   ┆ AVISITN ┆ AVAL │
│ ---     ┆ ---  ┆ ---     ┆ ---      ┆ ---     ┆ ---  │
│ str     ┆ str  ┆ str     ┆ str      ┆ str     ┆ f64  │
╞═════════╪══════╪═════════╪══════════╪═════════╪══════╡
│ S01     ┆ A    ┆ ALT     ┆ Baseline ┆ 0       ┆ 20.0 │
│ S01     ┆ A    ┆ ALT     ┆ Week 2   ┆ 2       ┆ 22.0 │
│ S01     ┆ A    ┆ ALT     ┆ Week 12  ┆ 12      ┆ 25.0 │
└─────────┴──────┴─────────┴──────────┴─────────┴──────┘
""")
spec = LBSummarySpec(adsl_group_col="TRT01A", statistics=[Statistic.N_SUBJECTS])
ard = adlb.tlg.lb.t_summary(adsl=adsl, spec=spec)
print(ard.filter(pl.col("variable") == "AVISIT")["variable_level"].to_list())
```

```text
['Baseline', 'Week 12', 'Week 2']
```

**Proposed solution.** Location: `src/fleet/tlg/_ard.py:1509-1513`, in `summarize_ard`.

```python
# before
order_col = r.order_by or f"{r.field}N"
if order_col in df.columns:
    order_cols[r.field] = order_col

# after
order_col = r.order_by or f"{r.field}N"
if order_col in df.columns:
    if not (df.schema[order_col].is_numeric() or df.schema[order_col].is_temporal()):
        raise SchemaError(
            f"The order column '{order_col}' of '{r.field}' is {df.schema[order_col]}; it must "
            f"be numeric. Cast it: pl.col('{order_col}').cast(pl.Float64)"
        )
    order_cols[r.field] = order_col
```

Weakness: a dataset that has a text column with a name such as `AEDECODN` by chance stops until `Row.order_by` names another column.

**Result once corrected.** Expected, not run:

```text
SchemaError: The order column 'AVISITN' of 'AVISIT' is String; it must be numeric. Cast it: pl.col('AVISITN').cast(pl.Float64)
```

After the cast (I ran this), the order is `['Baseline', 'Week 2', 'Week 12']`. Independent calculation: the numeric values are 0, 2, 12.

### TLG-F21. Low. `lbt04 / df.tlg.lb.t_abnormal`: an ANRIND code that is in no list is ignored when another code is in a list

**The issue.**

1. ADLB has two codings of the high range indicator, `HIGH` and `H` (two laboratories, or two data cuts).
2. Fleet counts `HIGH` (S01). It does not count `H` (S02): the cell is `1/3 (33.3%)`. Fleet gives no message.
3. Fleet stops when no code of the data is in `low_values` or `high_values` (`_check_anrind_codes`, `lb_namespace.py:255`). It does not stop when one code is in a list and one is not. The shift table stops for each unknown code; the two tables do not use the same rule.
4. Downstream: the count of subjects with a high value is low by one.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
from fleet.tlg import LBAbnormalSpec
from fleet.tlg.render import ard_to_table_model

adsl = pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ TRT01A │
│ ---     ┆ ---    │
│ str     ┆ str    │
╞═════════╪════════╡
│ S01     ┆ A      │
│ S02     ┆ A      │
│ S03     ┆ A      │
└─────────┴────────┘
""")
adlb = pl.from_repr("""\
┌─────────┬──────┬─────────┬────────┬───────┬─────────┬────────┬────────┐
│ USUBJID ┆ TRTA ┆ PARAMCD ┆ AVISIT ┆ ABLFL ┆ ONTRTFL ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---  ┆ ---     ┆ ---    ┆ ---   ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ str  ┆ str     ┆ str    ┆ null  ┆ str     ┆ str    ┆ str    │
╞═════════╪══════╪═════════╪════════╪═══════╪═════════╪════════╪════════╡
│ S01     ┆ A    ┆ ALT     ┆ Week 2 ┆ null  ┆ Y       ┆ NORMAL ┆ HIGH   │
│ S02     ┆ A    ┆ ALT     ┆ Week 2 ┆ null  ┆ Y       ┆ NORMAL ┆ H      │
│ S03     ┆ A    ┆ ALT     ┆ Week 2 ┆ null  ┆ Y       ┆ NORMAL ┆ NORMAL │
└─────────┴──────┴─────────┴────────┴───────┴─────────┴────────┴────────┘
""")
ard = adlb.tlg.lb.t_abnormal(adsl=adsl, spec=LBAbnormalSpec(adsl_group_col="TRT01A"))

model = ard_to_table_model(ard)
print(" | ".join(["row"] + [c.display.replace("\n", " ") for c in model.columns]))
for r in model.rows:
    print(" | ".join(["  " * r.indent + r.label] + [r.cells[c.label] for c in model.columns]))
```

```text
row | A (N=3)
ALT | 
  Low | 0/3
  High | 1/3 (33.3%)
```

**Proposed solution.** Location: `src/fleet/tlg/lb_namespace.py:250-261`, in `_check_anrind_codes`.

```python
# before
if present and not present & levels:
    raise SchemaError(...)

# after
unknown = sorted(present - levels)
if unknown:
    raise SchemaError(
        f"ANRIND has codes {unknown} that are not in low_values {spec.low_values}, "
        f"high_values {spec.high_values} or the normal codes {sorted(_NORMAL_CODES)}. "
        "Add each code to low_values or high_values in the spec."
    )
```

Weakness: a dataset with a third class of code (for example `ABNORMAL` for a qualitative test) stops until the programmer filters these parameters out.

**Result once corrected.** Expected, not run:

```text
SchemaError: ANRIND has codes ['H'] that are not in low_values ['LOW', 'LOW LOW'], high_values ['HIGH', 'HIGH HIGH'] or the normal codes ['', 'N', 'NORMAL']. Add each code to low_values or high_values in the spec.
```

With `high_values=["HIGH", "HIGH HIGH", "H"]` the cell is `2/3 (66.7%)` (I ran this). Independent calculation: S01 and S02 have a high post-baseline value, S03 is normal, and no subject is high at baseline: 2 / 3 = 66.7%.

### TLG-F22. Low. `examples/tlg_ae_example.py`: the example stops when the folder outputs/cdiscpilot01 is not there

**The issue.**

1. A new user clones the repository and runs `uv run python examples/tlg_ae_example.py`.
2. The example stops at step 11 (HTML export) with `FileNotFoundError`. Steps 1 to 10 run.
3. The example writes `outputs/cdiscpilot01/ae_summary.html` relative to the working directory and does not make the folder (`examples/tlg_ae_example.py:440-441`). The folder `outputs/` is in `.gitignore`, so a new clone does not have it. On this machine the folder is there, so the example passes when it runs from the repository root. `examples/tlg_vs_example.py` writes no file and passes from any folder.
4. Downstream: the first TLG example that a new user runs stops with an error.

**Code today.**

```python
import polars as pl

import fleet  # noqa: F401
import subprocess
import tempfile

repo = "/Users/aboutm/Code/Python/Fleet"
with tempfile.TemporaryDirectory() as clean_dir:  # a folder with no outputs/ directory, as a new clone
    run = subprocess.run(
        ["uv", "run", "--project", repo, "python", f"{repo}/examples/tlg_ae_example.py"],
        cwd=clean_dir,
        capture_output=True,
        text=True,
    )
print("exit code:", run.returncode)
print(run.stderr.strip().splitlines()[-1])
```

```text
exit code: 1
FileNotFoundError: [Errno 2] No such file or directory: 'outputs/cdiscpilot01/ae_summary.html'
```

**Proposed solution.** Location: `examples/tlg_ae_example.py:440`.

```python
# before
html_path = Path("outputs/cdiscpilot01/ae_summary.html")
html_path.write_text(html, encoding="utf-8")

# after
out_dir = Path(__file__).resolve().parent.parent / "outputs" / "cdiscpilot01"
out_dir.mkdir(parents=True, exist_ok=True)
html_path = out_dir / "ae_summary.html"
html_path.write_text(html, encoding="utf-8")
```

Use `out_dir` also for the other three output files of the example (lines 469, 493 and 519). Weakness: the example then always writes into the repository, also when it runs from another folder.

**Result once corrected.** Expected (I ran the example from a folder where I made `outputs/cdiscpilot01` first):

```text
exit code: 0
```

The last lines of the output are then the banner "TLG example complete!".

