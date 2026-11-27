# A therapeutic-area verb refuses a value outside the range of its unit

The QC report of 9 November 2026 (TA-F08) found five verbs that take a number in a fixed unit and read no unit column. A temperature of 98.6 in Fahrenheit got FEVFL "Y" (98.6 >= 38.0), a waist of 44 inches got no abdominal obesity flag, a height in metres gave a waist-to-height ratio of 62.2, and a gestational age of 196 days gave no correction and no prematurity flag. Each result came with no message. We decided to take the proposed solution of the report (27 November 2026).

## The decision

- **A value outside the plausible range of the unit gives null, and one warning at collect.** The warning gives the verb, the count, up to five values and the fix. The check is inside the plan (`fleet.adam.utils.null_unless_plausible`, built on `warn_on_collect`), so the frame stays lazy.
- **The limits** are an engineering choice, wide enough for real subjects:

| Verb | Value | Plausible range |
| --- | --- | --- |
| `vaccine.fever_flag` | Body temperature | 25 to 45 °C |
| `metabolic.visceral_fat_flag` | Waist circumference | 50 to 250 cm |
| `metabolic.waist_height_ratio` | Ratio of two lengths | 2 or less |
| `metabolic.waist_hip_ratio` | Ratio of two lengths | 2 or less |
| `peds.corrected_age` | Gestational age | 20 to 45 weeks |
| `peds.prematurity_flag` | Gestational age | 20 to 45 weeks |

## Considered options

- **A `unit_col=` argument that must hold the expected unit.** Rejected for now: each call must then give it, and the standard result column (VSSTRESU) is not always present in the analysis frame. It stays the stricter option if the limits prove too loose.
- **Convert the value when the unit is clear (98.6 is surely Fahrenheit).** Rejected: a guess about the unit is a derivation that no SAP states.

## Consequences

- A real value outside a limit (a waist of 49 cm in a small adult) gets null and a warning. The programmer sees it and decides.
- A NaN temperature now gives no fever flag; before, NaN compared above 38.0.
