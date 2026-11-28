# baseline_flag reads the reference and the time as a SAS program does

The QC report of 9 November 2026 found that the SDTM `baseline_flag` read
its reference date in another order than `study_day` (finding SDTM-F13). A
VS frame with its own `RFXSTDTC` column (2024-04-01) and a pinned DM with
`RFXSTDTC` 2024-03-15 gave study days from DM and a flag from the frame. The
flag went to a record on study day 6, after the first dose.

## The decision

- **One order for the reference date.** `baseline_flag` reads *ref_col* in
  the order of `study_day`: `dm=`, then the pinned domain, then the frame
  column. SDTMIG 3.4 defines `--LOBXFL` as the last value prior to
  `RFXSTDTC` of DM, so the pin wins.
- **A frame column that differs from the pin gives a warning.** The warning
  gives the count of rows. The flag uses the pin.

## Considered options

- **Keep the frame first in `baseline_flag` and change `study_day`.**
  Rejected: `study_day` states its order in its docstring, and more programs
  use it.
- **Stop when the frame and the pin differ.** Rejected: an old merge can
  leave a stale column that the programmer does not use. A warning is
  enough, because the verb uses DM, the source that SDTMIG names.

## Consequences

- A chain that pins DM and also holds *ref_col* in the frame changes its
  flags when the two dates differ. The warning shows it.
