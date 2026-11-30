# SQL rules run in Fleet, on Polars SQL

A custom rule in the CORE rule language is hard to write for a statistical programmer: a check of two variables needs about 55 lines of YAML (`SDTMCHK-AE-003.yaml`), and the tracker of the sdtmchecks port marks 20 checks as not expressible in that language (for example a filter on partial text, a visit order that leaves records out, a join of four domains). We wanted the programmer to write such a rule as a `PROC SQL` step. CORE 1.0.0 has no SQL rule type: the upstream issues that propose one (cdisc-rules-engine #1339 to #1344) are open, and no release holds the code. We decided that Fleet runs SQL rules itself.

## The decision

- **A SQL rule is one `.sql` file in the custom rules directory.** A comment header gives `id`, `message` and `datasets`. The body is one `SELECT` that returns the records that break the rule. The file name is the rule ID.
- **Fleet runs the rule in its own process, on Polars SQL**, after the engine runs. Each dataset of `datasets` is a table. The findings join the same report with the source `custom`, and the SQL run has its own count line (`Rules (SQL run, custom): ...`).
- **The CORE YAML rules stay.** Both kinds can be in one directory. The engine reads the YAML files and Fleet reads the `.sql` files. `fleet add-rule`, `fleet check-rule` and `fleet check` accept both, and the two kinds share one sequence of rule IDs.

## Decisions a reader would not expect

- **Blank text is NULL in a SQL rule.** Standard SQL says that `''` is not NULL, so `AESEV IS NULL` does not find a blank AESEV. A SAS programmer expects that it does, and the CORE `empty` operator finds it. Fleet reads a text value that is empty or holds only spaces as NULL before the rule runs. A rule cannot tell a blank value from a null value. (Decided by Mahdi, 30 November 2026.)
- **The first dataset of `datasets` owns the findings.** A rule that joins AE with DM reports AE records. `USUBJID` and the `--SEQ` column of that dataset locate the record; each other returned column is a checked variable, shown with its value.
- **A rule reads only the tables that its header names.** A table that is not in `datasets` is refused by `fleet check-rule`. So the header is the full list of what the rule reads.
- **A rule is one `SELECT` and reads no file.** Polars SQL accepts `DELETE`, `UPDATE` and `read_csv('/path')`, and Polars 2.2 also accepts `COPY ae TO '/path'`, which writes a file. Fleet accepts a query only when it starts with `SELECT` or `WITH`, and refuses a `read_...()` function, so that a validation reads only the datasets in its report header and writes nothing. Each rule runs on its own set of tables.
- **A rule whose first dataset is not in the run is skipped. A rule that lacks another dataset could not run**, and the report names that dataset. This is what the engine does for its rules: a single-dataset run cannot run a rule that joins two datasets.
- **A SQL rule file that cannot be read is "not loaded"**, with the reason (for example a header key with a typing error). It is a rule problem, not a finding, and it does not change the exit code. `fleet check` fails on it before a run.
- **Column names are checked when the rule runs**, not by `fleet check-rule`, because the check has no data. An unknown column is "could not run" and the message gives the columns of the dataset.

## Considered options

- **The CORE rule file with `Rule Type: SQL`**, the form that upstream issue #1339 proposes. Rejected: CDISC has not released the format, so the file would look official and could differ from the final format. SQL inside YAML also has no SQL colours in an editor.
- **Python: `fleet.sql_rule(...)` or an argument of `.validate()`.** Rejected: the reviewer must read Python, and `fleet validate` must import study code to find the rules.
- **DuckDB as the SQL engine**, as upstream plans for its first version. Rejected: Polars SQL ran the 24 rule patterns we tried (joins, `NOT EXISTS`, `GROUP BY ... HAVING`, a CTE, `LAG() OVER`) on Polars 1.44.2 and 2.2.0, and Fleet uses Polars only. A second data engine in the validation path is one more thing to qualify.
- **Give the SQL rules their own source name** in the report. Rejected: for the study, a SQL rule and a YAML rule are both custom rules. The count line names the runner.

## Consequences

- A SQL rule needs the CORE engine for the validation to start, as a YAML rule does, but the rule itself does not use the engine. A directory with SQL rules only gets no custom engine run.
- The SQL dialect is that of Polars. It is smaller than PostgreSQL, the engine that CDISC plans. A rule may need an edit when CORE gets its SQL rule type; Fleet will then need a way to move the files.
- A finding of a SQL rule has no row number, because a query can return grouped records.
- Table and column names are case-sensitive in Polars SQL. Fleet gives each table under its lower-case and upper-case name (`ae`, `AE`). Column names are as in the dataset.
