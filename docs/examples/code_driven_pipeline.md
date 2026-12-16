# Code-Driven Pipeline (DM to ADAE)

This page builds the CDISCPILOT01 datasets in Python only: SDTM DM, AE and VS,
then ADaM ADSL, ADVS and ADAE. Each dataset is one chain of namespace verbs.
The same verbs and arguments go in a `define.yaml` for the spec-driven path:
see [How define.yaml Works](../concepts/define-yaml.md).

The test suite runs the code blocks of this page, so the chains stay correct.

## 1. Load the raw data

<!-- docs:no-run: reads the raw files of a study -->

```python
from pathlib import Path

from fleet import load_raw_data

dm_raw = load_raw_data(Path("data/raw/dm_raw.csv")).collect()
ae_raw = load_raw_data(Path("data/raw/ae_raw.csv")).collect()
vs_raw = load_raw_data(Path("data/raw/vs_raw.csv")).collect()
```

The paths are those of your study's raw files. The repository ships no raw data.
`load_raw_data` takes a `pathlib.Path` and returns a `pl.LazyFrame`. Call
`.collect()` to get a `pl.DataFrame`. It also accepts a URL, or a Parquet, XPT or
SAS path. In a study workspace, take the folder from the study context:
`load_study_context("study_config.yaml").raw_data_dir / "dm_raw.csv"`.

## 2. SDTM DM

The CDISCPILOT01 raw demographics file has these columns:

```
patient_number, site_id, age, sex, race, ethnic,
arm_code, arm_description, first_dose_date, last_dose_date, informed_consent_date
```

`assign` is the one assignment verb: `source=` copies a column, `value=` sets a
literal, and `ct=` / `ct_map=` add controlled-terminology checks and decodes.
`case_when` is the one conditional verb.

```python
import fleet
import polars as pl
from examples.cdiscpilot01.sdtm.codelists import SEX, RACE, ETHNIC

dm = (
    dm_raw.sdtm.assign("STUDYID", value="CDISCPILOT01")
    .assign("DOMAIN", value="DM")
    .assign("USUBJID", source="patient_number")
    .assign("SUBJID", source="patient_number")
    .derivation("SITEID", expression="pl.col('site_id').cast(pl.String)")
    .assign("AGE", source="age")
    .assign("AGEU", value="YEARS")
    .assign("SEX", source="sex", ct=SEX, ct_map={"F": "F", "M": "M"})
    .assign(
        "RACE",
        source="race",
        ct=RACE,
        ct_map={
            "WHITE": "WHITE",
            "BLACK OR AFRICAN AMERICAN": "BLACK OR AFRICAN AMERICAN",
        },
    )
    .assign(
        "ETHNIC",
        source="ethnic",
        ct=ETHNIC,
        ct_map={
            "HISPANIC OR LATINO": "HISPANIC OR LATINO",
            "NOT HISPANIC OR LATINO": "NOT HISPANIC OR LATINO",
        },
    )
    .case_when(
        "ARMCD",
        when=[
            {"condition": pl.col("arm_code") == "Pbo", "value": "PBO"},
            {"condition": pl.col("arm_code") == "Xan_Lo", "value": "XAN_LO"},
            {"condition": pl.col("arm_code") == "Xan_Hi", "value": "XAN_HI"},
        ],
    )
    .assign("ARM", source="arm_description")
    # One arm per subject in the raw data: the actual arm takes the same codes.
    .case_when(
        "ACTARMCD",
        when=[
            {"condition": pl.col("arm_code") == "Pbo", "value": "PBO"},
            {"condition": pl.col("arm_code") == "Xan_Lo", "value": "XAN_LO"},
            {"condition": pl.col("arm_code") == "Xan_Hi", "value": "XAN_HI"},
        ],
    )
    .assign("ACTARM", source="arm_description")
    .date("RFSTDTC", source="first_dose_date")
    .date("RFENDTC", source="last_dose_date")
    .date("RFICDTC", source="informed_consent_date")
    .to_frame()
)

print(dm.select("STUDYID", "DOMAIN", "USUBJID", "SEX", "RACE", "ARMCD", "RFSTDTC"))
```

The old verb spellings (`assign_no_ct`, `assign_ct`, `hardcode_ct`,
`if_then_else`, ...) are removed. `fleet migrate <files...> --write` rewrites an
old script.

## 3. SDTM AE

The CDISCPILOT01 raw adverse events file has:

```
patient_number, ae_term, ae_start_date, ae_end_date,
ae_severity, ae_serious, ae_outcome, ae_action_taken, ae_relationship
```

```python
ae = (
    ae_raw.sdtm.assign("STUDYID", value="CDISCPILOT01")
    .assign("DOMAIN", value="AE")
    .assign("USUBJID", source="patient_number")
    .assign("AETERM", source="ae_term")
    .date("AESTDTC", source="ae_start_date")
    .date("AEENDTC", source="ae_end_date")
    .assign("AESEV", source="ae_severity")
    .assign("AESER", source="ae_serious")
    .assign("AEOUT", source="ae_outcome")
    .assign("AEACN", source="ae_action_taken")
    .ae_aerel("AEREL", source="ae_relationship")
    .to_frame()
)
```

