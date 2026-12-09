# Inverse text normalization of Hebrew transcripts `v2-openai-voice`

## Text

Sentences written exactly as the gold (dev / test; convert = cases with a number to write as digits, keep = numbers that stay words).

| Condition | Dev convert | Dev keep | Test convert | Test keep |
| --- | --- | --- | --- | --- |
| as transcribed | 0/31 | 9/9 | 0/30 | 10/10 |
| every number as digits | 29/31 | 1/9 | 29/30 | 3/10 |
| Hebrew style (app) | 31/31 | 9/9 | 28/30 | 10/10 |

Wrong in the app condition:

- test-06 (time): בין שלוש לארבע אחר הצהריים → בין שלוש לארבע אחר הצהריים (gold: בין 3 ל-4 אחר הצהריים)
- test-07 (time): החנות פתוחה עד עשר בלילה → החנות פתוחה עד עשר בלילה (gold: החנות פתוחה עד 10 בלילה)

## FLEURS transcripts (clean audio)

100 sentences; the references have 34 numbers in digits. Same = a reference number the transcript writes with the same digits; extra = a number in digits the reference does not have (often written as words there).

| System | Same, as recognized | Same, after ITN | Extra, as recognized | Extra, after ITN | Transcripts changed |
| --- | --- | --- | --- | --- | --- |
| ivrit | 22/34 | 23/34 | 8 | 13 | 2/100 |
| openai | 18/34 | 22/34 | 3 | 7 | 7/100 |
| whisper | 21/34 | 21/34 | 10 | 10 | 0/100 |

Changes (first 12):

- ivrit: wrote 6; reference numbers: 6
- ivrit: wrote 27, 7, 7, 7, 7; reference numbers: 25
- openai: wrote 11, 16; reference numbers: none
- openai: wrote 17; reference numbers: none
- openai: wrote 19; reference numbers: 19
- openai: wrote 78; reference numbers: 78
- openai: wrote 60; reference numbers: 60
- openai: wrote 800; reference numbers: 800
- openai: wrote 20; reference numbers: none

## Audio round trip

80 of 80 sentences spoken by openai and transcribed. Right = the transcript has exactly the gold's numbers (keep: none).

| ASR | Split | Convert, as recognized | Convert, after ITN | Keep, as recognized | Keep, after ITN |
| --- | --- | --- | --- | --- | --- |
| api | dev | 3/31 | 29/31 | 9/9 | 9/9 |
| api | test | 3/30 | 24/30 | 10/10 | 10/10 |
| ivrit | dev | 11/31 | 28/31 | 9/9 | 9/9 |
| ivrit | test | 13/30 | 24/30 | 10/10 | 10/10 |

Wrong after ITN:

- dev-10 api: heard "נולדתי בשנת אלף תשעים ושתיים, ה'תשעים ושתיים." → "נולדתי בשנת 1092, ה'תשעים ושתיים." (gold: נולדתי בשנת 1992)
- dev-10 ivrit: heard "נולדתי בשנת 1992, או 1992." → "נולדתי בשנת 1992, או 1992." (gold: נולדתי בשנת 1992)
- dev-13 ivrit: heard "שילמתי 49 שקלים ו-90 אגורות." → "שילמתי 49 שקלים ו-90 אגורות." (gold: שילמתי 49.90 ₪)
- dev-16 api: heard "קיבלתי הנחה של חמישה אחוזה." → "קיבלתי הנחה של חמישה אחוזה." (gold: קיבלתי הנחה של 15%)
- dev-16 ivrit: heard "קיבלתי הנחה של חמישה אחוזה." → "קיבלתי הנחה של חמישה אחוזה." (gold: קיבלתי הנחה של 15%)
- test-01 ivrit: heard "השעון המעורר מכוון לשש ברבע." → "השעון המעורר מכוון לשש ברבע." (gold: השעון המעורר מכוון ל-6:15)
- test-05 api: heard "ביום שלישי בשמונה ועשרה בבוקר, ביום שלישי בשמונה ועשרה בבוקר." → "ביום שלישי ב-8:10 בבוקר, ביום שלישי ב-8:10 בבוקר." (gold: ביום שלישי ב-8:10 בבוקר)
- test-05 ivrit: heard "ביום שלישי, בשמונה ועשרה בבוקר, ביום שלישי, בשמונה ועשרה בבוקר." → "ביום שלישי, ב-8:10 בבוקר, ביום שלישי, ב-8:10 בבוקר." (gold: ביום שלישי ב-8:10 בבוקר)
- test-06 api: heard "בין שלוש לארבעה הצהריים." → "בין שלוש לארבעה הצהריים." (gold: בין 3 ל-4 אחר הצהריים)
- test-06 ivrit: heard "בין שלוש לארבעה הצוהריים." → "בין שלוש לארבעה הצוהריים." (gold: בין 3 ל-4 אחר הצהריים)
- test-07 api: heard "החנות פתוחה עד עשר בלילה." → "החנות פתוחה עד עשר בלילה." (gold: החנות פתוחה עד 10 בלילה)
- test-07 ivrit: heard "החנות פתוחה עד עשר בלילה." → "החנות פתוחה עד עשר בלילה." (gold: החנות פתוחה עד 10 בלילה)
- test-10 api: heard "החברה הוקמה באלטיים ושבע." → "החברה הוקמה באלטיים ושבע." (gold: החברה הוקמה ב-2007)
- test-16 api: heard "מספר הזהות שלי שלוש אחת שתיים חמש שש שבע אפס שמונה תשע אפס אפס." → "מספר הזהות שלי 31256708900." (gold: מספר הזהות שלי 312567890)
- test-16 ivrit: heard "מספר הזהות שלי 312567 08080." → "מספר הזהות שלי 312567 08080." (gold: מספר הזהות שלי 312567890)
- test-17 api: heard "המספר של המספר אפס שלוש שש אחת שתיים שתיים שתיים שלוש ארבע." → "המספר של המספר 03-6122234." (gold: המספר של המשרד 03-6123456)
- test-17 ivrit: heard "המספר של המספר 0361-2223-4." → "המספר של המספר 0361-2223-4." (gold: המספר של המשרד 03-6123456)
