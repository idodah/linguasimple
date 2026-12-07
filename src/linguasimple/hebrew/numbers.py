"""Hebrew number verbalization for TTS, with gender agreement.

Hebrew numbers agree in gender with the counted noun: "2 טבליות" is read "שתי טבליות" (feminine)
but "2 ימים" is "שני ימים" (masculine). Numbers that count nothing (ages, years, page numbers)
use the feminine counting form: "גיל 65" -> "גיל שישים וחמש".

The counted noun's gender comes from DictaBERT when it is installed (see morphology.py).
Otherwise, and for numbers the parse does not cover, a lexicon of units and exceptions plus
plural-suffix rules (-ות feminine, -ים masculine) is used.
Dates and times (12/03/2024, 10:30) are left as digits for now.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Literal

Gender = Literal["m", "f"]

_UNITS = {
    "f": ["", "אחת", "שתיים", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע"],
    "m": ["", "אחד", "שניים", "שלושה", "ארבעה", "חמישה", "שישה", "שבעה", "שמונה", "תשעה"],
}
_TEN = {"f": "עשר", "m": "עשרה"}
_TEENS = {
    "f": ["", "אחת עשרה", "שתים עשרה", "שלוש עשרה", "ארבע עשרה", "חמש עשרה", "שש עשרה",
          "שבע עשרה", "שמונה עשרה", "תשע עשרה"],
    "m": ["", "אחד עשר", "שנים עשר", "שלושה עשר", "ארבעה עשר", "חמישה עשר", "שישה עשר",
          "שבעה עשר", "שמונה עשר", "תשעה עשר"],
}  # fmt: skip
_TENS = ["", "", "עשרים", "שלושים", "ארבעים", "חמישים", "שישים", "שבעים", "שמונים", "תשעים"]
_THOUSANDS_CONSTRUCT = ["", "", "", "שלושת", "ארבעת", "חמשת", "ששת", "שבעת", "שמונת", "תשעת",
                        "עשרת"]  # fmt: skip
_TWO_CONSTRUCT = {"f": "שתי", "m": "שני"}

MAX_VERBALIZED = 999_999_999_999


def _below_100(n: int, g: Gender) -> list[str]:
    if n == 0:
        return []
    if n < 10:
        return [_UNITS[g][n]]
    if n == 10:
        return [_TEN[g]]
    if n < 20:
        return [_TEENS[g][n - 10]]
    tens, unit = divmod(n, 10)
    return [_TENS[tens], *([_UNITS[g][unit]] if unit else [])]


def _below_1000(n: int, g: Gender) -> list[str]:
    hundreds, rest = divmod(n, 100)
    parts: list[str] = []
    if hundreds == 1:
        parts.append("מאה")
    elif hundreds == 2:
        parts.append("מאתיים")
    elif hundreds:
        parts.append(f"{_UNITS['f'][hundreds]} מאות")
    return parts + _below_100(rest, g)


def _scaled(count: int, word: str) -> str:
    """'מיליון' / 'שני מיליון' / 'שלושה מיליון' ... (scale words are masculine)."""
    if count == 1:
        return word
    if count == 2:
        return f"שני {word}"
    return f"{_join(_cardinal_parts(count, 'm'))} {word}"


def _thousands(count: int) -> str:
    if count == 1:
        return "אלף"
    if count == 2:
        return "אלפיים"
    if count <= 10:
        return f"{_THOUSANDS_CONSTRUCT[count]} אלפים"
    return f"{_join(_cardinal_parts(count, 'm'))} אלף"


def _cardinal_parts(n: int, g: Gender) -> list[str]:
    billions, rest = divmod(n, 1_000_000_000)
    millions, rest = divmod(rest, 1_000_000)
    thousands, rest = divmod(rest, 1000)
    parts: list[str] = []
    if billions:
        parts.append(_scaled(billions, "מיליארד"))
    if millions:
        parts.append(_scaled(millions, "מיליון"))
    if thousands:
        parts.append(_thousands(thousands))
    return parts + _below_1000(rest, g)


def _join(parts: list[str]) -> str:
    """Hebrew joins the last component with ו: מאה עשרים ושלוש, אלף ומאה."""
    if len(parts) > 1:
        parts = [*parts[:-1], "ו" + parts[-1]]
    return " ".join(parts)


def cardinal(n: int, gender: Gender = "f") -> str:
    """Absolute cardinal: 2 -> שתיים / שניים, 2024 -> אלפיים עשרים וארבע."""
    if n < 0:
        return "מינוס " + cardinal(-n, gender)
    if n == 0:
        return "אפס"
    if n > MAX_VERBALIZED:
        raise ValueError(f"number too large to verbalize: {n}")
    return _join(_cardinal_parts(n, gender))


def before_noun(n: int, gender: Gender) -> str:
    """A number standing before its noun: only a bare 2 takes the construct form (שתי/שני)."""
    return _TWO_CONSTRUCT[gender] if n == 2 else cardinal(n, gender)


def decimal(integer: int, fraction: str) -> str:
    """3.5 -> שלוש נקודה חמש; 0.05 -> אפס נקודה אפס חמש (counting form)."""
    if fraction.startswith("0"):
        frac = " ".join(cardinal(int(d), "f") for d in fraction)
    else:
        frac = cardinal(int(fraction), "f")
    return f"{cardinal(integer, 'f')} נקודה {frac}"


# --- Counted-noun gender ----------------------------------------------------------------------

_MASCULINE = {
    # units and currencies
    "אחוז", "אחוזים", "שקל", "שקלים", "ש\"ח", "₪", "דולר", "דולרים", "יורו", "אירו",
    "גרם", "גרמים", "ק\"ג", "קילו", "קילוגרם", "מ\"ג", "מיליגרם", "מ\"ל", "מיליליטר", "ליטר",
    "ליטרים", "מטר", "מטרים", "ס\"מ", "סנטימטר", "מילימטר", "ק\"מ", "קילומטר", "קילומטרים",
    "מיליון", "מיליארד", "יום", "חודש", "שבוע",
    # masculine nouns with a feminine-looking plural (-ות) or singular (-ה, -ת)
    "שבועות", "לילות", "מקומות", "חלונות", "קולות", "רחובות", "אבות", "שולחנות", "כוחות",
    "דורות", "חובות", "ארונות", "כיסאות", "מזלות", "פתרונות", "עקרונות", "זוגות", "חלומות",
    "בית", "לילה", "זית", "שירות", "צוות",
}  # fmt: skip
_FEMININE = {
    # feminine nouns with a masculine-looking plural (-ים)
    "שנים", "נשים", "ערים", "מילים", "פעמים", "ביצים", "אבנים", "דרכים", "ידיים",
    "רגליים", "עיניים", "אוזניים", "שיניים", "יונים", "נמלים", "תאנים", "כבשים",
    "שנה", "שעה", "דקה", "שנייה", "טבליה", "פעם", "יחידה", "מעלה",
}  # fmt: skip
# Words before a number that make it a label, not a count: "גיל 65", "בשנת 2024", "עמוד 3".
_LABEL_WORDS = {
    "גיל", "שנת", "עמוד", "סעיף", "פרק", "חדר", "קומה", "קו", "כביש", "מספר", "טלפון", "גרסה",
    "תיקון", "דירה", "רחוב", "שער", "רציף", "מס'", "מס׳", "כיתה", "אוטובוס", "שלב",
}  # fmt: skip
_HE_PREFIXES = "ובכלמהש"


_NIKUD = re.compile("[֑-ׇ]")  # vowel points and accents (explicit nikud in the text)


def _plain(word: str) -> str:
    return _NIKUD.sub("", word).replace("״", '"').replace("׳", "'")


def noun_gender(word: str) -> Gender | None:
    """Gender of a counted noun, or None when the word does not look like one."""
    w = _plain(word)
    if w in _MASCULINE:
        return "m"
    if w in _FEMININE:
        return "f"
    if w.endswith("ות"):
        return "f"
    if w.endswith("ים"):
        return "m"
    return None


def _is_label(word: str | None) -> bool:
    if not word:
        return False
    w = _plain(word)
    while w and w not in _LABEL_WORDS and len(w) > 2 and w[0] in _HE_PREFIXES:
        w = w[1:]
    return w in _LABEL_WORDS


# --- Text rewriting ---------------------------------------------------------------------------

_SHEKEL_BEFORE = re.compile(r"₪\s?(\d[\d,]*(?:\.\d+)?)")
_NUMBER = re.compile(
    r"(?<![\w\d])"
    r"(?P<prefix>(?:[ובכלמהש][\u0591-\u05c7]*){1,3})?(?P<sep>[-־‐–])?"
    r"(?P<num>\d(?:[\d,.:/]*\d)?)"
    r"(?P<pct>%)?"
)
# Words may carry nikud (marks U+0591-U+05C7 between the letters).
_NEXT_WORD = re.compile("\\s+(?P<word>[א-ת][א-ת\u0591-\u05c7\"״׳']*|₪)")
_PREV_WORD = re.compile("(?P<word>[א-ת][א-ת\u0591-\u05c7\"״׳']*)\\s*$")
_THOUSANDS_SEP = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")


def _parse(raw: str) -> tuple[int, str | None] | None:
    """(integer, fraction digits) or None for dates, times, lists and other non-numbers."""
    if ":" in raw or "/" in raw or raw.count(".") > 1:
        return None
    if "," in raw:
        if not _THOUSANDS_SEP.match(raw):
            return None
        raw = raw.replace(",", "")
    integer, _, fraction = raw.partition(".")
    return int(integer), (fraction or None)


def normalize_shekel(text: str) -> str:
    """₪120 -> 120 ₪, so the currency follows the number like any counted noun."""
    return _SHEKEL_BEFORE.sub(r"\1 ₪", text)


def verbalize_numbers(text: str, counted: Mapping[int, str] | None = None) -> str:
    """Rewrite digits in Hebrew text as gender-agreeing Hebrew words for TTS.

    `counted` (from DictaBERT, keyed by the offset of each number's first digit in
    normalize_shekel(text)) gives the counted noun's gender, or "label" when the number counts
    nothing. Numbers it does not cover fall back to the word-ending rules and lexicons above.
    """
    text = normalize_shekel(text)
    out: list[str] = []
    pos = 0
    for m in _NUMBER.finditer(text):
        if m.start() < pos:
            continue
        parsed = _parse(m.group("num"))
        if parsed is None or parsed[0] > MAX_VERBALIZED:
            continue
        integer, fraction = parsed
        prefix = m.group("prefix") or ""
        end = m.end()
        prev = _PREV_WORD.search(text, 0, m.start())
        nxt = _NEXT_WORD.match(text, end)
        noun = nxt.group("word") if nxt else None
        hint = counted.get(m.start("num")) if counted else None
        if hint in ("m", "f"):
            gender: Gender | None = hint  # type: ignore[assignment]
        elif hint == "label":
            gender = None
        else:
            gender = noun_gender(noun) if noun and not m.group("pct") else None
            if _is_label(prev.group("word") if prev else None):
                gender = None  # "גיל 65 צריכים": the next word is not what is counted

        if m.group("pct"):
            words = decimal(integer, fraction) if fraction else before_noun(integer, "m")
            words += " אחוז"
        elif fraction:
            words = decimal(integer, fraction)
        elif noun and _plain(noun) == "אלף" and nxt:
            words, end = _thousands(integer), nxt.end()  # "3 אלף" -> שלושת אלפים
        elif noun and _plain(noun) in {'ש"ח', "₪"} and nxt:
            words = "שקל אחד" if integer == 1 else f"{before_noun(integer, 'm')} שקלים"
            end = nxt.end()
        elif integer == 1 and gender and nxt:
            # Hebrew puts "one" after its noun: "1 טבליה" -> "טבליה אחת"
            words, end = f"{noun} {_UNITS[gender][1]}", nxt.end()
        elif gender:
            words = before_noun(integer, gender)
        else:
            words = cardinal(integer, "f")

        out.append(text[pos : m.start()])
        out.append(prefix + words)
        pos = end
    out.append(text[pos:])
    return "".join(out)
