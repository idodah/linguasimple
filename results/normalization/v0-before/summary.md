# Hebrew text normalization `v0-before`

104 sentences (eval_data/normalization/cases.jsonl). Correct = the exact gold words (nikud, punctuation and hyphens ignored); WER against the gold words.

| Condition | dev correct | dev WER | test correct | test WER |
| --- | --- | --- | --- | --- |
| rules | 21/55 (38%) | 26.4% | 19/49 (39%) | 31.2% |
| rules + DictaBERT | 25/55 (45%) | 23.8% | 20/49 (41%) | 30.8% |

## By category (dev + test)

| Category | rules | rules + DictaBERT |
| --- | --- | --- |
| gender | 14/17 (82%) | 17/17 (100%) |
| one | 1/4 (25%) | 4/4 (100%) |
| definite | 3/7 (43%) | 3/7 (43%) |
| range | 0/7 (0%) | 0/7 (0%) |
| decimal | 2/8 (25%) | 2/8 (25%) |
| fraction | 0/5 (0%) | 0/5 (0%) |
| money | 2/6 (33%) | 2/6 (33%) |
| ordinal | 2/11 (18%) | 2/11 (18%) |
| date_time | 5/9 (56%) | 5/9 (56%) |
| phone | 1/6 (17%) | 1/6 (17%) |
| label | 5/6 (83%) | 4/6 (67%) |
| negative | 0/2 (0%) | 0/2 (0%) |
| large | 4/4 (100%) | 4/4 (100%) |
| abbreviation | 1/12 (8%) | 1/12 (8%) |

## Wrong

- **gen-walls** (dev; wrong in rules): צבעו 3 קירות בחדר.
  - gold: צבעו שלושה קירות בחדר
  - rules: צבעו שלוש קירות בחדר.
- **gen-birds** (dev; wrong in rules): על העץ ישבו 5 ציפורים.
  - gold: על העץ ישבו חמש ציפורים
  - rules: על העץ ישבו חמישה ציפורים.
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
- **def-kids** (dev; wrong in rules, rules + DictaBERT): 3 הילדים הגיעו.
  - gold: שלושת הילדים הגיעו
  - rules: שלושה הילדים הגיעו.
  - rules + DictaBERT: שלושה הילדים הגיעו.
- **def-books** (dev; wrong in rules, rules + DictaBERT): קראתי את 5 הספרים.
  - gold: קראתי את חמשת הספרים
  - rules: קראתי את חמישה הספרים.
  - rules + DictaBERT: קראתי את חמישה הספרים.
- **def-weeks** (test; wrong in rules, rules + DictaBERT): במהלך 8 השבועות הבאים.
  - gold: במהלך שמונת השבועות הבאים
  - rules: במהלך שמונה השבועות הבאים.
  - rules + DictaBERT: במהלך שמונה השבועות הבאים.
- **def-days** (test; wrong in rules, rules + DictaBERT): ב-3 הימים הראשונים.
  - gold: בשלושת הימים הראשונים
  - rules: בשלושה הימים הראשונים.
  - rules + DictaBERT: בשלושה הימים הראשונים.
- **rng-times** (dev; wrong in rules, rules + DictaBERT): 3-4 פעמים ביום.
  - gold: שלוש עד ארבע פעמים ביום
  - rules: שלוש-ארבע פעמים ביום.
  - rules + DictaBERT: שלוש-ארבע פעמים ביום.
- **rng-days** (dev; wrong in rules, rules + DictaBERT): תוך 2-3 ימים.
  - gold: תוך שניים עד שלושה ימים
  - rules: תוך שתיים-שלושה ימים.
  - rules + DictaBERT: תוך שני-שלוש ימים.
- **rng-minutes** (dev; wrong in rules, rules + DictaBERT): המתינו 10–15 דקות.
  - gold: המתינו עשר עד חמש עשרה דקות
  - rules: המתינו עשר–חמש עשרה דקות.
  - rules + DictaBERT: המתינו עשר–חמש עשרה דקות.
