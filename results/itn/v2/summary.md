# Inverse text normalization of Hebrew transcripts `v2`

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
