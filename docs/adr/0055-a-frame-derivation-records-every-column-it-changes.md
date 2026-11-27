# A frame derivation records every column it changes

A frame `@derivation` gets the full frame and returns a full frame. It can
change any column and any row. Fleet recorded lineage only for the declared
targets. A function that added SAFFL, converted WEIGHT from lb to kg and
dropped the subject with no AGE left one trail line: SAFFL, origin
`(literal)`. `to_spec_yaml(predecessor="DM")` then wrote WEIGHT as
`predecessor: DM.WEIGHT`, a false statement in the define. The dropped subject
was a log NOTE only (LIN-F03).

## The decision

- **Fleet compares the frame before and after the call.** A column that the
  function changed, and that is not a target, gets a lineage node of the
  derivation and a `UserWarning` that names it. A dropped column is named in
  the same warning. `to_spec_yaml` then writes the changed column with the
  derivation (`callable:` or `from_callable:`, ADR-0054), not as a
  Predecessor.
- **A row change must be declared.** When the number of rows changes, the
  call raises `VerbUsageError` unless the function is declared
  `@derivation(targets=[...], changes_rows=True)`. A record filter belongs in
  `.whereclauses()`, which `to_spec_yaml` freezes as a row step (ADR-0034).
- **After a declared row change, every kept column counts as written.** The
  values cannot be compared row by row, so each column that is not a target
  gets a lineage node of the derivation. No warning: the declaration is
  explicit.
- **`trail()` shows `(not declared)`** for a node of a frame derivation with
  no `sources=`. `(literal)` stays for an expression that reads no column.

## Considered options

- **Warn only, no lineage node.** Rejected: the define keeps the false
  Predecessor.
- **Record a row step for a row change.** Rejected: the callable gives the
  row change again on replay, so a row step would apply it two times, and a
  row step that a define cannot hold is a TODO that `from_spec` refuses.

## Consequences

- The compare costs one pass over the frame for each frame derivation.
- A frame derivation that filtered rows with no declaration now raises. The
  fix is `changes_rows=True`, or a `.whereclauses()` step.
- After a declared row change, the define lists the key variables (USUBJID)
  as written by the derivation. To keep them as Predecessor, filter with
  `.whereclauses()` and keep the function to its targets.