## 4. SDTM VS

The CDISCPILOT01 raw vital signs file has:

```
patient_number, site_number, vstestcd, vstest, vsorres, vsorresu, vsdtc, vsdy
```

```python
vs = (
    vs_raw.sdtm.assign("STUDYID", value="CDISCPILOT01")
    .assign("DOMAIN", value="VS")
    .assign("USUBJID", source="patient_number")
    .assign("VSTESTCD", source="vstestcd")
    .assign("VSTEST", source="vstest")
    .assign("VSORRES", source="vsorres")
    .assign("VSORRESU", source="vsorresu")
    .derivation("VSSTRESN", expression="pl.col('vsorres').cast(pl.Float64, strict=False)")
    .assign("VSSTRESU", source="vsorresu")
    .date("VSDTC", source="vsdtc")
    .nodup(subset=["USUBJID", "VSTESTCD", "VSDTC"])
    .to_frame()
)
```

## 5. ADaM ADSL

ADSL starts from SDTM DM. It takes the treatment dates from EX and the event
counts from AE.

### EX and DS

This page makes EX and DS from DM, so that it needs no more raw files. In a
study, derive EX from the raw exposure data.

```python
# Synthesise EX from DM dates (in production, derive EX from raw exposure data)
ex = (
    dm.sdtm.assign("USUBJID", source="USUBJID")
    .assign("EXSTDTC", source="RFSTDTC")
    .assign("EXENDTC", source="RFENDTC")
    .assign("EXDOSE", value=54.0)
    .to_frame()
)

# Synthesise DS from DM (disposition events)
ds = (
    dm.sdtm.assign("USUBJID", source="USUBJID")
    .assign("DSCAT", value="DISPOSITION EVENT")
    .assign("DSDECOD", value="COMPLETED")
    .assign("DSSTDTC", source="RFENDTC")
    .to_frame()
)
```

### The ADSL chain

The shared verbs (`assign`, `case_when`, `merge`, `flag`, `duration`, ...) are on
every ADaM sub-namespace. So the full ADSL derivation is one chain. `source()`
carries many columns in one call. `merge()` is the one join verb.

```python
adsl = (
    dm.adam.adsl
    # ── Demographics from DM (variadic carry-through) ──
    .source(
        "STUDYID",
        "USUBJID",
        "SUBJID",
        "SITEID",
        "AGE",
        "AGEU",
        "SEX",
        "RACE",
        "ETHNIC",
        "ARM",
        "ARMCD",
        "ACTARM",
        "ACTARMCD",
    )
    # ── Treatment variables ──
    .assign("TRT01P", source="ARM")
    .assign("TRT01A", source="ACTARM")
    # ── Study dates ──
    .source("RFSTDTC", "RFENDTC", "RFICDTC")
    # ── Treatment dates from EX ──
    .first_date("TRTSDT", from_dataset=ex, date_col="EXSTDTC")
    .last_date("TRTEDT", from_dataset=ex, date_col="EXENDTC")
    # ── Treatment duration ──
    .duration("TRTDURD", start="TRTSDT", end="TRTEDT")
    # ── Disposition ──
    .last_date(
        "EOSDT",
        from_dataset=ds,
        date_col="DSSTDTC",
        where='(pl.col("DSCAT") == "DISPOSITION EVENT") & (pl.col("DSDECOD") != "SCREEN FAILURE")',
    )
    .first_date(
        "RANDDT", from_dataset=ds, date_col="DSSTDTC", where='pl.col("DSDECOD") == "RANDOMIZED"'
    )
    # ── Age grouping ──
    .case_when(
        "AGEGR1",
        when=[
            {"condition": "pl.col('AGE') < 18", "value": "<18"},
            {"condition": "pl.col('AGE') <= 64", "value": "18-64"},
            {"condition": "pl.col('AGE') > 64", "value": ">64"},
        ],
        else_="Missing",
    )
    # ── Population flags: never blank (ADaMIG 1.3), so non-members get "N" ──
    # Treated = a dose record in EX. The SAP decides; the admiral template also
    # counts a placebo dose of 0 (EXDOSE = 0 with PLACEBO in EXTRT).
    .flag("SAFFL", criteria='pl.col("TRTSDT").is_not_null()', false_value="N")
    # All randomised subjects: a screen failure has a null ARMCD (SDTMIG 3.4).
    .flag("ITTFL", criteria='pl.col("ARMCD").is_not_null()', false_value="N")
    # ── AE counts ──
    .count_events("NUMAE", from_dataset=ae)
    .count_events("NUMSAE", from_dataset=ae, where='pl.col("AESER") == "Y"')
    .to_frame()
)

print(adsl.select("USUBJID", "TRT01P", "TRTSDT", "TRTDURD", "SAFFL", "NUMAE"))
```

