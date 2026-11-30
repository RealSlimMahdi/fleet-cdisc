# Custom Validation Rules

Custom rules are Fleet's **extension mechanism for CORE** — start with
[Validation with CORE](validation-core.md) for the base engine setup and the
official rule sets. When the standard CDISC CORE conformance rules do not
cover a study-specific requirement — a sponsor SOP constraint, an FDA
Technical Conformance Guide (TCG) gap, a protocol-specific range check, or
ADaM checks while the official ADaMIG rule set remains unpublished — you
author **custom rules** and run them next to the official rules.

A custom rule is one of two kinds, and both can be in the same directory:

| Kind | File | Runs in | Use it for |
| ---- | ---- | ------- | ---------- |
| CORE rule | `<ID>.yaml` | the CORE engine (`-lr`) | a rule that you want in the CORE rule language, for example to contribute it to CDISC |
| [SQL rule](#sql-rules) | `<ID>.sql` | Fleet, on Polars SQL | a rule that you can write as a `PROC SQL` step: a condition, a join of two domains, a count per subject |

## Official and custom rules both run

CORE runs only the `-lr` rules when it gets a rules directory: one AE file
ran 430 official rules without `-lr` and only the 2 custom rules with it. So
Fleet runs the engine twice per standard when custom rules are set:

1. one run without `-lr`: the official CDISC rules,
2. one run with `-lr`: the custom rules only.

The findings of both runs join into one report per dataset. Each finding
names its source, `official` or `custom`:

```text
1. [CORE-000718] (official) AESTDTC falls after  AEENDTC.
2. [FLEET-AE-001] (custom) AESEV is missing for a serious AE
```

The source is also on `ValidationIssue.source`, in the HTML reports, and in
the MCP `fleet_validate` output. Without custom rules, the engine runs once
per standard.

---

## When to write custom rules

- **Sponsor SOPs** require checks not covered by CDISC CORE (e.g. mandatory SUPPQUAL variables).
- **FDA TCG requirements** that have not yet been formalised as CORE rules.
- **Protocol-specific constraints** such as custom reference ranges, visit windows, or dose limits.
- **Interim quality gates** during study setup before official validation.

---

## Quick start

### 1. Configure the custom rules directory

In your `study_config.yaml`, set the `custom_rules` path:

```yaml
validation:
  custom_rules: metadata/custom_rules  # directory for your .yaml rule files
```

`fleet init cfg` sets this up by default. The engine loads **all `.yaml` files** in this
directory, and Fleet runs **all `.sql` files** in it (see [SQL rules](#sql-rules)).

### 2. Scaffold a new rule

```bash
# Auto-increments ID: FLEET-AE-001, FLEET-AE-002, …
uv run fleet add-rule --domain AE --description "AESEV must be populated when AESER = Y"

# Custom prefix
uv run fleet add-rule --domain AE --prefix ACME --description "Severity required for serious AEs"

# Explicit ID (skips auto-increment)
uv run fleet add-rule --domain VS --id ACME-VS-010 --description "VSORRES range check"

# Output to a specific directory (overrides study_config)
uv run fleet add-rule --domain AE --description "Custom check" --output ./my_rules/
```

### 3. Edit the Check block

Open the generated YAML and fill in your validation logic in the `Check:` section:

```yaml
Check:
  all:
    - name: AESER
      operator: equal_to
      value: "Y"
      value_is_literal: true
    - name: AESEV
      operator: empty
```

### 4. Run validation

```python
# Inline in a pipeline: inside the study, validation.custom_rules applies
ae = raw_df.sdtm.assign("DOMAIN", value="AE").validate("AE").to_frame()

# Or name the directory explicitly
ae = (
    raw_df.sdtm.assign("DOMAIN", value="AE")
    .validate("AE", custom_rules="metadata/custom_rules")
    .to_frame()
)

# Or via the ValidationService
from fleet.validation.service import ValidationService

svc = ValidationService()
result = svc.validate_sdtm(ae, domain="AE", version="3.4", custom_rules="metadata/custom_rules")
result.print_report()
```

A relative rules path is relative to the working directory, as the dataset
path is. Fleet resolves it before the engine starts in its own folder.

### 5. Read the rule counts

The custom rules run in their own engine run. The report counts what that
run did with the rules, apart from the data findings:

```text
Rules (engine run, custom): 1 executed, 1 skipped, 1 could not run, 1 not loaded
```

`fleet validate` and the HTML report also name the rules:

```text
Rule problems in the sdtmig engine run (not data findings; exit code kept):
  Could not run (custom): FLEET-AE-002 (Rule contains invalid operator)
  Not loaded (custom): broken.yaml
```

- **Could not run**: the engine reports `EXECUTION_ERROR` for the rule, for
  example an unknown operator. The reason comes from the engine.
- **Not loaded**: a YAML file that does not parse, or a rule ID that is
  absent from the engine report.
- **Skipped**: the engine skips a rule when no dataset is in its scope, or
  when a variable the rule names is absent from the dataset. This is correct
  for a permissive variable that was not collected, so a skip is counted,
  never listed. Check the variable names of a rule that you expect to run.

Rule problems do not change the status or the exit code. A true finding is
always kept, whatever its message says.

---

## SQL rules

A SQL rule is one `.sql` file. Its `SELECT` returns the records that break
the rule, as a `PROC SQL` step does. CORE has no SQL rule type (the proposal
is open upstream), so Fleet runs these rules itself, with Polars SQL, after
the engine runs (ADR-0078).

### 1. Scaffold the file

```bash
uv run fleet add-rule --sql --domain AE --prefix ACME \
    --description "AESEV is missing for a serious AE"
```

This writes `ACME-AE-001.sql` in the custom rules directory. SQL and YAML
rules share one sequence of IDs, so an ID names one rule.

### 2. Write the SELECT

```sql
-- id: ACME-AE-001
-- message: AESEV is missing for a serious AE
-- datasets: AE

SELECT USUBJID, AESEQ, AESER, AESEV
FROM ae
WHERE AESER = 'Y'
  AND AESEV IS NULL
```

The header is the block of `--` comment lines at the top of the file:

| Key | Required | Meaning |
| --- | -------- | ------- |
| `id` | yes | The rule ID. The file name must be `<id>.sql`. |
| `message` | yes | The message of each finding. |
| `datasets` | yes | The datasets that the query reads, with a comma between them. The first one owns the findings. |
| `description` | no | A longer text for the reader of the file. |

A comment line of the form `-- word: text` is a header key. Fleet refuses
a key that it does not know (`-- mesage:`), so that a typing error cannot
hide a message. Other comment lines are free text.

The rules for the query:

- **One `SELECT`** (or `WITH ... SELECT`). Fleet refuses another statement
  and a function that reads a file (`read_csv(...)`): a rule reads only the
  datasets of the run.
- **The tables are the datasets of `datasets`**, in lower or upper case
  (`ae` or `AE`). Column names are as in the dataset (`AESEV`, not `aesev`).
- **Blank text is NULL**, as in SAS. `AESEV IS NULL` finds an AESEV that is
  null, empty, or only spaces. Do not write `AESEV = ''`: it finds nothing.
- **Return the columns that locate the record**: `USUBJID` and the `--SEQ`
  variable of the first dataset. Each other column that you return is shown
  with its value in the report.

### 3. Join a second dataset

Name each dataset in `datasets`, then join:

```sql
-- id: ACME-AE-002
-- message: The subject of an AE record is not in DM
-- datasets: AE, DM

SELECT ae.USUBJID, ae.AESEQ, ae.AETERM
FROM ae
LEFT JOIN dm ON ae.USUBJID = dm.USUBJID
WHERE dm.USUBJID IS NULL
```

The findings belong to AE, the first dataset. Run this rule with a sweep
(`fleet validate`), which gives all the datasets of the standard to the
rules. The verb `.validate("AE")` gives one dataset, so the rule could not
run there, and the report says: `the dataset DM is not in this run`.

Polars SQL has joins, `GROUP BY ... HAVING`, `EXISTS`, `IN (SELECT ...)`,
`WITH`, `CASE`, `LIKE`, and window functions such as
`LAG(...) OVER (PARTITION BY USUBJID ORDER BY VISITNUM)`. The
[Polars SQL reference](https://docs.pola.rs/api/python/stable/reference/sql/index.html)
lists the functions.

### 4. Check, then run

```bash
uv run fleet check-rule metadata/custom_rules/ACME-AE-001.sql
uv run fleet validate
```

`fleet check-rule` checks the header, that the query is one `SELECT`, the
SQL syntax, and that each table is in `datasets`. It has no data, so it
does not check the column names: an unknown column shows when the rule
runs. `fleet check` makes the same checks on every rule file.

The findings are in the same report as the CORE findings, with the source
`custom`:

```text
Rules (engine run, official): 114 executed, 400 skipped, 48 could not run
Rules (SQL run, custom): 2 executed, 0 skipped, 0 could not run, 0 not loaded
...
12. [ACME-AE-001] (custom) AESEV is missing for a serious AE
   Variable: AESER, AESEV
   Occurrences: 2
```

The HTML report (`fleet validate --report`) shows each record:
`S1-001 seq 1: Y, (missing)`.

The count line of the SQL run reads as the line of an engine run:

- **Skipped**: the first dataset of the rule is not in the run.
- **Could not run**: another dataset of the rule is not in the run, or the
  query failed (an unknown column). The message gives the reason.
- **Not loaded**: Fleet cannot read the file (a header key is missing or
  unknown, or the query is not one `SELECT`). The message gives the reason.

### Limits

- The validation still needs the CORE engine to start, because the
  official rules run first.
- A finding of a SQL rule has no row number: a query can return grouped
  records.
- The SQL dialect is that of Polars. When CORE gets a SQL rule type, a
  rule may need an edit.

---

## Rule anatomy

A custom rule follows the same YAML schema as CDISC CORE rules. Here is an annotated example:

```yaml
Core:
  Id: FLEET-AE-001          # Unique ID (auto-generated by fleet add-rule)
  Status: Draft
  Version: "1"

Rule Type: Record Data       # Record-level check

Scope:
  Classes:
    Include: [ALL]           # Every class; Domains below sets the scope
  Domains:
    Include: [AE]            # Restrict to the AE domain

Check:                       # The validation logic (what you write)
  all:
    - name: AESER
      operator: equal_to
      value: "Y"
      value_is_literal: true
    - name: AESEV
      operator: empty

Outcome:
  Message: >-
    AESEV is empty for a record where AESER = 'Y'. Serious adverse events
    must have severity documented.
  Output Variables: [USUBJID, AETERM, AESER, AESEV]

Description: >-
  AESEV must be populated when AESER = 'Y'.

Authorities:
  - Organization: Fleet
    Standards:
      - Name: SDTMIG
        Version: "3.4"
        References:
          - Origin: Sponsor SOP
            Rule Identifier:
              Id: FLEET-AE-001
              Version: "1"
            Version: "1"
    Category:                # Required for a sponsor (custom) organization
      Purpose: Sponsor SOP compliance
      Keywords: [AE]

Sensitivity: Record
Executability: Fully Executable
```

---

## The check DSL

CDISC CORE rules use a JSON/YAML check DSL built from composable operators:

| Combinator | Meaning                             |
| ---------- | ----------------------------------- |
| `all`      | All conditions must be true (AND)   |
| `any`      | At least one condition is true (OR) |
| `not`      | Negates the enclosed condition      |

Each leaf condition specifies a **variable name**, an **operator**, and optionally a **value**:

```yaml
Check:
  all:
    - name: AESEV
      operator: is_contained_by
      value: ["MILD", "MODERATE", "SEVERE"]
    - name: AESER
      operator: equal_to
      value: "Y"
      value_is_literal: true
```

### Available operators

| Operator | Description |
|----------|-------------|
| `equal_to` | Exact match |
| `not_equal_to` | Not equal |
| `empty` | Variable is null/blank |
| `non_empty` | Variable has a value |
| `less_than` / `greater_than` | Numeric/date comparison |
| `less_than_or_equal_to` / `greater_than_or_equal_to` | Inclusive comparison |
| `contains` / `does_not_contain` | Substring check |
| `is_contained_by` | Value is in a list |
| `starts_with` / `ends_with` | Prefix/suffix check |
| `matches_regex` | Regex pattern match |
| `date_less_than` / `date_greater_than` | Date comparison |

For the full operator reference, see the [CDISC CORE Rule Editor](https://rule-editor.cdisc.org/).

---

## Configuration and resolution order

Fleet resolves custom rules from multiple sources. The first match wins:

1. **Explicit `custom_rules=` parameter** on `.validate()` or `ValidationService` methods.
2. **`validation.custom_rules`** in `study_config.yaml` (team-wide default). The
   `.validate()` verb finds the study config from the working directory.
3. **None** — no custom rules are loaded.

A directory that does not exist is refused before the engine starts: the
verb raises `ValidationSetupError`. The report header shows the directory
used and its source.

---

## Storing custom rules

Place custom rule files in the configured directory (default: `metadata/custom_rules/`):

```
my_study/
  study_config.yaml
  metadata/
    custom_rules/          ← Your sponsor-specific rules (all .yaml and .sql files loaded)
      FLEET-AE-001.yaml
      FLEET-AE-002.yaml
      ACME-AE-003.sql
      ACME-VS-001.yaml
    sdtm/
      rules/               ← CDISC CORE rules (from fleet init rules)
    adam/
      rules/
```

Commit the directory to VCS so the complete rule inventory is versioned alongside the study.

---

## ID naming convention

| Pattern | Example | Owner |
|---------|---------|-------|
| `CORE-XXXXXX` | `CORE-000001` | CDISC (official — never reuse) |
| `<COMPANY>-<DOMAIN>-<NNN>` | `ACME-AE-001` | Your organisation |
| `FLEET-<DOMAIN>-<NNN>` | `FLEET-DM-003` | Default prefix |

The `--prefix` flag on `fleet add-rule` controls the prefix. Auto-increment scans existing
rules in the target directory to determine the next available sequence number.

### Uniqueness guarantee

`fleet add-rule` checks all existing `.yaml`, `.yml` and `.sql` files in the target directory.
It refuses to create a rule if the rule ID or the file name already exists, so it never replaces
a file. The engine loads `.yml` files too. `fleet check` fails when two rule files hold the
same rule ID: the engine keeps only one of two YAML rules, and the findings of a YAML rule and
a SQL rule with one ID cannot be told apart.

`fleet check-rule` fails on a scaffold whose `Check` block still holds the placeholder
`VARIABLE_NAME`. The scaffold has no `yaml-language-server` line, because that path is
specific to one machine. `fleet add-rule` prints the line, and you can add it for schema
completion in your editor.

---

## Validating rule schema locally

Before running rules through the engine, you can validate them against the vendored CDISC
JSON Schema:

```python
import json
import yaml
from jsonschema import Draft202012Validator
from pathlib import Path

schema_path = Path("src/fleet/validation/schemas/cdisc_rule_schema.json")
schema = json.loads(schema_path.read_text())

with open("metadata/custom_rules/FLEET-AE-001.yaml") as f:
    rule = yaml.safe_load(f)

validator = Draft202012Validator(schema)
errors = list(validator.iter_errors(rule))
# errors == [] means the rule is schema-valid
```

---

## Contributing upstream

If your custom rule addresses a gap that would benefit the broader CDISC community, consider contributing it back via the [CDISC Rule Editor](https://rule-editor.cdisc.org/) or the CORE GitHub repository.
