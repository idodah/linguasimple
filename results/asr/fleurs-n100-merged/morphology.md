# Hebrew ASR errors and morphology `fleurs-n100-merged`

Rescored from `results/asr/fleurs-n100-merged/utterances.jsonl` (linguasimple.evaluation.asr_morph_eval). Morpheme ER splits prefixes with DictaBERT `7b1256f`; spelling-tolerant WER is a lenient upper bound.

| Dataset | Noise (SNR dB) | System | n | WER | Morpheme ER | Spelling-tolerant WER |
| --- | --- | --- | --- | --- | --- | --- |
| fleurs | 10 | ivrit | 100 | 30.8% | 27.0% | 28.6% |
| fleurs | 5 | ivrit | 100 | 42.7% | 37.9% | 40.2% |
| fleurs | clean | ivrit | 100 | 21.1% | 18.8% | 18.8% |
| fleurs | 10 | openai | 100 | 30.2% | 26.9% | 28.4% |
| fleurs | 5 | openai | 100 | 39.9% | 35.2% | 37.9% |
| fleurs | clean | openai | 100 | 20.6% | 18.7% | 18.3% |
| fleurs | 10 | whisper | 100 | 44.2% | 39.0% | 41.5% |
| fleurs | 5 | whisper | 100 | 56.5% | 50.0% | 53.7% |
| fleurs | clean | whisper | 100 | 30.2% | 26.7% | 26.6% |

Word errors by kind (share of all word errors):

| Dataset | Noise | System | prefix | spelling | prefix+spelling | inflection | other | deleted | inserted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fleurs | 10 | ivrit | 47 (9%) | 37 (7%) | 3 (1%) | 6 (1%) | 317 (58%) | 106 (19%) | 30 (5%) |
| fleurs | 5 | ivrit | 54 (7%) | 38 (5%) | 6 (1%) | 5 (1%) | 483 (64%) | 136 (18%) | 33 (4%) |
| fleurs | clean | ivrit | 33 (9%) | 35 (9%) | 2 (1%) | 5 (1%) | 164 (44%) | 105 (28%) | 29 (8%) |
| fleurs | 10 | openai | 39 (7%) | 29 (5%) | 6 (1%) | 11 (2%) | 270 (50%) | 154 (29%) | 26 (5%) |
| fleurs | 5 | openai | 43 (6%) | 32 (5%) | 4 (1%) | 13 (2%) | 398 (56%) | 190 (27%) | 26 (4%) |
| fleurs | clean | openai | 34 (9%) | 37 (10%) | 1 (0%) | 6 (2%) | 142 (39%) | 118 (32%) | 26 (7%) |
| fleurs | 10 | whisper | 57 (7%) | 42 (5%) | 3 (0%) | 17 (2%) | 492 (63%) | 134 (17%) | 38 (5%) |
| fleurs | 5 | whisper | 65 (6%) | 45 (4%) | 6 (1%) | 14 (1%) | 666 (67%) | 164 (16%) | 40 (4%) |
| fleurs | clean | whisper | 43 (8%) | 56 (10%) | 2 (0%) | 6 (1%) | 275 (51%) | 117 (22%) | 36 (7%) |

Examples (clean audio):

- ivrit, prefix: מדרגות → במדרגות, למדי → מדי, שהעבירה → שעבירה, גי → הגי
- ivrit, spelling: רגפ → רגיפ, התעללות → התעלילות, אותו → את, פרגוסון → פרוגסון
- ivrit, prefix+spelling: הקונדליני → קונדוליני, האוסר → אסיר
- ivrit, inflection: המונים → המוני, ממשלת → הממשלה, האטלנטית → האטלנטיים, המרכזית → המרכזיים
- ivrit, other: אינכם → ממלכים, היו → כפופות, ערניים → תיאור, יש → עניים
- openai, prefix: מדרגות → במדרגות, למדי → מדי, התרכובות → תרכובות, הגיוני → גיוני
- openai, spelling: האמריקאים → האמריקאיים, ילינק → יליניק, גליונות → גיליונות, אותו → את
- openai, prefix+spelling: השיטפונות → שטפונות
- openai, inflection: שנודעה → שנודע, האטלנטית → האטלנטיים, יחסים → יחסי, נתן → נתנה
- openai, other: אינכם → מלחים, ערניים → בפראות, יש → עירוניים, הרבה → יישאר
- whisper, prefix: מדרגות → במדרגות, הוצגו → מוצגו, למדי → מדי, הmשש → mשש
- whisper, spelling: רגפ → רגיפ, גליונות → גיליונות, ייתכן → יתכן, התעללות → התעלילות
- whisper, prefix+spelling: הקונדליני → קונדוליני, האי → ההיא
- whisper, inflection: המתחרה → במתחרי, ממשלת → הממשלה, האטלנטית → האטלנטיים, שוטרים → שוטרי
- whisper, other: אם → עם, אינכם → מלחים, ערניים → גפותי, יש → אורניים
