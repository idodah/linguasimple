"""Hebrew number verbalization for TTS, with gender agreement.

Hebrew numbers agree in gender with the counted noun: "2 טבליות" is read "שתי טבליות" (feminine)
but "2 ימים" is "שני ימים" (masculine). Numbers that count nothing (ages, years, page numbers)
use the feminine counting form: "גיל 65" -> "גיל שישים וחמש".

The counted noun's gender comes from DictaBERT when it is installed (see morphology.py).
Otherwise, and for numbers the parse does not cover, a lexicon of units and exceptions plus
plural-suffix rules (-ות feminine, -ים masculine) is used.

Also: 1 after its noun ("1 ילד" -> "ילד אחד"), the construct before a definite noun ("3 הילדים"
-> "שלושת הילדים"), ranges ("2-3 ימים" -> "שניים עד שלושה ימים"), halves and fractions ("2.5
ליטר" -> "שניים וחצי ליטר", "1/2 כוס" -> "חצי כוס"), money with agorot or cents, ordinals after
a noun ("בקומה ה-4" -> "בקומה הרביעית"), days of the month ("ב-10 בחודש" -> "בעשרה בחודש"),
phone numbers and codes digit by digit, and negatives ("-5" -> "מינוס חמש"). Dates and times
are read by dates.py, which runs first.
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
    "בית", "לילה", "זית", "שירות", "צוות", "קירות", "מ\"ר", "סנט",
}  # fmt: skip
_FEMININE = {
    # feminine nouns with a masculine-looking plural (-ים)
    "שנים", "נשים", "ערים", "מילים", "פעמים", "ביצים", "אבנים", "דרכים", "ידיים",
    "רגליים", "עיניים", "אוזניים", "שיניים", "יונים", "נמלים", "תאנים", "כבשים",
    "ציפורים", "שנה", "שעה", "דקה", "שנייה", "טבליה", "פעם", "יחידה", "מעלה", "יח'", "אגורה",
}  # fmt: skip
# Feminine singular nouns that do not end in ה or ת (singular_gender's default rule).
_FEMININE_SINGULAR = {
    "פעם", "עיר", "ארץ", "אבן", "דרך", "יד", "רגל", "עין", "אוזן", "שן", "בטן", "כוס", "ציפור",
    "נפש", "אם", "שמש", "סכין", "כף", "כתף", "ברך", "צלע", "חצר", "כיכר",
}  # fmt: skip
# Words before a number that make it a label, not a count: "גיל 65", "בשנת 2024", "עמוד 3".
_LABEL_WORDS = {
    "גיל", "שנת", "עמוד", "סעיף", "פרק", "חדר", "קומה", "קו", "כביש", "מספר", "טלפון", "גרסה",
    "תיקון", "דירה", "רחוב", "שער", "רציף", "מס'", "מס׳", "כיתה", "אוטובוס", "שלב", "עמ'",
    "סע'",
}  # fmt: skip
_HE_PREFIXES = "ובכלמהש"


_NIKUD = re.compile("[֑-ׇ]")  # vowel points and accents (explicit nikud in the text)


def _plain(word: str) -> str:
    return _NIKUD.sub("", word).replace("״", '"').replace("׳", "'")


def lexicon_gender(word: str) -> Gender | None:
    """Gender from the curated lexicons only (the article may be attached)."""
    w = _plain(word)
    for form in (w, w[1:]) if w.startswith("ה") and len(w) > 3 else (w,):
        if form in _MASCULINE:
            return "m"
        if form in _FEMININE:
            return "f"
    return None


def noun_gender(word: str) -> Gender | None:
    """Gender of a counted noun, or None when the word does not look like one."""
    w = _plain(word)
    listed = lexicon_gender(w)  # the article only: "3 ביום" does not count days
    if listed:
        return listed
    if w.endswith("ות"):
        return "f"
    if w.endswith("ים"):
        return "m"
    return None


def _unprefixed(word: str) -> list[str]:
    """The word and its forms without up to three leading prefix letters."""
    w = _plain(word)
    out = [w]
    while len(w) > 2 and w[0] in _HE_PREFIXES and len(out) < 4:
        w = w[1:]
        out.append(w)
    return out


def singular_gender(word: str) -> Gender:
    """Gender of a singular noun (the noun before an ordinal, or after 1): lexicons first, then
    a final ה or ת is feminine and anything else masculine."""
    forms = _unprefixed(word)
    for w in forms:
        if w in _MASCULINE:
            return "m"
        if w in _FEMININE or w in _FEMININE_SINGULAR:
            return "f"
    return "f" if forms[0].endswith(("ה", "ת")) else "m"


def _listed_singular(word: str) -> bool:
    """A singular noun in a lexicon (rules only: an unknown word after 1 may not be its noun)."""
    return any(
        w in _MASCULINE or w in _FEMININE or w in _FEMININE_SINGULAR for w in _unprefixed(word)
    )


def _is_definite(word: str) -> bool:
    """A plural noun with the article: הילדים, הכוסות (not הרים "mountains")."""
    w = _plain(word)
    return w.startswith("ה") and len(w) >= 5 and noun_gender(w[1:]) is not None


def _is_label(word: str | None) -> bool:
    if not word:
        return False
    w = _plain(word)
    while w and w not in _LABEL_WORDS and len(w) > 2 and w[0] in _HE_PREFIXES:
        w = w[1:]
    return w in _LABEL_WORDS


# --- Text rewriting ---------------------------------------------------------------------------

_ORDINALS = {
    "m": ["", "ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שביעי", "שמיני", "תשיעי",
          "עשירי"],
    "f": ["", "ראשונה", "שנייה", "שלישית", "רביעית", "חמישית", "שישית", "שביעית", "שמינית",
          "תשיעית", "עשירית"],
}  # fmt: skip
# Masculine numbers 3-10 before a definite noun: שלושת הילדים. Feminine construct = absolute.
_CONSTRUCT_M = {3: "שלושת", 4: "ארבעת", 5: "חמשת", 6: "ששת", 7: "שבעת", 8: "שמונת",
                9: "תשעת", 10: "עשרת"}  # fmt: skip
FRACTIONS = {(1, 2): "חצי", (1, 3): "שליש", (2, 3): "שני שלישים", (1, 4): "רבע",
             (3, 4): "שלושה רבעים"}  # fmt: skip
_VULGAR = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4"}
_SHEKEL = {'ש"ח', "₪", "שקלים", "שקל"}
_CENTS = {"דולר": "סנט", "אירו": "סנט", "יורו": "סנט"}
_SINGLE_DIGITS = ["אפס", *_UNITS["f"][1:]]

_SHEKEL_BEFORE = re.compile(r"₪\s?(\d[\d,]*(?:\.\d+)?)")
_NUMBER = re.compile(
    r"(?<![\w\d*])"
    r"(?P<prefix>(?:[ובכלמהש][\u0591-\u05c7]*){1,3})?(?P<sep>[-־‐–])?"
    r"(?P<star>\*)?"
    r"(?P<num>\d(?:[\d,.:/]*\d)?)"
    # further groups: a range ("2-3") or a phone number ("054-1234567", "1-800-300-400")
    r"(?P<more>(?:\s?[-–]\s?\d(?:[\d,.]*\d)?)*)"
    r"(?P<pct>%)?"
)
# Words may carry nikud (marks U+0591-U+05C7 between the letters).
_NEXT_WORD = re.compile("\\s+(?P<word>[א-ת][א-ת\u0591-\u05c7\"״׳']*|₪)")
_PREV_WORD = re.compile("(?P<word>[א-ת][א-ת\u0591-\u05c7\"״׳']*)\\s*$")
_PREV_WORDS = re.compile("((?:[א-ת][א-ת\u0591-\u05c7\"״׳']*\\s+){0,2})$")
_THOUSANDS_SEP = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_GROUP = re.compile(r"\d[\d,.]*\d|\d")
_PERCENT_RANGE = re.compile(r"(\d)%\s?([-–]\s?\d[\d.]*%)")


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


def digits(groups: list[str]) -> str:
    """Phone numbers and codes, digit by digit; a 7-digit group as 3-2-2 (054-1234567)."""
    parts = []
    for g in groups:
        chunks = [g[:3], g[3:5], g[5:]] if len(g) == 7 else [g]
        parts += [" ".join(_SINGLE_DIGITS[int(d)] for d in c) for c in chunks if c]
    return ", ".join(parts)


def money(integer: int, fraction: str, noun: str) -> str:
    """99.90 ש"ח -> תשעים ותשעה שקלים ותשעים אגורות; 9.99 דולר -> ... ותשעים ותשעה סנט."""
    cents = int(fraction[:2].ljust(2, "0"))
    if noun in _CENTS:
        main = f"{before_noun(integer, 'm')} {noun}" if integer else ""
        small = f"{before_noun(cents, 'm')} {_CENTS[noun]}" if cents else ""
    else:
        main = (
            "שקל אחד" if integer == 1 else f"{before_noun(integer, 'm')} שקלים" if integer else ""
        )
        small = "אגורה אחת" if cents == 1 else f"{before_noun(cents, 'f')} אגורות" if cents else ""
    if main and small:
        return f"{main} ו{small}"
    return main or small or "אפס שקלים"


