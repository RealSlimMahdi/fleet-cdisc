# A predecessor that cannot be checked is a TODO stub

`to_spec_yaml(predecessor="DM")` writes a carried column as
`origin: Predecessor`, `predecessor: DM.<name>`. Since LIN-F04 it checks that
DM holds the column, when DM is pinned or its frame is given as
`predecessor=("DM", dm)`. With the name only and no pin, it could not check.
It then wrote every carried column as a Predecessor and gave a warning that
the origins were not checked.

Example: `adsl = dm.adam.derivation("BMIBL", ...).to_frame()`, then
`adsl.adam.derivation("BMIGR1", ...).to_spec_yaml(predecessor="DM")`. The
lineage does not follow the frame across `to_frame()` (#218), so the second
chain sees BMIBL as an input column. The spec said `predecessor: DM.BMIBL`.
DM has no BMIBL. A QC programmer who did not read the warning got a false
traceability statement in the define.xml.

## The decision

Decided by Mahdi on 30 November 2026 (domain).

- **With no pin and no frame, Fleet writes no Predecessor.** Each carried
  column gets a TODO stub (`callable: TODO_<name>`) with a comment that says
  it was not checked.
- **A pure copy keeps its `assign` block.** `assign("TRT01P", source="ARM")`
  has a derivation to show, so it is written as that block, with no
  `origin: Predecessor`.
- **One warning names the cause and the two ways out:** pin the dataset, or
  pass `predecessor=("DM", frame)`.
- The checked forms do not change.

## Considered options

- **Keep the Predecessor with a warning.** Rejected: a wrong origin in a
  submission document is worse than a stub that stops `from_spec`.
- **Raise an error.** Rejected: the other blocks of the spec are still
  useful, and a TODO stub is the form that `to_spec_yaml` already uses for a
  variable it cannot document.

## Consequences

- `to_spec_yaml(dataset="ADSL", predecessor="DM")` with no pin now gives a
  spec that `from_spec` refuses until the stubs are replaced. A program that
  used this form must pin DM or pass the frame.
- The key variables (STUDYID, USUBJID) are stubs too in the unchecked form.
- #218 stays open: the lineage must still follow a frame across `to_frame()`.
