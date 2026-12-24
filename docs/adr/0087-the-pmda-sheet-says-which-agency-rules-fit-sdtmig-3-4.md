# The PMDA sheet says which agency rules fit SDTMIG 3.4

`fleet validate --pmda` checked ADaM only. The SDTM sheet of the PMDA Validation Rules 6.0 has 511 rows for SDTMIG 3.2 to 3.4. 488 of them have the same ID as an FDA rule, and ADR 0085 already decided on those.

The FDA sheet has no column for SDTMIG 3.4. ADR 0085 therefore left out 48 FDA rules because the CDISC rule behind them has no 3.4 version. The PMDA sheet has that column, and it marks 38 of the 48. So the reason was too strict.

## The decision

- **The test of ADR 0085 holds for PMDA.** A rule runs when CORE does not check it, it fits SDTMIG 3.4, and it does not report correct data.
- **The PMDA column decides what fits 3.4**, for both agencies. A rule that only FDA has stays a candidate.
- **One check serves both agencies.** A shared ID has the same status and the same check in both. The finding names the agency that was asked for, and for PMDA its severity.
- **FDA gains 23 rules**, for example SD1217 (AGEMIN is not an ISO 8601 duration).

## Examples

- **Runs:** SD2216. ADDON is Y, but TS has no CURTRT record.
- **Does not run:** SD1476, RACE is null. Some countries do not allow the collection of race.
- **Does not run:** SD1462, AESOC is not equal to AEBODSYS. A sponsor can use another class for the analysis.

## Considered options

- **Run each PMDA rule that the sheet marks.** Rejected: SD0026 reports a pH result without a unit.
- **Two lists of checks, one for each agency.** Rejected: 488 rules would be kept two times and could drift apart.

## Consequences

- The severity of PMDA (Reject, Error, Warning) is in the message only. Every finding blocks (ADR 0017).
- On the CDISC pilot SDTM (without QS, and with the first 5,000 LB records) every kind of finding was read, and all are true, for example AGEMIN with the value `50 years`.
- The register names what is left: rules that need a dictionary or the Define-XML, a second dataset, or the whole study.
