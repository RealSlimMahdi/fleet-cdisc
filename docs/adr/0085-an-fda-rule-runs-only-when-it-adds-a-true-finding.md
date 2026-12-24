# An FDA rule runs only when it adds a true finding

The FDA Validator Rules v1.6 (December 2022) have 517 rules for SDTM. CORE already checks more than half of them, and the sheet has no column for SDTMIG 3.4, the default of Fleet. To run the whole sheet would give two findings for one problem, and findings on correct 3.4 data.

## The decision

Decided by Mahdi on 24 December 2026 (domain).

- `authority="fda"`, `fleet validate --fda` or `validation.authority: fda` adds an FDA rule only when **CORE does not check it**, **it fits SDTMIG 3.4**, and **it does not report correct data**.
- The register keeps each of the 517 rows: `implemented`, `in_core` with the CORE rule, `not_relevant` or `not_implemented` with the reason.
- An IG version that CORE checks gets no Fleet rule. For example CORE has a rule for a missing TITLE record in TS for 3.2 and 3.3, so `FDA-SD2213` runs for 3.4 only.

## How a row is matched to CORE

The sheet names the CDISC rule behind a row, and CORE cites the same ID. CORE cites the FDA business rules under other IDs, so 63 more rows were matched by hand from the rule text (`IN_CORE` in `scripts/gen_validation_rules.py`).

## Examples

- **Runs:** SD0012, `--STDY` after `--ENDY`. CORE compares the dates, not the study days.
- **Does not run:** SD0084, AGE of 0. An infant study can have it.
- **Does not run:** SD1209, RFXENDTC missing when RFXSTDTC is present. A subject on treatment at the data cut has none.

## Considered options

- **Run the 3.3 rules on 3.4 as they are.** Rejected: SD0087 reports a subject who is randomized but not treated, which 3.4 allows.
- **No FDA rules on 3.4.** Rejected: `--fda` would add nothing for the default version.

## Consequences

- The Trial Summary parameters are those of `fleet tdd audit`, from the same list, so both commands agree.
- The CDISC pilot SDTM was used to look for false findings. It showed one: `ACTARMCD = "Scrnfail"` read as a treated subject. The check now ignores case.
- Rules that need MedDRA, WHODrug, controlled terminology or the Define-XML stay `not_implemented`.
- ADR 0087 adds 23 FDA rules, because the PMDA sheet marks them for SDTMIG 3.4.
- A new CORE release can check more FDA rules. The register is then built again from its `core list-rules`.
