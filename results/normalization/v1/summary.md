# Hebrew text normalization `v1`

104 sentences (eval_data/normalization/cases.jsonl). Correct = the exact gold words (nikud, punctuation and hyphens ignored); WER against the gold words.

| Condition | dev correct | dev WER | test correct | test WER |
| --- | --- | --- | --- | --- |
| rules | 53/55 (96%) | 2.2% | 46/49 (94%) | 1.8% |
| rules + DictaBERT | 55/55 (100%) | 0.0% | 48/49 (98%) | 0.4% |

## By category (dev + test)

| Category | rules | rules + DictaBERT |
| --- | --- | --- |
| gender | 16/17 (94%) | 17/17 (100%) |
| one | 1/4 (25%) | 4/4 (100%) |
| definite | 7/7 (100%) | 7/7 (100%) |
| range | 7/7 (100%) | 7/7 (100%) |
| decimal | 8/8 (100%) | 8/8 (100%) |
| fraction | 5/5 (100%) | 5/5 (100%) |
| money | 6/6 (100%) | 6/6 (100%) |
| ordinal | 11/11 (100%) | 11/11 (100%) |
| date_time | 9/9 (100%) | 9/9 (100%) |
| phone | 6/6 (100%) | 6/6 (100%) |
| label | 6/6 (100%) | 6/6 (100%) |
| negative | 1/2 (50%) | 1/2 (50%) |
| large | 4/4 (100%) | 4/4 (100%) |
| abbreviation | 12/12 (100%) | 12/12 (100%) |

## Wrong

- **gen-fields** (test; wrong in rules): החווה כוללת 3 שדות.
  - gold: החווה כוללת שלושה שדות
  - rules: החווה כוללת שלוש שדות.
- **one-boy** (dev; wrong in rules): יש לנו 1 ילד ו-1 ילדה.
  - gold: יש לנו ילד אחד וילדה אחת
  - rules: יש לנו אחת ילד ואחת ילדה.
- **one-pill** (dev; wrong in rules): קחו 1 כדור בבוקר.
  - gold: קחו כדור אחד בבוקר
  - rules: קחו אחת כדור בבוקר.
- **one-dose** (test; wrong in rules): מספיקה 1 מנה.
  - gold: מספיקה מנה אחת
  - rules: מספיקה אחת מנה.
- **neg-test** (test; wrong in rules, rules + DictaBERT): הטמפרטורה תרד עד -2 מעלות.
  - gold: הטמפרטורה תרד עד מינוס שתיים מעלות
  - rules: הטמפרטורה תרד עד מינוס שתי מעלות.
  - rules + DictaBERT: הטמפרטורה תרד עד מינוס שתי מעלות.
