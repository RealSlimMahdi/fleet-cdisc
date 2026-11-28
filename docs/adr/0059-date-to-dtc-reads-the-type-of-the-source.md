# date() to a --DTC target reads the type of the source

The QC report of 9 November 2026 (findings SDTM-F02 and SDTM-F06) found two
gaps in `.sdtm.date()` for a `--DTC` target. A SAS date number such as 5000
became the year `"5000"`, with no message: only the DT and DTM targets
applied ADR 0022. A `pl.Datetime` source became
`2024-03-15T10:30:05.000000`, 26 characters, because Polars writes
microseconds.

## The decision

- **A number raises for a `--DTC` target too.** `date()` calls
  `fleet.core.dtc.refuse_number` before it reads the source, as the other date
  verbs do (ADR 0022). The error gives the SAS conversion.
- **A temporal source is written as SAS writes it.** A `pl.Date` source gives
  `YYYY-MM-DD` (SAS `E8601DA.`). A `pl.Datetime` source gives
  `YYYY-MM-DDThh:mm:ss` (SAS `E8601DT.`), 19 characters, when the value has
  no fraction of a second. The helper is
  `fleet.sdtm.utils.to_char`, which `export_supp` uses for `IDVARVAL`.

## Considered options

- **Keep the full Polars text.** Rejected: a QC compare against
  `PUT(dtm, E8601DT.)` differs on each row, and the define length grows.
- **Cut trailing zero time parts (`T00:00:00` to the date).** Rejected: Fleet
  cannot know that the time was not collected, and midnight is a real time.

## Consequences

- A raw column that holds a date as the integer `20240315` now stops. Cast it
  to text first (`pl.col("X").cast(pl.String)`).
- A real fraction of a second in a `pl.Datetime` source is kept, with no
  trailing zero (`10:30:15.5`), as SDTMIG 3.4 section 4.4.1 allows. ADR 0060
  changed this, so that a SUPP-- QVAL keeps the fraction too.
- The offset of a time-zone-aware column is not written.
- A date-only value stored as a date-time shows `T00:00:00`.
