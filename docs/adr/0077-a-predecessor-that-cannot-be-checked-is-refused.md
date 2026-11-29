# A predecessor that cannot be checked is refused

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

- **With no pin and no frame, the call raises `VerbUsageError`.** The message
  names the dataset and the two ways out: pin it, or pass
  `predecessor=("DM", frame)`.
- **No YAML text and no file are written.**
- The checked forms do not change.

## Considered options

- **Keep the Predecessor with a warning.** Rejected: a wrong origin in a
  submission document is worse than a call that stops.
- **Write a TODO stub for each carried column.** Chosen first, then
  rejected on the same day. Every carried column, STUDYID and USUBJID
  included, became a stub, and `from_spec` refused the spec. Nobody replaces
  20 stubs by hand: the programmer adds the frame and runs again. So the
  stubs acted as an error, but late, and they left a file that looks like a
  result. A second run with the frame gives the same derivation blocks and
  the correct Predecessor entries.

## Consequences

- A program that used `to_spec_yaml(predecessor="DM")` with no pin now stops.
  The fix is one argument.
- #218 stays open: the lineage must still follow a frame across `to_frame()`.