## 6. ADaM ADVS

ADVS is a BDS (Basic Data Structure) dataset from SDTM VS.

The baseline derivation is **one unbroken chain**. `flag` writes `ABLFL`,
`baseline` reads it to make `BASE`, and `chg` / `pchg` read `BASE`, all in the
same chain. Fleet collects internally where a window function needs a real
column, and continues the chain on the result. You write no intermediate
`.to_frame()` call, so the lineage stays complete.

```python
# Join treatment start date from ADSL
_trtsdt_map = adsl.select("USUBJID", "TRTSDT")

advs = (
    vs_raw.adam.assign("STUDYID", value="CDISCPILOT01")
    .assign("USUBJID", source="patient_number")
    .assign("PARAMCD", source="vstestcd")
    .assign("PARAM", source="vstest")
    .assign("AVALU", source="vsorresu")
    .derivation("AVAL", expression="pl.col('vsorres').cast(pl.Float64, strict=False)")
    .date("ADT", source="vsdtc")
    # Join TRTSDT for study day calculation
    .merge(_trtsdt_map, on="USUBJID")
    .duration("ADY", start="TRTSDT", end="ADT")
    # Baseline flag: the last pre-dose record (vsdy <= 0) per subject and parameter
    .flag(
        "ABLFL",
        criteria="last",
        order_by="ADT",
        where='pl.col("vsdy") <= 0',
        by=["USUBJID", "PARAMCD"],
    )
    # BASE = AVAL where ABLFL == "Y" — reads the flag written one line up
    .baseline("BASE", aval="AVAL", baseline_flag="ABLFL", by=["USUBJID", "PARAMCD"])
    # CHG / PCHG read BASE — still the same chain
    .chg("CHG", aval="AVAL", base="BASE")
    .pchg("PCHG", aval="AVAL", base="BASE")
    .to_frame()
)

print(advs.select("USUBJID", "PARAMCD", "ADT", "AVAL", "ADY", "ABLFL", "BASE", "CHG"))
```

### Do I ever need an intermediate `.to_frame()`?

No, not for the `flag → baseline → chg` dependency above. The test suite runs
this chain, so it cannot break without notice. Call `.to_frame()` only when you
need a plain `pl.DataFrame` for code that is not Fleet code: a `select`, a
Polars join, an export writer. `baseline`, `chg` and `pchg` collect internally
(see [Lazy evaluation](../concepts/pipeline.md#lazy-evaluation)). That is the
work of Fleet, and it does not break the chain.

## 7. ADaM ADAE with OCCDS verbs

The shared verbs and the OCCDS verbs are on one namespace. So the join, the
standard derivations and the occurrence flags run in one `df.adam.occds` chain.

```python
# Lookup columns from ADSL for enrichment
_adsl_lookup = adsl.select("USUBJID", "TRTSDT", "TRTEDT", "TRT01P", "AGE", "SEX", "SAFFL")

adae = (
    ae.adam.occds.merge(_adsl_lookup, on="USUBJID")
    .assign("STUDYID", value="CDISCPILOT01")
    .source("USUBJID", "AETERM", "AESTDTC", "AEENDTC", "AESEV", "AESER", "AEREL", "AEOUT", "AEACN")
    # Partial dates as in admiral ad_adae.R: the start gets the first day but not
    # before TRTSDT, the end gets the last day. The SAP decides the rule.
    .date("ASTDT", source="AESTDTC", min_date="TRTSDT")
    .date("AENDT", source="AEENDTC", impute="last")
    .duration("ADY", start="TRTSDT", end="ASTDT")
    # OCCDS-specific verbs — same chain; the SAP decides the window after the last dose
    .treatment_emergent(
        "TRTEMFL",
        start_date="ASTDT",
        end_date="AENDT",
        trtsdt="TRTSDT",
        trtedt="TRTEDT",
        end_window=0,
    )
    .recode("AESEVN", source="AESEV", recode_map={"MILD": 1, "MODERATE": 2, "SEVERE": 3})
    .flag("ANL01FL", criteria="max", value_col="AESEVN", by=["USUBJID", "AETERM"])
    .seq("ASEQ", by=["USUBJID"])
    .to_frame()
)

print(adae.select("USUBJID", "AETERM", "TRTEMFL", "AESEVN", "ASEQ"))
```

## Where to go next

- The same datasets from a spec: [How define.yaml Works](../concepts/define-yaml.md)
- A study workspace from raw files to Define-XML: [Multi-Domain Pipeline](full_pipeline.md)
- Tables from these datasets: [TLG from a Spec](tlg_pipeline.md)
- Save the datasets as XPT or Dataset-JSON: [Exporting Datasets](../concepts/exports.md)
