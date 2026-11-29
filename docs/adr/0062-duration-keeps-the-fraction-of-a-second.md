# duration keeps the fraction of a second

The QC report of 9 November 2026 (finding SDTM-F15) found that `duration`
cut the fraction of a second. It read both values with the fraction, then
took whole seconds. 1.5 seconds gave `1` and `PT1S`, and 1.5 seconds in
minutes gave 0.016667, not 0.025. SDTMIG 3.4 section 4.4.1 allows a fraction
of a second in `--DTC`, and a PK or ECG frame often holds one.

## The decision

- **Count in microseconds.** The verb takes the difference in microseconds,
  the unit of `pl.Datetime("us")`, and divides. Seconds, minutes and hours
  keep the fraction.
- **`unit="seconds"` gives `Float64`.** SAS gives `1.5` for the difference of
  two datetime values. Minutes and hours were `Float64` already, so the three
  sub-day units now have one type.
- **ISO 8601 writes the fraction in the seconds.** ISO 8601 allows a decimal
  fraction in the smallest component: `PT1.5S`, `-PT0.25S`. A whole value
  has no fraction: `PT1H30M`.

## Considered options

- **Keep `Int64` when each value is whole.** Rejected: the type would depend
  on the data, so a define and a lazy plan could not know it.
- **Round to whole seconds.** Rejected: a QC compare against SAS with no
  tolerance differs.

## Consequences

- `duration(unit="seconds")` gives `5400.0`, not `5400`. A program that
  needs an integer casts the result.
- A fraction below one microsecond is cut, as `pl.Datetime("us")` holds no
  more.
