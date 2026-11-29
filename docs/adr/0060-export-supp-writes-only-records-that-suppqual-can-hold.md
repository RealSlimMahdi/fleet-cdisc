# export_supp writes only records that SUPPQUAL can hold

The QC report of 9 November 2026 (findings SDTM-F09 and SDTM-F10) found that
`.sdtm.export_supp()` stopped on a correct call and passed records that a
SUPP-- dataset cannot hold. A domain with no record (an early data cut)
stopped with "RDOMAIN is unknown". A parent record with a null `AESEQ` gave a
SUPP record with no IDVARVAL. Two parent records with one `USUBJID` and
`AESEQ` gave two SUPP records with one key. A `pl.Boolean` qualifier gave
QVAL `true`. A fraction of a second was cut, and a large or small Float was
written in e-notation (`1e+16`).

## The decision

- **A frame with a `DOMAIN` column and no row gives an empty SUPP-- frame.**
  The column checks (qualifiers, `idvar`, STUDYID, USUBJID) run first, so a
  wrong name is reported on every data cut. A frame with no `DOMAIN` column
  and no row still asks for `domain=`.
- **A Boolean qualifier stops the verb.** SAS has no Boolean type, and a
  SUPP-- flag is `Y` or `N` (codelist NY). Fleet does not map `true` to `Y`:
  the programmer states the mapping with `case_when`.
- **A SUPP record from a parent record with a null `idvar` stops the verb.**
  IDVARVAL is the value of IDVAR in the parent record (SDTMIG 3.4 section
  8.4). A record with no IDVARVAL cannot be merged back.
- **A repeated SUPPQUAL key stops the verb.** The key STUDYID, RDOMAIN,
  USUBJID, IDVAR, IDVARVAL, QNAM is unique (SDTMIG 3.4 section 8.4). The
  check reads the SUPP records, so two parent records that share a key but
  hold different qualifiers pass. An IDVAR that is not `--SEQ` (for example
  `AEGRPID`) names a group of parent records, which SDTMIG 3.4 section 8.4
  permits: the records of one group with the same QVAL give one SUPP record,
  and two values for one group stop the verb (review of 29 November 2026).
- **QVAL and IDVARVAL keep the value.** `fleet.sdtm.utils.to_char` writes a
  fraction of a second that is not zero, with no trailing zero
  (`2024-01-01T10:30:15.5`, SDTMIG 3.4 section 4.4.1). It writes a Float in
  fixed notation, with 15 significant digits (`1e16` gives
  `10000000000000000`, `1e-7` gives `0.0000001`).

## Considered options

- **Map a Boolean to `Y`/`N`.** Rejected: `false` can mean `N` or "not
  asked", and the verb cannot know which.
- **Warn on a repeated key and keep the records.** Rejected: a later merge in
  ADaM doubles or loses the qualifier, and the warning is easy to miss in a
  study run.
- **Write a Float as SAS `BEST.` does (`1E16`).** Rejected: `BEST.` gives
  e-notation for some values only, by width, and a reviewer reads fixed
  notation with no doubt.
- **Cut the fraction of a second, as ADR 0059 did first.** Rejected: the
  value is lost, and SDTMIG allows the fraction.

## Consequences

- A study that exported a Boolean qualifier, or a SUPP-- with a repeated key,
  now stops until the data are corrected.
- `date()` writes the fraction of a `pl.Datetime` source when it is not zero.
  This changes ADR 0059 on one point.
- A Float SEQ or a Float qualifier with 16 or more digits before the decimal
  point is written in full, with zeros after the 15th digit.
