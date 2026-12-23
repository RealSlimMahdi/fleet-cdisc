# Each verb says how a define.yaml reaches it

ADR-0008 made the verb name the `algorithm:` value, but 48 verbs of the ADaM sub-namespaces had no declaration (issue #90). They ran inline and were not in the YAML, the JSON schema, the editor, the MethodDef text or `to_spec_yaml()`. And no tool could ask why: `join_adsl` (left out on purpose) and `join_adls` (a typing error) gave the same empty answer.

## The decision

- **Every sub-namespace verb that derives a variable is an algorithm, with its dotted name.** `df.adam.pk.blq_flag("BLQFL", conc_col="PCSTRESN", lloq_col="PCLLOQ")` is `algorithm: pk.blq_flag` with the same keys. There are 49 of them.
- **Four verbs stay inline only:** `tte.param` and `onco.filter_pd` change the records, `tte.km_data` ends the chain, `adsl.derive_period` writes a set of variables.
- **`fleet.introspect.verb_spec_support(standard, verb)` gives the answer for any public verb.** It returns a frozen `VerbSupport`:
    - `kind`: `registered`, `inline_only` or `callable_only`. `transform` is `callable_only`: its spec form is `algorithm: derivation` with `callable:`. With two kinds only, a tool would say "no YAML form" for a verb that has one.
    - `algorithm`: the `algorithm:` value, when registered.
    - `reason`: why the verb is not an algorithm.
    - `alternative` and `alternative_params`: the algorithm that does the same work, and the keys that the verb fixes. `flag_first` is `flag` with `criteria: first`, so a tool can write the block and not a TODO.
- **`None` means that the verb does not exist.** An error would stop a client on a typing error. A pipeline step (`pin`, `to_frame`) gets an answer with a reason, so `None` has one meaning.
- **The alternative of `join_adsl` and `merge_adsl` is `merge`** (decision of 23 December 2026). `lookup`, the name in issue #90, is the name before ADR-0008. The two verbs differ only in how Python gets ADSL (a pin or an argument), and a spec always names a pinned dataset.
- **One table.** `INLINE_ONLY` in `spec_registry.py` holds the reasons. `fleet.SPEC_UNSUPPORTED`, the `from_spec` message, the `fleet lsp` message and the static converter (the `fleet_code_to_spec` tool of `fleet mcp`) read it.

## Three rules that the registrations needed

- **A dotted block gives the chain back.** After `occds.treatment_emergent`, the chain stayed on the OCCDS namespace, and a `chg` block in the same dataset failed with `AttributeError`. The executor now returns to the namespace on which `from_spec` started, and keeps the dataset name in the lineage.
- **The method text of a clinical verb is a function of the block, not a template.** A template can see that a key is given, not its value. `inclusive: false` changes "at or above 38" into "above 38", and `text_col: null` removes half of the BLQ rule. The functions are in one file, `core/_method_text.py`, so a reviewer reads them together.
- **A verb with no target argument names its variable.** `tte.aval` always writes AVAL, and AVALU is a by-product: it is in the spec with no `derivation:`. The block on another variable is refused in the editor, in the define and in the run, and the overwrite guard reads AVALU too.

## Considered options

- **Register `join_adsl` as an algorithm.** Rejected: ADR-0008 permits one spelling, and two blocks for one merge give QC two patterns to check.
- **`alternative` as a name only.** Rejected: a tool would write `algorithm: flag` and ask the programmer for `criteria:`, which Fleet knows.
- **A spec form for `tte.param`.** Not in this decision. It needs a design for several event and censor datasets.

## Consequences

- `fleet.introspect` is additive-only (ADR-0001), so these names stay until the next major version.
- `merge` and `join_adsl` are not equally strict. When ADSL repeats a subject, `join_adsl` stops. A `merge` block gives every pair of rows, with a warning only when the subject repeats on both sides: one ADLB record and two ADSL records give two records and no message. `df.adam.adsl.merge` stops too, so `adsl.merge` is `inline_only` with the alternative `merge`. A variable with `predecessor: ADSL.TRTSDT` and no `derivation:` runs `join_adsl`, so it stops too. The `reason` text says so.
- `flag_extreme` and `flag_relative` have `alternative: flag` and no fixed key: the value of `mode=` or `when=` goes to `criteria:`. The `reason` says so. A field for renamed keys can be added later.
- The SDTM `flag` family is inline only because no one registered it, not because of a rule. The old comment read as a difference between the standards. The reason now says that it is open.
- The method texts go into a submission. A change of a verb rule must change its text in the same pull request: ADR-0081 enforces it.
