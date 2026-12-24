# Fleet ships the ADaM rules CDISC does not publish

Every ADaM validation ended with `NOT ASSESSED`. CORE 0.15.0 and 1.0.0 hold no ADaMIG rule, so an ADLB with AVISITN 3 for two different visits gave no finding. A PMDA submission has its own ADaM rules, and Fleet checked none of them. We decided that Fleet ships its own rules for both, in the CORE rule schema, and runs them in the same engine.

## The decision

Decided by Mahdi on 24 December 2026.

- **One authority per validation** (engineering). `.validate("ADLB", authority="pmda")`, `fleet validate --pmda`, or `validation.authority: pmda`. Rules of two agencies that conflict never meet in one report.
- **The authority adds to the CDISC rules** (domain). It does not replace them, because a PMDA submission must also follow the ADaMIG.
- **The ADaMIG rules run by default** (domain). A study that was green can become `FAIL`. It then fixes the finding or accepts it with a reason (ADR-0017).
- **The rules come from the source documents.** The ADaMIG states many requirements in fixed phrases, for example "TRTPN cannot be present unless TRTP is also present". `scripts/gen_rule_register.py` finds them in the CDISC Library. The PMDA checks are written in `scripts/gen_validation_rules.py` from PMDA Validation Rules 6.0.
- **The register names what is not checked.** `rules/register.yaml` has one row for each source rule, with `implemented`, `not_implemented` or `not_checkable`, and the reason. CI fails when the rules and the register disagree.
- **One problem gives one finding.** When a PMDA rule states the same check as an ADaMIG rule, the register links both rows to one rule.

## What CORE 0.15.0 cannot do, and what Fleet does

Each point was measured on the engine.

- **A rule for a BDS dataset stops with an error** when its scope is `Data Structures: BASIC DATA STRUCTURE`. Fleet finds the structure itself and gives CORE the dataset names.
- **`TRTPGyN` is not a variable name for CORE.** Fleet writes one rule for each index in the data (TRTPG1N, TRTPG2N).
- **`greater_than` on two dates finds nothing and reports success.** Fleet uses `date_greater_than` when the column is a date.
- **A null counts as a value in a one-to-one check.** AVALC null on some records would give a finding, but the ADaMIG allows it. Fleet writes a one-to-one rule only where a null is already an error. The other rows stay `not_implemented` with this reason.

## Considered options

- **Several agencies in one run.** Rejected: conflicting rules would meet in one report.
- **Only the agency rules with an authority.** Rejected: a plain ADaMIG error would be missed.
- **ADaMIG rules on request.** Rejected: a programmer reads `NOT ASSESSED` and thinks that nothing can be checked.
- **Do the checks in Polars.** Rejected: two engines would then decide what a finding is, with two formats of report.

## Consequences

- An ADaM validation makes one engine run more.
- `PASS` means that no rule Fleet has found a problem. It does not mean that every ADaM conformance rule was checked. The register says which were not.
- ADAE still gives `NOT ASSESSED` without an authority. The ADaMIG defines ADSL and BDS only, and the OCCDS guide is not in the register yet.
- There is no `fda` authority yet. The CORE rules already hold some FDA rules, and the FDA sheet is not in the register.
- Rules that need a second dataset, arithmetic, SAS formats, labels, controlled terminology or the Define-XML are future work.
- When CDISC publishes ADaMIG rules, both sets run, and Fleet can retire its own.
