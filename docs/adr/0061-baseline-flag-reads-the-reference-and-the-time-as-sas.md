# baseline_flag reads the reference and the time as a SAS program does

The QC report of 9 November 2026 found that the SDTM `baseline_flag` read
its reference date in another order than `study_day` (finding SDTM-F13). A
VS frame with its own `RFXSTDTC` column (2024-04-01) and a pinned DM with
`RFXSTDTC` 2024-03-15 gave study days from DM and a flag from the frame. The
flag went to a record on study day 6, after the first dose.

The same report found that the verb invented a time (finding SDTM-F04). It
built one sort key: the date-time when the value had hours and minutes, else
the date at 00:00. A date-only record and an hour-only record (`T10`) were
at midnight, so a timed record of the same day always won, with no tie
warning.

## The decision

- **One order for the reference date.** `baseline_flag` reads *ref_col* in
  the order of `study_day`: `dm=`, then the pinned domain, then the frame
  column. SDTMIG 3.4 defines `--LOBXFL` as the last value prior to
  `RFXSTDTC` of DM, so the pin wins.
- **A frame column that differs from the pin gives a warning.** The warning
  gives the count of rows. The flag uses the pin.
- **The last date first, then the time.** The verb takes the last eligible
  date of the group. The time decides only when each record of that date has
  one. An hour-only time is ordered as `hh:00`
  (`fleet.core.dtc.clock_part`), which SDTMIG 3.4 section 4.4.1 allows. The
  minutes are then imputed, so the verb warns with the count of such records
  before the reference: the programmer completes the time before
  `baseline_flag` (Mahdi, 29 November 2026). When
  one record of that date has no time, the records of that date tie, and the
  ADR 0013 rule applies: the last record by `order_by`, default `--SEQ`, with
  a warning.

## Considered options

- **Keep the frame first in `baseline_flag` and change `study_day`.**
  Rejected: `study_day` states its order in its docstring, and more programs
  use it.
- **Stop when the frame and the pin differ.** Rejected: an old merge can
  leave a stale column that the programmer does not use. A warning is
  enough, because the verb uses DM, the source that SDTMIG names.

- **Read a date with no time as 00:00.** Rejected: it invents a time, and
  `fleet.core.dtc` invents nothing.
- **Read a date with no time as 23:59.** Rejected: it invents a time too,
  and the record may precede the timed one.

## Consequences

- A chain that pins DM and also holds *ref_col* in the frame changes its
  flags when the two dates differ. The warning shows it.
- A group with mixed precision on its last date now gets the tie warning and
  the `--SEQ` rule, so some flags move from the timed record to the last
  `--SEQ`. Pass `order_by=` to state the SAP rule.
