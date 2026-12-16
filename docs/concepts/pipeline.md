# Namespace Pipeline Architecture

Fleet lets you write the same pipeline in two notations: **Code-driven** (chaining verbs in Python) or **Spec-driven** (declaring the same verbs in a `define.yaml` that Fleet executes for you). Verb names and argument names are identical in both, so a step can move between them.

## The Recommended Approach: Spec-First with Custom Extensions

For the majority of modern statistical programming tasks, we highly recommend a hybrid "**Spec-First**" workflow.

In this approach, you let AI or your documentation team generate the `define.yaml`. Fleet consumes this YAML to automatically manage 90% of the derivations, dependencies, traceability, and Define-XML generation. Then, for the 10% of highly complex, proprietary derivations that do not fit neatly into a YAML file, you apply a thin layer of manual Polars python code on top of the built data step.

This hybrid approach ensures high reproducibility and documentation sync, while leaving an "escape hatch" open for when code must take over.

### 1. Code-Driven (Inline Python)

Best for: Quick exploration, ad-hoc analysis, smaller studies, or initial data discovery.

You construct your pipelines entirely in Python by chaining namespace verbs on Polars DataFrames. All logic is embedded directly in your scripts.

**Example:**

```python
adsl = dm.adam.adsl.source("USUBJID").duration("ADY", start="TRTSDT", end="ADT").to_frame()
```

### 2. Spec-Driven (`define.yaml`)

Best for: Production clinical trials, regulatory submissions, repeatability across projects.

You define metadata, controlled terminology, and derivations in a central `define.yaml` file. Fleet reads the specification and automatically builds the datasets. In this model, your Python scripts simply load the study context and call `.from_spec()`.

The `algorithm:` value is the verb name, and the other keys are its keyword
arguments (ADR-0008). `from_spec` refuses an old spec name (`assign_ct`,
`callable`, ...) and names the migration: `fleet migrate --spec <define.yaml> --write`.

`from_spec` is `strict=True` by default: an unknown `algorithm:` raises a
`SpecError` that names the file, the dataset and the variable, with a "did you
mean" suggestion. Three options change this:

- `strict=False` warns on an unknown `algorithm:` and skips the variable.
- `overwrite=True` lets a spec variable replace a column that the frame has.
- `omit=["TRTSDT"]` skips one spec variable, so that an inline derivation keeps it.

A pipeline that you wrote inline first gives its spec with
`ns.to_spec_yaml(dataset="DM")`: you do not type the `derivation:` blocks again.

**Example of the Hybrid Escape Hatch:**

```python
# The standard derivations live in define.yaml.
import polars as pl
import fleet  # noqa: F401

dm = pl.read_parquet("outputs/sdtm/dm.parquet")
base_adsl = dm.adam.from_spec("specs/study01/adam/define.yaml", dataset="ADSL").to_frame()

# Add custom logic for the 10% of edge-case scenarios not covered by the spec:
final_adsl = base_adsl.adam.adsl.derivation(
    "CUSTOM_FLAG", expression=pl.when(pl.col("AGE") > 80).then(pl.lit("Y")).otherwise(pl.lit("N"))
).to_frame()
```

The frame that `to_frame()` returns carries the lineage of its chain. The
second chain starts on that frame, so it continues the lineage: `.trail()`
shows the spec columns, then `CUSTOM_FLAG`, and `to_spec_yaml()` keeps the
method of each one (ADR-0079).

A Polars operation between the two chains (`sort`, `join`, `with_columns`,
`filter`) returns a new frame with no lineage. Start the second chain with
`.resume()` to get it back:

```python
base = dm.adam.from_spec("specs/study01/adam/define.yaml", dataset="ADSL")
sorted_adsl = base.to_frame().sort("USUBJID").with_columns(SITEGR1=pl.col("SITEID").str.head(1))
final_adsl = sorted_adsl.adam.resume(base).assign("SAFFL", value="Y").to_frame()
```

`SITEGR1` was added in native Polars, so `to_spec_yaml()` writes a TODO stub
for it. A change of the rows in native Polars (`filter`) is not recorded: the
define replays without it. Put a record filter in the chain with
`.whereclauses()`.

When you freeze the second chain with `to_spec_yaml(predecessor=...)`, pin the
predecessor or give its frame (`predecessor=("DM", dm)`), so Fleet checks that it
holds each column it names (LIN-F04). With no pin and no frame, Fleet cannot
check, and the call stops with a `VerbUsageError` (ADR-0077).

---

## How the pipeline works underneath

