import pytest

from linguasimple.core.types import Lang
from linguasimple.hebrew.itn import inverse_normalize, itn_transcript
from linguasimple.providers.asr import Transcript


@pytest.mark.parametrize(
    ("spoken", "written"),
    [
        ("בשבע וחצי בבוקר", "ב-7:30 בבוקר"),
        ("ברבע לשמונה", "ב-7:45"),
        ("בשבע ועשרים", "ב-7:20"),
        ("בשעה שמונה", "בשעה 8"),
        ("בשלושה באפריל אלפיים עשרים ושש", "ב-3 באפריל 2026"),
        ("בשנת אלף תשע מאות שמונים ושמונה", "בשנת 1988"),
        ("מאה עשרים ושניים שקל", "122 ₪"),
        ("שבעה שקלים ותשעים אגורות", "7.90 ₪"),
        ("עשרים אחוז", "20%"),
        ("שלושה וחצי מיליון", "3.5 מיליון"),
        ("לארבעה וחצי אחוזים", "ל-4.5%"),  # a quantity, not 4:30, after ל
        ("התור בשעה 10 ורבע", "התור בשעה 10:15"),  # digits with the fraction as a word
        ("ב-7 וחצי בערב", "ב-7:30 בערב"),
        ("3 וחצי מיליון", "3.5 מיליון"),
        ("‫האוטובוס יוצא ב-6:45.", "האוטובוס יוצא ב-6:45."),  # direction mark dropped
        ("עשרים וחמישה אלף איש", "25,000 איש"),
        ("שתים עשרה שעות", "12 שעות"),
        ("במאה העשרים", "במאה ה-20"),
        ("שתיים נקודה חמש קילו", "2.5 קילו"),
        ("ששישה אינצ'ים", "ש-6 אינצ'ים"),
        ("בין חמישה לעשרים אנשים", "בין 5 ל-20 אנשים"),
        ("אפס חמש ארבע שלוש שתיים אחת אחת שתיים שלוש ארבע", "054-3211234"),
    ],
)
def test_written_as_numbers(spoken: str, written: str) -> None:
    assert inverse_normalize(spoken) == written


@pytest.mark.parametrize(
    "text",
    [
        "יש לי שני ילדים ופעם אחת הייתי באילת",
        "אחד הדברים החשובים",
        "באר שבע",
        "אלף תודות",
        "יש לי מאה סיבות",
        "יש שם מאות אנשים",
        "בשלושה וארבעה ימים",  # a second count, not 3:04
        "השיעור מתחיל בתשע",  # an hour alone is ambiguous
    ],
)
def test_words_that_stay_words(text: str) -> None:
    assert inverse_normalize(text) == text


def test_digits_style_converts_small_numbers() -> None:
    assert inverse_normalize("יש לי שלושה ילדים", style="digits") == "יש לי 3 ילדים"


def _transcript(text: str, language: Lang | None = Lang.HE) -> Transcript:
    return Transcript(text, language, None, "test", 0.0, False)


def test_transcript_keeps_what_was_heard() -> None:
    out = itn_transcript(_transcript("הפגישה בשבע וחצי"))
    assert out.text == "הפגישה ב-7:30"
    assert out.heard == "הפגישה בשבע וחצי"
    assert out.numbers == ({"heard": "בשבע וחצי", "written": "ב-7:30"},)


def test_transcript_other_language_or_no_numbers_unchanged() -> None:
    english = _transcript("at seven thirty", Lang.EN)
    assert itn_transcript(english) is english
    plain = _transcript("שלום לך")
    assert itn_transcript(plain) is plain
