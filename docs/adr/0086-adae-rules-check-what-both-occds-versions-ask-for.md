# ADAE rules check what both OCCDS versions ask for

After ADR 0084, ADAE still gave `NOT ASSESSED`, because the ADaMIG describes ADSL and BDS only. The rules for ADAE are in the OCCDS guides. CDISC lists OCCDS 1.0 and 1.1 with ADaMIG 1.1, 1.2 and 1.3, so the ADaMIG version of a study does not say which OCCDS it uses. The two differ: an ADAE without AEHLTCD is correct in OCCDS 1.0 and wrong in OCCDS 1.1.

## The decision

Decided by Mahdi on 24 December 2026 (domain).

- **A variable is required only when both OCCDS versions require it.** For ADAE: STUDYID, USUBJID, AESEQ, AETERM, AEDECOD, AEBODSYS, AESER. The register lists the 18 others of OCCDS 1.1 as `not_implemented` with this reason.
- **A flag may be `N`.** The guides give `Y` as the value of TRTEMFL, AOCCFL and other flags, and say for ANLzzFL and ONTRTFL that "a codelist of Y, N, null may be used". The default run accepts Y, N and null for every flag, and 1 and 0 for its numeric form. PMDA rule AD0269 allows only Y and null, so `--pmda` reports the `N`.
- **The same value lists of the ADaMIG are checked for ADSL and BDS.** Before, `SAFFL = "YES"` gave no finding without an authority.

An adverse event dataset is ADAE, or an occurrence dataset with AETERM.

## Considered options

- **ADaMIG 1.3 means OCCDS 1.1** (both published on 29 November 2021). Rejected: an ADaMIG 1.3 study that uses OCCDS 1.0 would get findings on correct data. The CDISC pilot ADAE would report AEBDSYCD, AESTDTC and AEENDTC.
- **Report `N` by default.** Rejected: many sponsors, and the CDISC pilot, use N on purpose.
- **A setting for the OCCDS version.** Not now: it is the way to add the 18 variables, when a study asks for them.

## Consequences

- With ADaMIG 1.0, ADAE still gives `NOT ASSESSED` without an authority. That version uses the older ADAE guide.
- The CDISC pilot ADaM (six datasets, about 120,000 records) gives one finding in the default run, and it is true: ADLBC has PARAMCD `_SODIUM`, which starts with an underscore.
