# A method text lets a reader derive the variable again

The method texts after ADR-0082 were correct and too short. "Body Mass Index (kg/m2) from WEIGHT and HEIGHT" does not say that HEIGHT is in centimeters: a reader who does not know it gets a value 10,000 times too small. Mahdi set the standard on 23 December 2026, as he learned it for his submissions: a person with no clinical knowledge can derive the result again from the data.

## The decision

Each text has these parts, in this order. A part that does not apply is left out.

1. **What the variable is**, in plain words.
2. **The variables it comes from**, with the dataset (`ADSL.WEIGHT`) and the unit.
3. **The steps**, in words. Numbers, when there is more than one.
4. **The formula**, only for a calculation.
5. **When the value is missing.**
6. **The source** of a published rule.

And these rules:

- **No code.** No expression, no Python dictionary, no regular expression, no `null`. A warning is enough when a study gives one (#252).
- **An abbreviation is explained in each text that uses it.** A reviewer can open one variable only.
- **The source is there only when the block follows it.** `fever_flag` with a limit of 38.0 names the FDA scale. With 39.0 it says "The study defines the limit".

## How Fleet does it

- **The define generator knows the dataset, and the verb does not.** A text function gets the block and a function that names a variable. In a define, `PCSTRESN` is `ADPC.PCSTRESN`. A variable that the define does not declare in the dataset keeps its short name, and the generator reports a gap: the reader could not find it.
- **`method_text.yaml` is written for the reviewer.** One text for each verb, with `{option}` in the place of a column, a number or a value of the study. Then only the sentences that another option changes. Before, the file repeated the full text for each option: 165 texts for 48 verbs.
- **The check is not weaker.** The key `rendered` is a fingerprint of all full texts, so a change in one of them is seen. Each key must still change the text when it changes the data (ADR-0081).
- **The 40 older texts are in `method_text_older.yaml`** until #252 writes them to this standard.

## Considered options

- **Words only.** Rejected: "1.51 times the index, minus 0.70 times the age" is easy to read wrong. The formula is next to the words.
- **The formula only.** Rejected: it does not say what the letters are, or the unit.
- **The dataset name typed in the spec (`weight: ADSL.WEIGHT`).** Rejected: the verb reads a column, and ADR-0008 has the same words in Python and YAML.
- **The source in the reviewer's guide.** Rejected: the reader of the define does not have it at hand.

## Limits

- **A reference table does not go into a text.** `bmi_percentile_category` names the CDC or WHO file and the row to use.
- **The texts are long.** `confirmed_response_flag` has four steps. Some viewers show the lines as one paragraph: the numbers keep it readable.
- **Fleet cannot check the unit of a column.** The text states the unit that the verb expects.
