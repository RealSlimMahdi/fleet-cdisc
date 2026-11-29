# Trial design models check the SDTMIG rules for TA, TV and TS

The QC report of 9 November 2026 (finding SDTM-F16) found four SDTMIG 3.4
rules that the trial design models did not check. A hand-written TA, TV or
TS frame built through `add_arms`, `add_visits` and `add_parameters` could
break them with no message. `StudyDesign` derives TA from TE, so two of the
cases cannot occur on that route.

## The decision

- **TA.ELEMENT is the TE name.** `add_arms(arms, te=te)` stops when the
  ELEMENT of an arm row is not the ELEMENT of its ETCD in TE (SDTMIG 3.4
  section 7.2). EPOCH is not checked: an arm row may place an element in
  another epoch on purpose (ADR 0036).
- **One ARM name for one ARMCD.** `TrialArms` stops when one ARMCD has two
  ARM names.
- **No Day 0.** `TrialVisit(visitdy=0)` stops: a study day has no Day 0
  (SDTMIG 3.4 section 4.4.4). `visitdy=None` stays legal.
- **TSVAL or TSVALNF.** `TrialParameter` stops when TSVAL and TSVALNF are
  both blank. TSVALNF holds the null flavor when TSVAL is null (SDTMIG 3.4
  section 7.4).

The checks are in the Pydantic models, so they run when the model is built,
before any frame exists.

## Considered options

- **Warn and build the frame.** Rejected: Pinnacle 21 reports each case, and
  `visit_map` reads VISITDY 0 as a real day, so a wrong window follows.
- **Check EPOCH against TE too.** Rejected: ADR 0036 allows an arm epoch that
  differs from the TE design epoch.

## Consequences

- A design that holds Day 0, a blank TS value, or an ARMCD with two names now
  stops when the model is built. A TS parameter with no value needs
  `tsvalnf=` (for example `NA`, `UNK` or `PINF`).
