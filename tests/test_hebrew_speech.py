import pytest

from linguasimple.core.types import Lang
from linguasimple.hebrew.acronyms import expand_acronyms
from linguasimple.hebrew.dates import time_words, verbalize_dates_and_times
from linguasimple.speech_prep.prepare import speech_text


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("עד 31/03/2027", "עד שלושים ואחד במרץ אלפיים עשרים ושבע"),
        ("ב-1.5.2026 נכנס", "באחד במאי אלפיים עשרים ושש נכנס"),
        ("מ-02/11/27", "משניים בנובמבר אלפיים עשרים ושבע"),
        ("ב-15 בינואר", "בחמישה עשר בינואר"),
        ("התור ב-12 01 2027", "התור בשנים עשר בינואר אלפיים עשרים ושבע"),
        ("קומה 3 4 2500 אנשים", "קומה 3 4 2500 אנשים"),
        ("בשעה 10:30", "בשעה עשר וחצי"),
        ("ב-14:15", "בארבע עשרה ורבע"),
        ("עד 08:00", "עד שמונה"),
        ("ב-00:05", "בחצות וחמש"),
        ("בשעה 9:40", "בשעה תשע ארבעים"),
        ("בשעה 10:20", "בשעה עשר ועשרים"),
    ],
)
def test_dates_and_times(text: str, spoken: str) -> None:
    assert verbalize_dates_and_times(text) == spoken


@pytest.mark.parametrize("text", ["32/13/2027", "25:99", "גרסה 1.2"])
def test_invalid_dates_and_times_untouched(text: str) -> None:
    assert verbalize_dates_and_times(text) == text


def test_time_words() -> None:
    assert time_words(12, 0) == "שתים עשרה"
    assert time_words(7, 45) == "שבע ארבעים וחמש"


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("שירת בצה״ל", "שירת בצַהַל"),
        ('מנכ"ל החברה והרמטכ"ל', "מַנְכָּל החברה והרַמַטְכָּל"),
        ('גר בת"א', "גר בתל אביב"),
        ("פנה לד״ר כהן", "פנה לדוקטור כהן"),
        ("לפי חוות דעת עו״ד", "לפי חוות דעת עורך דין"),
        ("רח׳ הרצל", "רחוב הרצל"),
        ("ספרים, מחברות וכו׳", "ספרים, מחברות וכולי"),
        ("דוח רגיל", "דוח רגיל"),
    ],
)
def test_acronyms(text: str, spoken: str) -> None:
    assert expand_acronyms(text) == spoken


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("קחו 2 טבליות של 500 מ״ג.", "קחו שתי טבליות של חמש מאות מיליגרם."),
        (
            "התור נקבע ל-12/01/2027 בשעה 9:30 בקופ״ח.",
            "התור נקבע לשנים עשר בינואר אלפיים עשרים ושבע בשעה תשע וחצי בקופת חולים.",
        ),
        ("העלות היא 40 ש״ח.", "העלות היא ארבעים שקלים."),
    ],
)
def test_full_hebrew_speech_pipeline(text: str, spoken: str) -> None:
    assert speech_text(text, Lang.HE) == spoken


def test_english_left_for_the_tts_engine() -> None:
    assert speech_text("Take 2 tablets at 10:30.", Lang.EN) == "Take 2 tablets at 10:30."


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("נתראה ביום ב'", "נתראה ביום שני"),
        ("בימים א'-ה'", "בימים ראשון עד חמישי"),
        ("שעות הקבלה 8:00-12:00", "שעות הקבלה שמונה עד שתים עשרה"),
        ("ב-2027-03-31", "בשלושים ואחד במרץ אלפיים עשרים ושבע"),
    ],
)
def test_weekdays_iso_dates_and_time_ranges(text: str, spoken: str) -> None:
    from linguasimple.hebrew.dates import verbalize_dates_and_times

    assert verbalize_dates_and_times(text) == spoken
