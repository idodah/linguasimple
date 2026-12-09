# Hidden definite article after ב/כ/ל `v1`

40 sentences (eval_data/articles/cases.jsonl); a target is correct when its prefix vowel shows the gold reading.

| Condition | Dev | Test | Malformed or unclear |
| --- | --- | --- | --- |
| backend | 15/21 (71%) | 13/21 (62%) | 6 |
| grammar (Hebrew only) | 17/21 (81%) | 14/21 (67%) | 3 |
| grammar + source (app) | 21/21 (100%) | 21/21 (100%) | 0 |

Gold readings: 19 definite, 23 indefinite.

## Wrong in the app condition

- none