Every Fleet namespace (`sdtm`, `adam`, `adsl`, `occds`) follows the same pattern:

1. **Access** the namespace on a Polars DataFrame: `df.sdtm`
2. **Chain** verb calls — each returns a new namespace object accumulating `pl.Expr` objects
3. **Materialise** with `.to_frame()` — Polars runs the lazy plan

```python
result = (
    raw_df.sdtm.assign("USUBJID", source="patient_id")  # 1. access  # 2. chain
    .assign("DOMAIN", value="DM")
    .assign("SEX", source="sex_raw", ct=SEX, ct_map={"Male": "M", "Female": "F"})
    .to_frame()  # 3. materialise
)
```

`assign` is the one canonical assignment verb (`source=` copies, `value=`
hardcodes, `ct=`/`ct_map=` add CT). Most verbs append to one lazy plan. Some
verbs read data before the chain continues: checks (`baseline`, `date` to a DTC
variable) and verbs that
build or filter records (`whereclauses`, `pick`, `derive_*`, `nodup`). The chain
does not break at these verbs.

To inspect intermediate state or the query plan during development, use the
chainable debug verbs `.inspect()` (hard checkpoint with diagnostic output)
and `.explain()` (print the Polars query plan). See
[Advanced Patterns](advanced.md#pipeline-debugging-observability) for details.

---

## Lazy evaluation

```
df.sdtm                              one LazyFrame (df.lazy())
  │
  ├─ .assign("USUBJID", source=...)  →  plan + with_columns(USUBJID)
  ├─ .assign("SEX", ct=...)          →  plan + with_columns(SEX)
  ├─ .explain()                      →  prints the plan, the chain continues
  └─ .to_frame()                     →  plan.collect(): one Polars query
```

Each verb adds one step to the plan of one LazyFrame. Nothing runs until
`to_frame()`. Polars then optimises the full plan and runs it once. The steps
run in the order of the chain.

### What is lazy, and what checkpoints

Some verbs must collect before the chain continues: a window needs a real
column, and a cross-domain join needs the pinned frame. The chain does not
break at these verbs. Fleet wraps the collected frame again and continues. Each
checkpoint is one Polars `collect()`.

| Fully lazy (one pass) | Checkpoints (collect in the chain) |
| --------------------- | ---------------------------------- |
| `assign`, `case_when`, `derivation`, `recode`, `keep`, `source`, `ae_aerel`, `notsubmitted`; `duration` (numeric and ISO paths); `study_day` (in-frame `ref_col=`); `seq`; `select`; `merge`; SDTM `group_by`; `multiple_responses` | `date` (DTC paths: a check of the raw layout; DTM with time), `baseline` / `baseline_flag`, `study_day` with a pinned-domain join, `join_adsl`, `merge_adsl`, `whereclauses`, `first_date` / `last_date` / `count_events`, `pick`, `derive_summary_records` / `derive_locf_records` / `derive_param`, `atoxgr`, `transform`, `nodup`, `inspect`, `validate`, frame-kind `@derivation`, multi-column `flag(criteria="exists")` |

`.explain()` prints the Polars logical plan and collects nothing. `.inspect()`
forces one checkpoint and logs the schema, the shape and the first rows.

---

## SDTM verbs at a glance

| Verb                                       | Purpose                                |
| ------------------------------------------ | -------------------------------------- |
| `assign(target, source=)`                  | Copy raw column                        |
| `assign(target, value=)`                   | Constant literal for all rows          |
| `assign(target, source=, ct=, ct_map=)`    | Copy + validate/recode through a codelist |
| `case_when(target, when=, else_=)`         | Multi-branch conditional               |
| `date(target, source=)`                    | Normalise to ISO 8601 date or datetime |
| `derivation(target, expression=)`          | Arbitrary `pl.Expr`                    |
| `merge(dataset, on=, keep=)`               | Join a reference dataset               |
| `to_frame()`                               | Materialise                            |

---

## ADaM verbs at a glance

| Verb                                        | Purpose                                   |
| ------------------------------------------- | ----------------------------------------- |
| `source(*targets)`                          | Variadic pass-through column(s)           |
| `derivation(target, expression=)`           | Arbitrary `pl.Expr`                       |
| `assign(target, value=)`                    | Constant literal                          |
| `date(target, source=)`                     | Parse DTC → Date/Datetime with imputation |
| `duration(target, start=, end=)`            | CDISC study day / elapsed time            |
| `flag(target, criteria=, by=)`              | Per-group boolean flag                    |
| `baseline(target, aval=, baseline_flag=, by=)` | Carry baseline AVAL within groups      |
| `chg(target, aval, base)`                   | Change from baseline                      |
| `pchg(target, aval, base)`                  | Percent change from baseline              |
| `bmi(target, weight, height)`               | Body Mass Index                           |
| `nrind(target, value, low, high)`           | Normal range indicator (LOW/NORMAL/HIGH)  |
| `on_treatment(target, adt, trtsdt, trtedt)` | On-treatment flag                         |
| `shift(target, baseline_cat, post_cat)`     | Categorical shift string                  |
| `bsa(target, weight, height, method)`       | Body Surface Area (4 methods)             |
| `map(target, systolic, diastolic)`          | Mean Arterial Pressure                    |
| `qtc(target, qt, rr, method, rr_unit)`      | Corrected QT (QT in ms, RR in ms by default) |
| `derive_summary_records(by, ...)`           | Aggregate by group, append summary rows   |
| `derive_locf_records(dataset_ref, by, order_by, ...)` | Add LOCF records for the expected visits |
| `derive_param(by=, set_values_to=, ...)`    | Derive a new parameter and append as rows |
| `to_frame()`                                | Materialise                               |

---

## ADSL verbs at a glance

| Verb                                                | Purpose                                            |
| --------------------------------------------------- | -------------------------------------------------- |
| `source(target)`                                    | Pass-through column                                |
| `first_date(target, from_dataset, date_col, where)` | Earliest event date per subject                    |
| `last_date(target, from_dataset, date_col, where)`  | Latest event date per subject                      |
| `duration(target, start, end)`                      | Elapsed days / duration                            |
| `flag(target, criteria)`                            | `"Y"` flag (expression, first/last/max/min/exists) |
| `count_events(target, from_dataset, where)`         | Event count per subject                            |
| `age_years(target, age_col, age_unit_col)`          | Unit-aware age conversion to years                 |
| `derive_period(periods=)`                           | Subperiod/Phase variables (APxxSDT, etc.)          |
| `to_frame()`                                        | Materialise                                        |

---

## OCCDS verbs at a glance

| Verb                                          | Purpose                                                    |
| --------------------------------------------- | ---------------------------------------------------------- |
| `source(target)`                              | Pass-through column                                        |
| `flag(target, criteria=, by=)`                | `"Y"` flag (max/min/first/last/exists/expression)           |
| `flag_first(target, order_by=, by=)`          | Flag the first record in each `by` group                   |
| `flag_exists(target, from_dataset=, on=)`     | `"Y"` when a matching record exists in another dataset      |
| `to_frame()`                                  | Materialise                                                |

---

## StudyContext — workspace initialisation

The recommended way to start a new study is the **bootstrapping pipeline** via
the Fleet CLI:

```bash
fleet init cfg --study-id STUDY01 --company "Acme Pharma" \
  --domains DM,AE,VS,EX --adam-datasets ADSL,ADVS --root ./studies/STUDY01
fleet init define --config ./studies/STUDY01/study_config.yaml  # queries CDISC Library IG → define.yaml
fleet init ct     --config ./studies/STUDY01/study_config.yaml  # reads define.yaml → codelists.py
```

!!! note
    When `--root` points to a non-current directory, pass `--config <root>/study_config.yaml`
    to `init define` and `init ct`, or `cd` into the root directory before running them.

See the [CLI Reference](../getting-started/cli.md) for full details.

`StudyContext.init()` can also be used programmatically — it creates the folder
tree and writes `study_config.yaml`. Define specs and codelists are produced by
the subsequent pipeline steps (`fleet init define`, `fleet init ct`).

```python
from fleet import StudyContext, load_study_context
from fleet.core.study_context import ADAMConfig, SDTMConfig
from pathlib import Path

# ── Once, when starting a new study ──────────────────────────────────────
ctx = StudyContext.init(
    "./studies/STUDY01",
    study_id="STUDY01",
    company="Acme Pharma",
    sdtm=SDTMConfig(ig_version="3-4", domains=["DM", "AE", "VS", "EX"]),
    adam=ADAMConfig(ig_version="1-1", datasets=["ADSL", "ADVS"]),
)

# ── Every subsequent session ──────────────────────────────────────────────
ctx = load_study_context(Path("./studies/STUDY01/study_config.yaml"))
```

| Outcome                    | Behaviour                                                      |
| -------------------------- | -------------------------------------------------------------- |
| Directories already exist  | Silently skipped (`mkdir -p` semantics)                        |
| `study_config.yaml` exists | Raises `StudyConfigError` — use `load_study_context()` instead |
