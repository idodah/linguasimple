# Hebrew agreement check `v1`

- 40 sentences (eval_data/morphology/agreement.tsv): 20 correct, 20 with one planted error
- DictaBERT-joint `7b1256f`, sentence-level detection

| Precision | Recall | F1 | False alarms on correct sentences |
| --- | --- | --- | --- |
| 100% | 50% | 0.67 | 0/20 |

| Planted error | Detected | With the right relation |
| --- | --- | --- |
| subject-verb | 4/10 | 3/10 |
| noun-adjective | 6/10 | 6/10 |

Misses and false alarms:

- e02 (missed subject-verb): הילדה הקטנה הלך לבית הספר. gender
- e06 (missed subject-verb): האוטובוס הגיעה באיחור קל. gender
- e07 (missed subject-verb): המשפחה שלנו גר בעיר קטנה. gender
- e08 (missed subject-verb): הסטודנטים הזרים למדה עברית במשך שנה. gender and number
- e09 (missed subject-verb): התרופה הזאת עוזר נגד כאבי ראש. gender
- e10 (missed subject-verb): הפגישה החשובה התחיל בזמן. gender
- e12 (missed noun-adjective): הילדה הקטן הלכה לבית הספר. gender
- e13 (missed noun-adjective): המכונית האדום חנתה ליד הבית. gender
- e15 (missed noun-adjective): הנהג הזהירה עצר ברמזור האדום. gender
- e18 (missed noun-adjective): קנינו ספרים חדשה. known miss (Day 3)

## Flags on real outputs (`results/clts/fleurs-n50`, en-he raw outputs)

12 of 250 Hebrew outputs flagged by the current checker. Review each: is it a real error?

- `fleurs-1759` `composition_ts`: ד"ר Malar Balasubramanian, בת 29, נמצאה ב-Blue Ash, Ohio, פרבר כ-15 מייל צפונית ל-Cincinnati, שוכבת לצד הדרך בחולצת T-shirt ותחתונים, במצב שנראה כמצב של תרופות רבות.
  - Hebrew agreement: subject 'ד"ר' (masculine singular) and its predicate 'נמצאה' (feminine singular) differ in gender.
- `fleurs-1759` `composition_st`: ד"ר מאלאר באלאסוברמניאן, בת 29, נמצאה שוכבת על הקרקע לצד הדרך בבלו אש, אוהיו, כ-15 מייל צפונית לסינסינטי, לבושה בחולצת T-shirt ותחתונים ונראתה ככל הנראה תחת השפעה כבדה של תרופות.
  - Hebrew agreement: subject 'ד"ר' (masculine singular) and its predicate 'נמצאה' (feminine singular) differ in gender.
- `fleurs-1759` `decomposition_ts`: ד"ר מלאר בלסוברמניאן, בת 29, נמצאה ב-Blue Ash, אוהיו, פרבר כ-15 מייל צפונית לסינסינטי, כשהיא שוכבת על הקרקע לצד הדרך בחולצת T ובתחתונים, ונראתה במצב של השפעת תרופות כבדה.
  - Hebrew agreement: subject 'ד"ר' (masculine singular) and its predicate 'נמצאה' (feminine singular) differ in gender.
- `fleurs-1759` `decomposition_st`: ד"ר מלאר בלסוברמניאן, בת 29, נמצאה ב-Blue Ash, אוהיו, כ-15 מייל צפונית לסינסינטי, שוכבת על הקרקע לצד הדרך בחולצת T-shirt ותחתונים ונראתה תחת השפעת תרופות רבות.
  - Hebrew agreement: subject 'ד"ר' (masculine singular) and its predicate 'נמצאה' (feminine singular) differ in gender.
- `fleurs-1875` `decomposition_st`: 20 אחוז מהמים שזורמים מנהרות כדור הארץ אל האוקיינוסים מגיעים מהאמזונס.
  - Hebrew agreement: subject 'אחוז' (masculine singular) and its predicate 'מגיעים' (masculine plural) differ in number.
- `fleurs-1896` `decomposition_st`: התעמלות ארצות הברית וה-USOC חולקות את אותה מטרה: להפוך את ההתעמלות וספורט אחרים לבטוחים ככל האפשר, כך שספורטאים יוכלו להגשים את חלומותיהם בסביבה בטוחה, חיובית ומעצימה.
  - Hebrew agreement: subject 'התעמלות' (feminine singular) and its predicate 'חולקות' (feminine plural) differ in number.
- `fleurs-1946` `direct`: מדיניות הביטול משתנה, אבל נכון לסוף מרץ רוב מדיניות הביטול המבוססות על נגיף הקורונה לא מתארכות עד יולי 2020, אז היו אמורים להתקיים האולימפיאדה.
  - Hebrew agreement: subject 'מדיניות' (feminine singular) and its predicate 'משתנה' (masculine singular) differ in gender.
  - Hebrew agreement: subject 'רוב' (masculine singular) and its predicate 'מתארכות' (feminine plural) differ in gender and number.
- `fleurs-1946` `composition_ts`: מדיניות הביטול משתנה, אך נכון לסוף מרץ רוב מדיניות הביטול בגלל נגיף הקורונה לא תקפות עד יולי 2020, מועד האולימפיאדה המתוכנן.
  - Hebrew agreement: subject 'מדיניות' (feminine singular) and its predicate 'משתנה' (masculine singular) differ in gender.
  - Hebrew agreement: subject 'רוב' (masculine singular) and its predicate 'תקפות' (feminine plural) differ in gender and number.
  - Hebrew agreement: subject 'מדיניות' (feminine singular) and its predicate 'תקפות' (feminine plural) differ in number.
- `fleurs-1946` `composition_st`: מדיניות הביטול משתנה, אך נכון לסוף מרץ רוב מדיניות הביטול המבוססות על נגיף הקורונה אינן חלות עד יולי 2020, אז היו אמורים להתקיים האולימפיאדה.
  - Hebrew agreement: subject 'מדיניות' (feminine singular) and its predicate 'משתנה' (masculine singular) differ in gender.
  - Hebrew agreement: subject 'רוב' (masculine singular) and its predicate 'חלות' (feminine plural) differ in gender and number.
- `fleurs-1946` `decomposition_ts`: מדיניות הביטול משתנה, אך נכון לסוף מרץ רוב מדיניות הביטול המבוססות על נגיף הקורונה אינן נמשכות עד יולי 2020, אז היו אמורים להתקיים המשחקים האולימפיים.
  - Hebrew agreement: subject 'מדיניות' (feminine singular) and its predicate 'משתנה' (masculine singular) differ in gender.
  - Hebrew agreement: subject 'רוב' (masculine singular) and its predicate 'נמשכות' (feminine plural) differ in gender and number.
- `fleurs-1946` `decomposition_st`: מדיניות הביטול שונה, אך עד סוף מרץ רוב מדיניות הביטול הקשורה לקורונה לא כיסתה את יולי 2020, כאשר האולימפיאדה הייתה אמורה להתקיים.
  - Hebrew agreement: subject 'מדיניות' (feminine singular) and its predicate 'שונה' (masculine singular) differ in gender.
- `fleurs-1973` `composition_st`: להיות ב"טרופיים הגבוהים" רק כמה מעלות צפונית לקו המשווה פירושו שתצטרך להתמודד תמיד עם חום, וכאשר השמיים בהירים, גם עם שמש חזקה.
  - Hebrew agreement: adjective 'בהירים' (masculine plural) and noun 'פירושו' (masculine singular) differ in number.