- **rng-hours** (dev; wrong in rules, rules + DictaBERT): פתוח בין השעות 9-17.
  - gold: פתוח בין השעות תשע לשבע עשרה
  - rules: פתוח בין השעות תשע-שבע עשרה.
  - rules + DictaBERT: פתוח בין השעות תשע-שבע עשרה.
- **rng-pills** (test; wrong in rules, rules + DictaBERT): קחו 1-2 טבליות.
  - gold: קחו אחת עד שתי טבליות
  - rules: קחו אחת-שתי טבליות.
  - rules + DictaBERT: קחו אחת-שתיים טבליות.
- **rng-weeks** (test; wrong in rules, rules + DictaBERT): ההחלמה נמשכת 4-6 שבועות.
  - gold: ההחלמה נמשכת ארבעה עד שישה שבועות
  - rules: ההחלמה נמשכת ארבע-שישה שבועות.
  - rules + DictaBERT: ההחלמה נמשכת ארבעה-שש שבועות.
- **rng-clock** (test; wrong in rules, rules + DictaBERT): שעות הקבלה 8:00-12:00.
  - gold: שעות הקבלה שמונה עד שתים עשרה
  - rules: שעות הקבלה שמונה-שתים עשרה.
  - rules + DictaBERT: שעות הקבלה שמונה-שתים עשרה.
- **dec-liters** (dev; wrong in rules, rules + DictaBERT): שתו 2.5 ליטר מים.
  - gold: שתו שניים וחצי ליטר מים
  - rules: שתו שתיים נקודה חמש ליטר מים.
  - rules + DictaBERT: שתו שתיים נקודה חמש ליטר מים.
- **dec-hours** (dev; wrong in rules, rules + DictaBERT): הנסיעה לוקחת 3.5 שעות.
  - gold: הנסיעה לוקחת שלוש וחצי שעות
  - rules: הנסיעה לוקחת שלוש נקודה חמש שעות.
  - rules + DictaBERT: הנסיעה לוקחת שלוש נקודה חמש שעות.
- **dec-half-mg** (dev; wrong in rules, rules + DictaBERT): מינון של 0.5 מ"ג.
  - gold: מינון של חצי מיליגרם
  - rules: מינון של אפס נקודה חמש מיליגרם.
  - rules + DictaBERT: מינון של אפס נקודה חמש מיליגרם.
- **dec-fever** (dev; wrong in rules, rules + DictaBERT): חום של 38.5 מעלות.
  - gold: חום של שלושים ושמונה וחצי מעלות
  - rules: חום של שלושים ושמונה נקודה חמש מעלות.
  - rules + DictaBERT: חום של שלושים ושמונה נקודה חמש מעלות.
- **dec-km** (test; wrong in rules, rules + DictaBERT): הליכה של 1.5 ק"מ.
  - gold: הליכה של קילומטר וחצי
  - rules: הליכה של אחת נקודה חמש קילומטר.
  - rules + DictaBERT: הליכה של אחת נקודה חמש קילומטר.
- **dec-pct** (test; wrong in rules, rules + DictaBERT): ריבית של 4.5%.
  - gold: ריבית של ארבעה וחצי אחוז
  - rules: ריבית של ארבע נקודה חמש אחוז.
  - rules + DictaBERT: ריבית של ארבע נקודה חמש אחוז.
- **frac-half** (dev; wrong in rules, rules + DictaBERT): הוסיפו 1/2 כוס חלב.
  - gold: הוסיפו חצי כוס חלב
  - rules: הוסיפו 1/2 כוס חלב.
  - rules + DictaBERT: הוסיפו 1/2 כוס חלב.
- **frac-three-quarters** (dev; wrong in rules, rules + DictaBERT): 3/4 מהמטופלים השתפרו.
  - gold: שלושה רבעים מהמטופלים השתפרו
  - rules: 3/4 מהמטופלים השתפרו.
  - rules + DictaBERT: 3/4 מהמטופלים השתפרו.
- **frac-quarter** (test; wrong in rules, rules + DictaBERT): קחו 1/4 כפית מלח.
  - gold: קחו רבע כפית מלח
  - rules: קחו 1/4 כפית מלח.
  - rules + DictaBERT: קחו 1/4 כפית מלח.
