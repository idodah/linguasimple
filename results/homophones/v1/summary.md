# Hebrew homophones in transcripts `v1`

## Dev: margin sweep (28 cases)

| Margin | Real words fixed | Non-words fixed | Controls changed |
| --- | --- | --- | --- |
| 0 | 13/18 (72%) | 10/10 (100%) | 1/28 (4%) |
| 2 | 13/18 (72%) | 10/10 (100%) | 0/28 (0%) |
| 4 | 14/18 (78%) | 10/10 (100%) | 0/28 (0%) |
| 6 | 15/18 (83%) | 10/10 (100%) | 0/28 (0%) |
| 8 | 14/18 (78%) | 10/10 (100%) | 0/28 (0%) |
| 10 | 14/18 (78%) | 10/10 (100%) | 0/28 (0%) |

## Margin 6

**dev**

| Margin | Real words fixed | Non-words fixed | Controls changed |
| --- | --- | --- | --- |
| 6 | 15/18 (83%) | 10/10 (100%) | 0/28 (0%) |

**test**

| Margin | Real words fixed | Non-words fixed | Controls changed |
| --- | --- | --- | --- |
| 6 | 10/16 (62%) | 10/10 (100%) | 0/26 (0%) |

Not fixed or falsely changed:

- dev kol-voice: heard שמעתי את הכל שלה בטלפון. → שמעתי את הכל שלה בטלפון.
- dev kol-all: heard הקול בסדר, אין צורך לדאוג. → הכול בסדר, אין צורך לדאוג.
- dev tal-dew: heard בבוקר היה תל על הדשא. → בבוקר היה תל על הדשא.
- test t-lo-him: heard קבעתי לא תור לרופא העיניים. → קבעתי לא תור לרופא העיניים.
- test t-or-light: heard העור בחדר חזק מדי. → העור בחדר חזק מדי.
- test t-kol-all: heard קול הבדיקות יצאו תקינות. → כול הבדיקות יצאו תקינות.
- test t-kol-voice: heard הכל שלי צרוד כבר שבוע. → הכל שלי צרוד כבר שבוע.
- test t-iti-with: heard הבת שלי באה איטי לתור. → הבת שלי באה איטי לתור.
- test t-sar: heard הסר הודיע על תוכנית חדשה. → הסר הודיע על תוכנית חדשה.

## FLEURS transcripts (results/asr/fleurs-n100-merged), margin 6

A change counts as 'to a reference word' when the new spelling is a word of the reference sentence.

| System | Audio | WER before | WER after | Changes to a reference word | Other changes |
| --- | --- | --- | --- | --- | --- |
| ivrit | 10 dB SNR | 30.49% | 30.44% | 3 | 16 |
| ivrit | 5 dB SNR | 42.36% | 42.25% | 3 | 16 |
| ivrit | clean | 20.67% | 20.61% | 4 | 9 |
| openai | 10 dB SNR | 29.87% | 29.76% | 4 | 8 |
| openai | 5 dB SNR | 39.58% | 39.58% | 1 | 11 |
| openai | clean | 20.16% | 20.22% | 2 | 6 |
| whisper | 10 dB SNR | 43.95% | 43.38% | 12 | 27 |
| whisper | 5 dB SNR | 56.27% | 55.59% | 13 | 46 |
| whisper | clean | 29.87% | 29.13% | 15 | 9 |

Time per transcript (CPU, 891 transcripts): median 0.79 s, 90th percentile 1.90 s.
