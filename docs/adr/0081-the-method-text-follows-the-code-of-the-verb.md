# The method text follows the code of the verb

The MethodDef text of a verb goes into a submission. ADR-0080 wrote 48 of them by hand. The review of that change (PR 250) found texts that did not say what the code did: `pk.blq_flag` with no BLQ rule flags no record, and its text said "Set to 'Y' when no rule applies". The tests were green, because they checked that a text exists. The same drift comes back each time that a person changes a verb, or adds a keyword, and does not think of the text.

## The decision

A test stops each of the four ways to drift. All of them are in `pytest`, so CI runs them for each pull request. There is no list for a person to remember.

| What happens | What stops it |
| --- | --- |
| A new sub-namespace verb | `test_every_sub_namespace_verb_is_registered_or_has_a_reason` (#89): it needs an `algorithm:` with a text, or an entry in `INLINE_ONLY` with a reason. |
| A new keyword, or a keyword that the text ignores | `test_each_key_of_a_verb_is_checked_against_its_text`: a column key must be named in the text. Another key needs a variant in `_VARIANTS`. `test_a_key_that_changes_the_data_changes_the_text`: when the variant changes the data, the text must change too. A variant that does not change the data fails. |
| The rule changes and the keywords stay (`>=` becomes `>`) | `tests/fixtures/goldens/method_text.yaml` holds a fingerprint of the verb code next to its texts. When the code changes, the test fails until a person reads the text again and accepts it by name. |
| The spec does not replay | `test_a_frozen_spec_replays_and_freezes_the_same`: inline, frozen, run, frozen again. The data and the block must be the same, for each variant. |

```bash
uv run python scripts/gen_method_text.py --check                # what must be read again
uv run python scripts/gen_method_text.py --accept pk.blq_flag   # I compared this text with the verb
```

- **There is no "accept all".** The name of the verb in the command, and its line in the diff of the pull request, say which rule was read.
- **The golden file is the review sheet.** It holds one text for each verb, and the sentences that each option changes (ADR-0083). A clinical reviewer reads the diff of one file and no Python.
- **The fingerprint reads the code and not the layout.** A comment, a docstring and a line break do not count. The helpers and the constants of the verb do: its own module, `fleet.adam.utils` and `fleet.core.dtc`. It is the same on each Python version that Fleet supports.

## Considered options

- **A checklist in `CONTRIBUTING.md` only.** Rejected: ADR-0009 tried this for the `References:` sections, and 20 verbs had none.
- **Make the text from the code.** Rejected: a reviewer reads a clinical sentence, not an expression in words. The rule of `confirmed_response_flag` is 60 lines of joins.
- **Store the texts with no fingerprint.** Rejected: it sees a changed text and not a changed rule, which is the dangerous case.
- **A list of files and owners (CODEOWNERS).** Not in this decision. It is a repository setting, and it can be added for `method_text.yaml` later.

## Limits

- **The tests do not read English.** They find a text that ignores a keyword and a rule that changed. They do not find a sentence that was wrong from the start and changes with each key. The first text of a verb needs a clinical review.
- **A person can accept without reading.** The diff of the golden file shows it, so the reviewer of the pull request must look.
- **The variants cover the sub-namespace verbs.** The verbs of `df.sdtm` and `df.adam` have the fingerprint and the texts of their round-trip cases. Their entries are a baseline of 23 December 2026, not a clinical review.
- **Helpers outside the listed modules do not count:** the grading criteria files of `atoxgr` and the growth tables of `peds` have their own tests.