- **frac-third** (test; wrong in rules, rules + DictaBERT): כ-1/3 מהתושבים.
  - gold: כשליש מהתושבים
  - rules: כ-1/3 מהתושבים.
  - rules + DictaBERT: כ-1/3 מהתושבים.
- **frac-symbol** (test; wrong in rules, rules + DictaBERT): ½ כוס סוכר.
  - gold: חצי כוס סוכר
  - rules: ½ כוס סוכר.
  - rules + DictaBERT: ½ כוס סוכר.
- **money-agorot** (dev; wrong in rules, rules + DictaBERT): זה עולה 99.90 ש"ח.
  - gold: זה עולה תשעים ותשעה שקלים ותשעים אגורות
  - rules: זה עולה תשעים ותשע נקודה תשעים שקלים.
  - rules + DictaBERT: זה עולה תשעים ותשע נקודה תשעים שקלים.
- **money-symbol** (dev; wrong in rules, rules + DictaBERT): המחיר ₪12.50 לק"ג.
  - gold: המחיר שנים עשר שקלים וחמישים אגורות לקילוגרם
  - rules: המחיר שתים עשרה נקודה חמישים ₪ לקילוגרם.
  - rules + DictaBERT: המחיר שתים עשרה נקודה חמישים ₪ לקילוגרם.
- **money-dollar** (test; wrong in rules, rules + DictaBERT): המנוי עולה $9.99 לחודש.
  - gold: המנוי עולה תשעה דולר ותשעים ותשעה סנט לחודש
  - rules: המנוי עולה תשע נקודה תשעים ותשע דולר לחודש.
  - rules + DictaBERT: המנוי עולה תשע נקודה תשעים ותשע דולר לחודש.
- **money-agorot-only** (test; wrong in rules, rules + DictaBERT): היטל של 0.30 ש"ח.
  - gold: היטל של שלושים אגורות
  - rules: היטל של אפס נקודה שלושים שקלים.
  - rules + DictaBERT: היטל של אפס נקודה שלושים שקלים.
- **ord-place** (dev; wrong in rules, rules + DictaBERT): הגיע למקום ה-2.
  - gold: הגיע למקום השני
  - rules: הגיע למקום השתיים.
  - rules + DictaBERT: הגיע למקום השתיים.
- **ord-time** (dev; wrong in rules, rules + DictaBERT): בפעם ה-3 זה עבד.
  - gold: בפעם השלישית זה עבד
  - rules: בפעם השלוש זה עבד.
  - rules + DictaBERT: בפעם השלוש זה עבד.
- **ord-floor** (dev; wrong in rules, rules + DictaBERT): המרפאה בקומה ה-4.
  - gold: המרפאה בקומה הרביעית
  - rules: המרפאה בקומה הארבע.
  - rules + DictaBERT: המרפאה בקומה הארבע.
- **ord-day-month** (dev; wrong in rules, rules + DictaBERT): התשלום ב-10 בחודש.
  - gold: התשלום בעשרה בחודש
  - rules: התשלום בעשר בחודש.
  - rules + DictaBERT: התשלום בעשר בחודש.
- **ord-treatment** (test; wrong in rules, rules + DictaBERT): זה הטיפול ה-5.
  - gold: זה הטיפול החמישי
  - rules: זה הטיפול החמש.
  - rules + DictaBERT: זה הטיפול החמש.
- **ord-dose** (test; wrong in rules, rules + DictaBERT): המנה ה-2 ניתנת אחרי חודש.
  - gold: המנה השנייה ניתנת אחרי חודש
  - rules: המנה השתיים ניתנת אחרי חודש.
  - rules + DictaBERT: המנה השתיים ניתנת אחרי חודש.
- **ord-week** (test; wrong in rules, rules + DictaBERT): בשבוע ה-12 להריון.
  - gold: בשבוע השנים עשר להריון
  - rules: בשבוע השתים עשרה להריון.
  - rules + DictaBERT: בשבוע השתים עשרה להריון.
