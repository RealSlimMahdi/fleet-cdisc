# A new record keeps the column types, and a lost value is named

The QC report of 9 November 2026 (part 3, ADaM BDS) found two verbs that changed data with no message. `recode` gave null to each value that is not in the map, for example "Mild" and "LIFE THREATENING" in a map of MILD, MODERATE and SEVERE (BDS-F12). `derive_param` and `derive_summary_records` joined the new records with `vertical_relaxed`, so a text `"3"` for the numeric PARAMN made PARAMN text on each record, a number for AVISIT became the text "99", and a `set_values_to` with no PARAMCD added a record with a null PARAMCD (BDS-F13).

## The decision

- **`recode` warns with the values that become null** when no `default=` is given. The warning lists the non-null values of the source that are not keys of the map. A value mapped to `None` is null on purpose and gives no warning. SAS writes a note in the log for an INPUT that is not valid, and `assign(ct_map=)` warns too.
- **A `set_values_to` constant has the type of its column.** For an existing column, a text value for a numeric column, a number for a text column, or a decimal for an integer column stops with a `DerivationError` that names the column and its type. The value is cast to the column type, so a Categorical PARAMCD stays Categorical. ADaMIG 1.3: PARAMN is numeric.
- **`derive_param` needs PARAMCD in `set_values_to`**, as admiral `derive_param_computed`. ADaMIG 1.3: PARAMCD is required in a BDS dataset.

## Considered options

- **Cast the value to the column type in silence.** Rejected: `"3"` would work, but `"WEEK 1"` for a numeric column would give null with no message.
- **A sentinel to tell "no default" from `default=None` in `recode`.** Rejected: the default of the signature is in the define-spec schema. A map value of `None` states the same intent.

## Consequences

- A program that relied on the silent change (text `"3"` for PARAMN) stops and must give the number 3.
- `recode` reads the source column when the verb is called, to find the values that are not in the map.