def _half(integer: int, gender: Gender) -> str:
    return "חצי" if integer == 0 else f"{cardinal(integer, gender)} וחצי"


def verbalize_numbers(
    text: str,
    counted: Mapping[int, str] | None = None,
    preceding: Mapping[int, str] | None = None,
) -> str:
    """Rewrite digits in Hebrew text as gender-agreeing Hebrew words for TTS.

    `counted` (from DictaBERT, keyed by the offset of each number's first digit in
    normalize_shekel(text)) gives the counted noun's gender, or "label" when the number counts
    nothing. `preceding` (also DictaBERT) gives the gender of the noun before a number, for
    ordinals ("בקומה ה-4"). Numbers they do not cover fall back to the rules and lexicons above.
    """
    text = normalize_shekel(text)
    for symbol, fraction in _VULGAR.items():
        text = text.replace(symbol, fraction)
    text = _PERCENT_RANGE.sub(r"\1\2", text)  # 10%-20% -> 10-20%
    out: list[str] = []
    pos = 0
    for m in _NUMBER.finditer(text):
        if m.start() < pos:
            continue
        prefix = m.group("prefix") or ""
        raw = m.group("num")
        more = _GROUP.findall(m.group("more"))
        groups = [raw, *more]
        total_digits = sum(len(g) for g in groups)
        prev = _PREV_WORD.search(text, 0, m.start())
        prev_word = prev.group("word") if prev else None
        start_num = m.start("num")

        # Phone numbers and codes: *2700, 054-1234567, 0501234567, 1-800-300-400.
        plain_groups = all(g.isdigit() for g in groups)
        # Two groups of equal length up to 4 digits, rising, are a range (2020-2023), not a phone.
        rising = (
            len(more) == 1
            and plain_groups
            and len(raw) == len(more[0]) <= 4
            and int(raw) < int(more[0])
            and not raw.startswith("0")
        )
        if (
            plain_groups
            and not rising
            and (
                m.group("star")
                or (more and (total_digits >= 7 or raw.startswith("0")))
                or (raw.startswith("0") and len(raw) >= 2)
            )
        ):
            spoken = ("כוכבית " if m.group("star") else "") + digits(groups)
            out += [text[pos : m.start()], prefix + spoken]
            pos = m.end("more") if not m.group("pct") else m.end()
            continue
        if m.group("star"):
            continue

        end = m.end() if not more else m.end("num")
        pct = m.group("pct") if not more else None

        # Fractions: 1/2 כוס -> חצי כוס.
        if raw.count("/") == 1 and not more:
            a, b = raw.split("/")
            if a.isdigit() and b.isdigit() and (int(a), int(b)) in FRACTIONS:
                out += [text[pos : m.start()], prefix + FRACTIONS[(int(a), int(b))]]
                pos = m.end()
            continue

        parsed = _parse(raw)
        if parsed is None or parsed[0] > MAX_VERBALIZED:
            continue
        integer, fraction = parsed
        negative = (
            bool(m.group("sep"))
            and not prefix
            and (m.start() == 0 or text[m.start() - 1] in " \t(")
        )

        # A range "2-3 ימים": both numbers agree with the noun after the second.
        second: tuple[int, str | None] | None = None
        if len(more) == 1:
            second = _parse(more[0])
            if second is None or second[1] or fraction or second[0] <= integer:
                second = None
            else:
                end = m.end()
                pct = m.group("pct")

        nxt = _NEXT_WORD.match(text, end)
        noun = nxt.group("word") if nxt else None
        plain_noun = _plain(noun) if noun else None
        hint_at = m.start("more") + m.group("more").index(more[0][0]) if second else start_num
        hint = counted.get(hint_at) if counted else None
        # Evidence order: label words and the lexicons, then DictaBERT, then the plural-suffix
        # rules (for a range, the suffix rules before DictaBERT, which misparses "2-3").
        listed = lexicon_gender(noun) if noun else None
        suffix = noun_gender(noun) if noun else None
        gender: Gender | None
        if _is_label(prev_word):
            gender = None  # "גיל 65 צריכים": the next word is not what is counted
        elif listed:
            gender = listed
        elif second is not None and suffix:
            gender = suffix
        elif hint in ("m", "f"):
            gender = hint  # type: ignore[assignment]
        elif hint == "label":
            gender = None
        else:
            gender = suffix
        if pct:
            gender = "m"

        ordinal = (
            prefix.endswith("ה")
            and prev_word is not None
            and second is None
            and fraction is None
            and integer >= 1
            and not pct
            and not (noun and (plain_noun == "בחודש" or noun_gender(noun) is not None))
        )
        if ordinal:
            before = preceding.get(start_num) if preceding else None
            g: Gender = before if before in ("m", "f") else singular_gender(prev_word)  # type: ignore[assignment]
            words = _ORDINALS[g][integer] if integer <= 10 else cardinal(integer, g)
            spoken = prefix + words
        elif noun and plain_noun == "בחודש" and fraction is None:
            spoken = prefix + cardinal(integer, "m")  # a day of the month: עשרה בחודש
        elif second is not None:
            before_words = _PREV_WORDS.search(text, 0, m.start())
            between = before_words is not None and any(
                w.endswith("בין") for w in before_words.group(1).split()
            )
            g2: Gender = gender or "f"
            last = before_noun(second[0], gender) if gender else cardinal(second[0], "f")
            joiner = " ל" if between else " עד "
            spoken = f"{prefix}{cardinal(integer, g2)}{joiner}{last}"
            if pct:
                spoken += " אחוז"
        elif pct:
            if fraction == "5":
                spoken = prefix + _half(integer, "m") + " אחוז"
            elif fraction:
                spoken = prefix + decimal(integer, fraction) + " אחוז"
            else:
                spoken = prefix + before_noun(integer, "m") + " אחוז"
        elif fraction and noun and nxt and plain_noun and (plain_noun in _SHEKEL | _CENTS.keys()):
            currency = "שקל" if plain_noun in _SHEKEL else plain_noun
            spoken, end = prefix + money(integer, fraction, currency), nxt.end()
        elif fraction in ("5", "50") and not _is_label(prev_word):  # not "גרסה 2.5"
            g3: Gender = gender or "f"
            singular_unit = (
                noun_gender(noun) is not None and not _plain(noun).endswith(("ים", "ות"))
                if noun
                else False
            )
            if integer == 1 and noun and nxt and singular_unit:
                spoken, end = f"{prefix}{noun} וחצי", nxt.end()  # 1.5 ק"מ -> קילומטר וחצי
            else:
                spoken = prefix + _half(integer, g3)
        elif fraction:
            spoken = prefix + decimal(integer, fraction)
        elif noun and plain_noun == "אלף" and nxt:
            spoken, end = prefix + _thousands(integer), nxt.end()  # "3 אלף" -> שלושת אלפים
        elif noun and plain_noun in {'ש"ח', "₪"} and nxt:
            words = "שקל אחד" if integer == 1 else f"{before_noun(integer, 'm')} שקלים"
            spoken, end = prefix + words, nxt.end()
        elif integer == 1 and noun and nxt and (gender or _listed_singular(noun)):
            # Hebrew puts "one" after its noun: "1 טבליה" -> "טבליה אחת"
            g4 = gender or singular_gender(noun)
            spoken, end = f"{prefix}{noun} {_UNITS[g4][1]}", nxt.end()
        elif gender:
            if gender == "m" and noun and _is_definite(noun) and integer in _CONSTRUCT_M:
                spoken = prefix + _CONSTRUCT_M[integer]  # שלושת הילדים
            else:
                spoken = prefix + before_noun(integer, gender)
        else:
            spoken = prefix + cardinal(integer, "f")

        if negative:
            spoken = "מינוס " + spoken
        out += [text[pos : m.start()], spoken]
        pos = end
    out.append(text[pos:])
    return "".join(out)