- **ord-day-month2** (test; wrong in rules, rules + DictaBERT): עד ה-15 בחודש.
  - gold: עד החמישה עשר בחודש
  - rules: עד החמש עשרה בחודש.
  - rules + DictaBERT: עד החמש עשרה בחודש.
- **ord-first** (test; wrong in rules, rules + DictaBERT): ביום ה-1 לטיפול.
  - gold: ביום הראשון לטיפול
  - rules: ביום האחת לטיפול.
  - rules + DictaBERT: ביום האחת לטיפול.
- **weekday** (dev; wrong in rules, rules + DictaBERT): המרפאה פתוחה בימים א'-ה'.
  - gold: המרפאה פתוחה בימים ראשון עד חמישי
  - rules: המרפאה פתוחה בימים א'-ה'.
  - rules + DictaBERT: המרפאה פתוחה בימים א'-ה'.
- **weekday-one** (dev; wrong in rules, rules + DictaBERT): נתראה ביום ב'.
  - gold: נתראה ביום שני
  - rules: נתראה ביום ב'.
  - rules + DictaBERT: נתראה ביום ב'.
- **weekday-friday** (test; wrong in rules, rules + DictaBERT): סגור ביום ו' ובשבת.
  - gold: סגור ביום שישי ובשבת
  - rules: סגור ביום ו' ובשבת.
  - rules + DictaBERT: סגור ביום ו' ובשבת.
- **weekday-range** (test; wrong in rules, rules + DictaBERT): קבלת קהל ימים ב'-ד' 10:00-13:00.
  - gold: קבלת קהל ימים שני עד רביעי עשר עד שלוש עשרה
  - rules: קבלת קהל ימים ב'-ד' עשר-שלוש עשרה.
  - rules + DictaBERT: קבלת קהל ימים ב'-ד' עשר-שלוש עשרה.
- **phone-mobile** (dev; wrong in rules, rules + DictaBERT): התקשרו ל-054-1234567.
  - gold: התקשרו לאפס חמש ארבע אחת שתיים שלוש ארבע חמש שש שבע
  - rules: התקשרו לחמישים וארבע-מיליון מאתיים שלושים וארבעה אלף חמש מאות שישים ושבע.
  - rules + DictaBERT: התקשרו לחמישים וארבע-מיליון מאתיים שלושים וארבעה אלף חמש מאות שישים ושבע.
- **phone-star** (dev; wrong in rules, rules + DictaBERT): חייגו *2700.
  - gold: חייגו כוכבית שתיים שבע אפס אפס
  - rules: חייגו אלפיים ושבע מאות.
  - rules + DictaBERT: חייגו אלפיים ושבע מאות.
- **phone-landline** (test; wrong in rules, rules + DictaBERT): הטלפון במשרד 03-6543210.
  - gold: הטלפון במשרד אפס שלוש שש חמש ארבע שלוש שתיים אחת אפס
  - rules: הטלפון במשרד שלוש-שישה מיליון חמש מאות ארבעים ושלושה אלף מאתיים ועשר.
  - rules + DictaBERT: הטלפון במשרד שלושה-שישה מיליון חמש מאות ארבעים ושלושה אלף מאתיים ועשר.
- **phone-800** (test; wrong in rules, rules + DictaBERT): מוקד 1-800-300-400.
  - gold: מוקד אחת שמונה אפס אפס שלוש אפס אפס ארבע אפס אפס
  - rules: מוקד אחת-שמונה מאות-שלוש מאות-ארבע מאות.
  - rules + DictaBERT: מוקד אחת-שמונה מאות-שלוש מאות-ארבע מאות.
- **phone-star2** (test; wrong in rules, rules + DictaBERT): או ב-*6050.
  - gold: או בכוכבית שש אפס חמש אפס
  - rules: או בששת אלפים וחמישים.
  - rules + DictaBERT: או בששת אלפים וחמישים.
- **label-page** (dev; wrong in rules, rules + DictaBERT): ראו עמ' 12.
  - gold: ראו עמוד שתים עשרה
  - rules: ראו עמ' שתים עשרה.
  - rules + DictaBERT: ראו עמ' שתים עשרה.
