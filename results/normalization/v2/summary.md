# Hebrew text normalization `v2`

92 sentences (eval_data/normalization/cases.jsonl). Correct = the exact gold words (nikud, punctuation and hyphens ignored); WER against the gold words.

| Condition | dev correct | dev WER | test correct | test WER |
| --- | --- | --- | --- | --- |
| rules | 44/49 (90%) | 4.5% | 38/43 (88%) | 4.0% |
| rules + DictaBERT | 46/49 (94%) | 2.1% | 40/43 (93%) | 2.5% |

## By category (dev + test)

| Category | rules | rules + DictaBERT |
| --- | --- | --- |
| gender | 16/17 (94%) | 17/17 (100%) |
| one | 1/4 (25%) | 4/4 (100%) |
| definite | 7/7 (100%) | 7/7 (100%) |
| range | 7/7 (100%) | 7/7 (100%) |
| decimal | 5/8 (62%) | 5/8 (62%) |
| fraction | 5/5 (100%) | 5/5 (100%) |
| money | 5/6 (83%) | 5/6 (83%) |
| ordinal | 11/11 (100%) | 11/11 (100%) |
| date_time | 9/9 (100%) | 9/9 (100%) |
| phone | 6/6 (100%) | 6/6 (100%) |
| label | 5/6 (83%) | 5/6 (83%) |
| negative | 1/2 (50%) | 1/2 (50%) |
| large | 4/4 (100%) | 4/4 (100%) |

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
- **dec-half-mg** (dev; wrong in rules, rules + DictaBERT): מינון של 0.5 מ"ג.
  - gold: מינון של חצי מיליגרם
  - rules: מינון של חצי מ"ג.
  - rules + DictaBERT: מינון של חצי מ"ג.
- **dec-km** (test; wrong in rules, rules + DictaBERT): הליכה של 1.5 ק"מ.
  - gold: הליכה של קילומטר וחצי
  - rules: הליכה של ק"מ וחצי.
  - rules + DictaBERT: הליכה של ק"מ וחצי.
- **dec-kg** (test; wrong in rules, rules + DictaBERT): התינוק שוקל 3.2 ק"ג.
  - gold: התינוק שוקל שלוש נקודה שתיים קילוגרם
  - rules: התינוק שוקל שלוש נקודה שתיים ק"ג.
  - rules + DictaBERT: התינוק שוקל שלוש נקודה שתיים ק"ג.
- **money-symbol** (dev; wrong in rules, rules + DictaBERT): המחיר ₪12.50 לק"ג.
  - gold: המחיר שנים עשר שקלים וחמישים אגורות לקילוגרם
  - rules: המחיר שנים עשר שקלים וחמישים אגורות לק"ג.
  - rules + DictaBERT: המחיר שנים עשר שקלים וחמישים אגורות לק"ג.
- **label-page** (dev; wrong in rules, rules + DictaBERT): ראו עמ' 12.
  - gold: ראו עמוד שתים עשרה
  - rules: ראו עמ' שתים עשרה.
  - rules + DictaBERT: ראו עמ' שתים עשרה.
- **neg-test** (test; wrong in rules, rules + DictaBERT): הטמפרטורה תרד עד -2 מעלות.
  - gold: הטמפרטורה תרד עד מינוס שתיים מעלות
  - rules: הטמפרטורה תרד עד מינוס שתי מעלות.
  - rules + DictaBERT: הטמפרטורה תרד עד מינוס שתי מעלות.
