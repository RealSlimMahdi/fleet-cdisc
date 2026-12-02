# The lineage follows the frame

A program with several chains is the normal case, as a SAS program with several DATA steps. `to_frame()` returned a plain Polars frame, and the lineage stayed on the namespace that made it. A new `.adam` or `.sdtm` chain on that frame started with no lineage. After `adsl = dm.adam.bmi("BMIBL", ...).to_frame()`, the chain `adsl.adam.derivation("BMIGR1", ...)` gave a trail with BMIGR1 only, and `to_spec_yaml(predecessor=("DM", dm))` wrote BMIBL as a TODO stub: the programmer wrote its method by hand (QC report of 9 November 2026, LIN-F04, issue #218).

The requirement of 29 November 2026: the lineage is carried forward from one chain to the next, with no special verb if the design permits it, and it is immutable.

## The limit that Polars sets

A Polars frame has no place for metadata. Each operation that returns a frame (`filter`, `sort`, `join`, `with_columns`, `select`, `rename`, `head`, `clone`) returns a new object, and nothing of the first object goes to it. Fleet can thus know one thing with certainty: a frame object is, or is not, the object that `to_frame()` returned.

## The decision

- **`to_frame()` gives its lineage to the frame it returns.** Fleet keeps a `FrameLineage` for the frame object, in a registry that holds no reference to the frame: the entry goes when the frame goes. `write_parquet()` returns the same frame. A frame that a verb collects inside a chain gets no entry.
- **A new chain of the same standard on that frame continues the lineage.** The records of the earlier chain come first, then the records of the new chain. `trail()`, `to_spec_yaml()` and the define read them as the records of one long chain. The row steps, the pin reads and the frozen codelists are carried with the records. The pins are not carried: they are frames, not lineage. Pin again.
- **The lineage keeps the end of each chain.** Each `to_frame()` adds one `ChainEnd`: the dataset name that the chain gave itself (or none), the counts of records, pin reads and row steps, and the columns of the frame. A dataset boundary is always the end of a chain.
- **A record does not change.** `VariableNode` and `PinDependency` are frozen. A later chain adds records. A variable derived again has two records, in order. Two chains on one frame share the records of that frame and no later record. A pin read never changes a record of an earlier chain: it gets its own trail row.
- **A Polars operation loses the lineage, and `resume` gives it back.** `frame.adam.resume(earlier)` is the first verb of the chain. `earlier` is the earlier chain, or the frame that its `to_frame()` returned.
- **Fleet does not guess the parent of a frame.** It does not match column names, types or values to find an earlier chain. A wrong match writes a method in the define that did not make the data. A TODO stub is the safe result.
- **A column that native Polars added or changed gets a record of the verb `polars`.** When a chain starts with a carried lineage, Fleet compares the names and the types of the columns with those of the earlier chain. A new column, or a column with another type, gets the record, and `to_spec_yaml()` writes a TODO stub that says so. The earlier record stays in the trail.
- **The message for a lost lineage comes where the lineage is read.** Fleet cannot see a Polars step. In `to_spec_yaml(predecessor=...)`, the stub of a column that the predecessor does not hold names `.resume()`.
- **A dataset built on another dataset does not take its records.** The frame of ADAE carries the lineage of ADAE, and a chain on it can build ADTTE. The trail shows the full history of the frame. The define of ADTTE must show the ADAE variables as `origin: Predecessor`. Fleet finds where the dataset starts in two ways, takes the later place, and `to_spec_yaml`, `from_spec` and `PipelineDAG.inject_lineage` leave out the records before it:
    - after the last carried chain that has another dataset name (from `from_spec`, `.adam("ADAE")`, `assign("DOMAIN", ...)`, `.adsl` or `.tte`). A chain with no name does not take the name of the chain before it: it belongs to the dataset that is named later;
    - after the lineage of the frame given or pinned as `predecessor=`, when the lineage of the chain starts with it (the records, the pin reads and the row steps are the same objects).
- **A row step with no record of its dataset before it has no anchor.** Its `after:` named a record of the other dataset, so it becomes `after: null`: the step runs first, as in the chain.
- **`from_spec` continues only a chain with the dataset name of the spec.** A define is replayed on the frame of its input. On a frame of a chain with another name, or with no name, `from_spec` starts a new dataset. This is the case of each dataset of a study run.
- **A warning when Fleet cannot tie the predecessor to the earlier chain.** `to_spec_yaml(predecessor=("ADAE", frame))` with a copy of the ADAE frame, or a frame read again from a file, cannot see that the earlier chain built ADAE. A column that has a method from an earlier chain and that the predecessor holds too gets its method, and a warning names it and the fix.
- **A chain of the other standard starts a new dataset.** `dm.adam` on a frame of an SDTM chain starts with no record: DM is the source of ADSL, and the define names it as the predecessor.
- **The `Chain` column.** When a chain carries records of an earlier chain, `trail()` shows the number of the chain of each record.

## Which operation keeps the lineage

| Operation after `to_frame()` | Lineage | What to do |
| --- | --- | --- |
| None: a new chain on the same frame object | Kept | Nothing |
| An in-place change before the first `.adam` or `.sdtm` on the frame (`insert_column`, `replace_column`) | Kept; a new column or a new type gets a `polars` record | Nothing |
| `filter`, `sort`, `unique`, `head`, `tail`, `sample`, `clone` | Lost | `.resume(earlier)` |
| `with_columns`, `select`, `drop`, `rename`, `cast` | Lost | `.resume(earlier)`; a new or changed column is a stub |
| `join`, `pl.concat`, `vstack`, `hstack` | Lost | `.resume(earlier)`; each added column is a stub |
| `group_by().agg()`, `pivot`, `unpivot` | Lost | Do not resume: the columns have another meaning |
| `.lazy()`, a write to a file and a read, `pickle` | Lost | `.resume(earlier)` in the same session |

Polars keeps the namespace object on the frame after the first `.adam` or `.sdtm`. An in-place change after that is not seen by a later `.adam` on the same frame, in the data and in the lineage. This is older than this decision.

## Considered options

- **An explicit `resume` in each case.** Rejected as the only way: the issue asks that the lineage follows the frame by itself where the design permits it.
- **A subclass of `pl.DataFrame` that carries the lineage.** Rejected: most Polars methods go through a lazy plan and return a plain `pl.DataFrame`, so the subclass is lost in the same operations. Polars does not support subclasses, and `fleet.frame()` is deliberately a plain alias.
- **Patch the Polars methods to carry the lineage.** Rejected: it changes the behaviour of Polars for all the code of the session, and each Polars release can break it.
- **A hidden column that holds the lineage.** Rejected: it changes the dataset.
- **Find the parent by the columns (names, types, values).** Rejected: see "Fleet does not guess". Two ADSL frames in one session (production and QC) have the same columns.
- **Copy the lineage of ADAE into the define of ADTTE.** Rejected: the ADaM define names the predecessor variable, it does not repeat its method.
- **One dataset name for the full carried lineage, and a new chain takes that name.** Rejected after review: a chain with no name between ADAE and the define of ADTTE got the name ADAE, and its variables left the define of ADTTE.
- **`from_spec` continues a chain with no name.** Rejected: a study run that starts on a frame of an inline chain then gave a false warning for each computed column of that frame.
- **Carry the pins.** Rejected: a registry entry would keep each pinned frame in memory.
- **Compare the values of each column in `resume`.** Rejected: after a filter or a sort the rows do not line up, so the check works only in some cases. Names and types are checked in each case.

## Consequences

- A program with several chains on the frames of `to_frame()` gets the full trail and the full define with no change.
- `to_spec_yaml()` of a second chain now writes the blocks of the first chain. The define replays on the frame of the first chain, not on the frame of the second.
- A chain that builds a new dataset on an ADaM frame, with no dataset name known and no `predecessor=`, writes the records of the first dataset in the define. Name the dataset of the first chain (`.adam("ADAE")`), or give its frame as the predecessor. With `predecessor="ADAE"` as a name only and no pin, Fleet cannot check: the methods are written, and the existing warning says that the origins were not checked.
- A change of the rows in native Polars (`filter`, `join`) is not recorded. The define replays without it. A record filter belongs in `.whereclauses()`, which is a row step (ADR-0034).
- A chain with no name of its own writes no dataset name in its records. `to_spec_yaml()` with no `dataset=` takes the name of the last named chain.
- A column that native Polars changed with no change of type keeps its earlier record. `resume` cannot see the change. Derive the column again in the chain, or with a registered `@derivation`.
- A frame read from a file has no lineage: the define.yaml is the durable record.
- Code that changed a `VariableNode` in place now raises `FrozenInstanceError`. Use `dataclasses.replace`.
- `lineage_of()` also reads a frame.