- **neg-temp** (dev; wrong in rules, rules + DictaBERT): טמפרטורה של -5 מעלות בלילה.
  - gold: טמפרטורה של מינוס חמש מעלות בלילה
  - rules: טמפרטורה של חמש מעלות בלילה.
  - rules + DictaBERT: טמפרטורה של חמש מעלות בלילה.
- **neg-test** (test; wrong in rules, rules + DictaBERT): הטמפרטורה תרד עד -2 מעלות.
  - gold: הטמפרטורה תרד עד מינוס שתיים מעלות
  - rules: הטמפרטורה תרד עד שתי מעלות.
  - rules + DictaBERT: הטמפרטורה תרד עד שתי מעלות.
- **abbr-total** (dev; wrong in rules, rules + DictaBERT): סה"כ 3 ביקורים.
  - gold: סך הכל שלושה ביקורים
  - rules: סה"כ שלושה ביקורים.
  - rules + DictaBERT: סה"כ שלושה ביקורים.
- **abbr-afternoon** (dev; wrong in rules, rules + DictaBERT): פתוח גם אחה"צ.
  - gold: פתוח גם אחר הצהריים
  - rules: פתוח גם אחה"צ.
  - rules + DictaBERT: פתוח גם אחה"צ.
- **abbr-etc** (dev; wrong in rules, rules + DictaBERT): תרופות, ויטמינים וכד'.
  - gold: תרופות ויטמינים וכדומה
  - rules: תרופות, ויטמינים וכד'.
  - rules + DictaBERT: תרופות, ויטמינים וכד'.
- **abbr-boulevard** (dev; wrong in rules, rules + DictaBERT): המשרד בשד' רוטשילד 22, ת"א.
  - gold: המשרד בשדרות רוטשילד עשרים ושתיים תל אביב
  - rules: המשרד בשד' רוטשילד עשרים ושתיים, תל אביב.
  - rules + DictaBERT: המשרד בשד' רוטשילד עשרים ושתיים, תל אביב.
- **abbr-company** (dev; wrong in rules, rules + DictaBERT): התקשרו לחב' החשמל.
  - gold: התקשרו לחברת החשמל
  - rules: התקשרו לחב' החשמל.
  - rules + DictaBERT: התקשרו לחב' החשמל.
- **abbr-area** (dev; wrong in rules, rules + DictaBERT): דירה של 80 מ"ר.
  - gold: דירה של שמונים מטר רבוע
  - rules: דירה של שמונים מ"ר.
  - rules + DictaBERT: דירה של שמונים מ"ר.
- **abbr-meaning** (test; wrong in rules, rules + DictaBERT): ז"א שצריך הפניה.
  - gold: זאת אומרת שצריך הפניה
  - rules: ז"א שצריך הפניה.
  - rules + DictaBERT: ז"א שצריך הפניה.
- **abbr-morning** (test; wrong in rules, rules + DictaBERT): בשעות לפנה"צ.
  - gold: בשעות לפני הצהריים
  - rules: בשעות לפנה"צ.
  - rules + DictaBERT: בשעות לפנה"צ.
- **abbr-section** (test; wrong in rules, rules + DictaBERT): לפי סע' 4 בחוק.
  - gold: לפי סעיף ארבע בחוק
  - rules: לפי סע' ארבע בחוק.
  - rules + DictaBERT: לפי סע' ארבע בחוק.
- **abbr-units** (test; wrong in rules, rules + DictaBERT): קיבלתם 3 יח' דם.
  - gold: קיבלתם שלוש יחידות דם
  - rules: קיבלתם שלוש יח' דם.
  - rules + DictaBERT: קיבלתם שלוש יח' דם.
- **abbr-total2** (test; wrong in rules, rules + DictaBERT): בסה"כ 2 בקשות.
  - gold: בסך הכל שתי בקשות
  - rules: בסה"כ שתי בקשות.
  - rules + DictaBERT: בסה"כ שתי בקשות.
- **label-room** (test; wrong in rules + DictaBERT): היכנסו לחדר 3.
  - gold: היכנסו לחדר שלוש
  - rules + DictaBERT: היכנסו לחדר שלושה.
