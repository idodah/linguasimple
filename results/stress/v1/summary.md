# Lexical stress of stress pairs `v1`

44 sentences (eval_data/stress/cases.jsonl); one target word each, correct when the stressed syllable is the gold one.

| Condition | Dev hollow verbs | Dev מנה | Dev controls | Test hollow verbs | Test מנה | Test controls |
| --- | --- | --- | --- | --- | --- | --- |
| RenikudPlus | 10/17 | 1/2 | 3/3 | 9/17 | 1/2 | 3/3 |
| Hebrew evidence | 15/17 | 2/2 | 3/3 | 15/17 | 2/2 | 3/3 |
| Hebrew + English source (app) | 17/17 | 2/2 | 3/3 | 17/17 | 2/2 | 3/3 |

Evidence used in the app condition: conj 1, model 6, pos 4, source 33.

Speech text with stress_marks = targeted: the mark is on the gold syllable in 38/38 decided words; 0 undecided words carry a mark.

## Wrong in the app condition

- none

## RenikudPlus wrong, fixed by the step

- dev-01: בָּ֫אָה (source:past)
- dev-05: קָמָ֫ה (source:present)
- dev-06: שָׁ֫בָה (source:past)
- dev-07: גָּרָ֫ה (source:present)
- dev-09: רָצָ֫ה (source:present)
- dev-11: שָׁרָ֫ה (source:present)
- dev-12: שָׁ֫רָה (source:past)
- dev-18: מָ֫נָה (pos:VERB)
- test-01: בָּ֫אָה (source:past)
- test-04: קָמָ֫ה (source:present)
- test-05: שָׁ֫בָה (source:past)
- test-07: גָּרָ֫ה (source:present)
- test-10: רָצָ֫ה (source:present)
- test-12: שָׁרָ֫ה (source:present)
- test-13: שָׂמָ֫ה (source:present)
- test-14: טָסָ֫ה (source:present)
- test-18: מָ֫נָה (pos:VERB)
