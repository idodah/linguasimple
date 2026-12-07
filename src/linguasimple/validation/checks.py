"""Deterministic validation checks: cheap, reproducible, run before any LLM judge."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from linguasimple.core.langid import hebrew_share
from linguasimple.core.types import Issue, Lang, Severity
from linguasimple.hebrew.morphology import MorphAnalyzer, agreement_errors

log = logging.getLogger(__name__)


def hebrew_agreement_issues(text: str, analyzer: MorphAnalyzer) -> list[Issue]:
    """Gender/number agreement errors found by DictaBERT, as WARNINGs: shown, never a revision
    trigger. The evaluation found 100% precision on planted errors but 0 of 18 real flags
    on CLTS outputs to be true errors (coordination, homographs like משתנה, quantity subjects),
    and revisions forced by false alarms can only make an output worse."""
    try:
        errors = agreement_errors(analyzer.analyze(text))
    except Exception:
        log.exception("morphological analysis failed; agreement check skipped")
        return []
    return [
        Issue(check="hebrew.agreement", severity=Severity.WARNING, message=e.message())
        for e in errors
    ]


# Minimum share of Hebrew letters (among Hebrew + Latin letters) for Hebrew output, and the
# maximum share for English output. Hebrew text legitimately contains English names and terms.
MIN_HEBREW_SHARE = 0.5
MAX_HEBREW_SHARE_IN_ENGLISH = 0.2

# Short code-switched Hebrew ("תפתח את Google Maps") fails the letter share: Hebrew is written
# without most vowels, so one English name outweighs the Hebrew. Up to this many words, a Hebrew
# output also passes when at least half of its words are Hebrew. Longer outputs keep the letter
# rule, which is what catches wrong-language injections (whole answers in English).
SHORT_OUTPUT_WORDS = 12
_HE_TOKEN = re.compile(r"[֑-ׇא-ת׳״]+")  # letters, nikud, geresh
_LATIN_TOKEN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")


def _short_mostly_hebrew(text: str) -> bool:
    hebrew = sum(1 for t in _HE_TOKEN.findall(text) if re.search(r"[א-ת]", t))
    latin = len(_LATIN_TOKEN.findall(text))
    return 0 < hebrew + latin <= SHORT_OUTPUT_WORDS and hebrew >= latin


def check_not_empty(text: str) -> list[Issue]:
    if text.strip():
        return []
    return [Issue(check="not_empty", severity=Severity.CRITICAL, message="Output is empty.")]


def check_target_language(text: str, target: Lang) -> list[Issue]:
    share = hebrew_share(text)
    if share is None:
        return [
            Issue(
                check="target_language",
                severity=Severity.CRITICAL,
                message="Output has no letters.",
            )
        ]
    if target is Lang.HE and share < MIN_HEBREW_SHARE and not _short_mostly_hebrew(text):
        msg = f"Output should be Hebrew but only {share:.0%} of its letters are Hebrew."
        return [Issue(check="target_language", severity=Severity.CRITICAL, message=msg)]
    if target is Lang.EN and share > MAX_HEBREW_SHARE_IN_ENGLISH:
        msg = f"Output should be English but {share:.0%} of its letters are Hebrew."
        return [Issue(check="target_language", severity=Severity.CRITICAL, message=msg)]
    return []


# --- Numbers -----------------------------------------------------------------------------------

# No \w in the lookbehind: Hebrew prefixes attach directly to numbers ("ב2024", "ו-3").
_NUMBER = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?")
_WORD = re.compile(r"[A-Za-z]+|[א-ת]+")

_EN_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
    "thousand": 1000,
    "million": 1_000_000,
    "billion": 1_000_000_000,
    "dozen": 12,
}
_HE_WORDS = {
    "אחד": 1,
    "אחת": 1,
    "שניים": 2,
    "שתיים": 2,
    "שלושה": 3,
    "שלוש": 3,
    "שלושת": 3,
    "ארבעה": 4,
    "ארבע": 4,
    "ארבעת": 4,
    "חמישה": 5,
    "חמש": 5,
    "חמשת": 5,
    "שישה": 6,
    "שש": 6,
    "ששת": 6,
    "שבעה": 7,
    "שבע": 7,
    "שבעת": 7,
    "שמונה": 8,
    "שמונת": 8,
    "תשעה": 9,
    "תשע": 9,
    "תשעת": 9,
    "עשרה": 10,
    "עשר": 10,
    "עשרת": 10,
    "עשרים": 20,
    "שלושים": 30,
    "ארבעים": 40,
    "חמישים": 50,
    "שישים": 60,
    "שבעים": 70,
    "שמונים": 80,
    "תשעים": 90,
    "מאה": 100,
    "מאות": 100,
    "אלף": 1000,
    "אלפים": 1000,
    "מיליון": 1_000_000,
    "מיליארד": 1_000_000_000,
}
_SCALES = {
    "hundred": 100,
    "thousand": 1000,
    "million": 1_000_000,
    "billion": 1_000_000_000,
    "מאה": 100,
    "מאות": 100,
    "אלף": 1000,
    "אלפים": 1000,
    "מיליון": 1_000_000,
    "מיליארד": 1_000_000_000,
}
_HE_PREFIXES = ("ו", "ה", "ב", "כ", "ל", "מ", "ש")

# Ordinals: "eleventh" = 11th, "השלישי" = 3rd. Like all word values, they only excuse numbers.
_EN_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
    "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13,
    "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18,
    "nineteenth": 19, "twentieth": 20, "thirtieth": 30, "fortieth": 40, "fiftieth": 50,
    "sixtieth": 60, "seventieth": 70, "eightieth": 80, "ninetieth": 90, "hundredth": 100,
}  # fmt: skip
_HE_ORDINALS = {
    "ראשון": 1, "ראשונה": 1, "שלישי": 3, "שלישית": 3, "רביעי": 4, "רביעית": 4,
    "חמישי": 5, "חמישית": 5, "שישי": 6, "שישית": 6, "שביעי": 7, "שביעית": 7,
    "שמיני": 8, "שמינית": 8, "תשיעי": 9, "תשיעית": 9, "עשירי": 10, "עשירית": 10,
}  # fmt: skip
_TEENS = {"עשר", "עשרה"}  # אחד עשר / אחת עשרה = 11 ... תשעה עשר / תשע עשרה = 19
_EN_UNITS = {w for w, v in _EN_WORDS.items() if 1 <= v <= 9}


@dataclass(frozen=True)
class NumberMention:
    surface: str
    values: frozenset[float]  # a mention can match several values: "3 million" -> {3, 3e6}


def _strip_prefixes(word: str, table: dict[str, int]) -> str | None:
    """The word, or the word without up to two one-letter Hebrew prefixes (ו, ב, ה, ...),
    whichever is in table: "ושלושה" -> "שלושה"."""
    if word in table:
        return word
    for _ in range(2):
        if len(word) > 2 and word[0] in _HE_PREFIXES:
            word = word[1:]
            if word in table:
                return word
    return None


def _word_value(word: str) -> int | None:
    lower = word.lower()
    if lower in _EN_WORDS:
        return _EN_WORDS[lower]
    if lower in _EN_ORDINALS:
        return _EN_ORDINALS[lower]
    for table in (_HE_WORDS, _HE_ORDINALS):
        if (stem := _strip_prefixes(lower, table)) is not None:
            return table[stem]
    return None


def _is_unit(word: str) -> int | None:
    value = _word_value(word)
    return value if value is not None and 1 <= value <= 9 else None


def _scale_after(text: str, end: int) -> int | None:
    match = _WORD.search(text, end)
    if match is None or text[end : match.start()].strip(" -־"):
        return None
    return _SCALES.get(match.group(0).lower())


def digit_mentions(text: str) -> list[NumberMention]:
    mentions = []
    for m in _NUMBER.finditer(text):
        integer = m.group(1).replace(",", "")
        value = float(f"{integer}.{m.group(2)}") if m.group(2) else float(integer)
        values = {value}
        if (scale := _scale_after(text, m.end())) is not None:
            values.add(value * scale)
        mentions.append(NumberMention(m.group(0), frozenset(values)))
    return mentions


def word_number_values(text: str) -> set[float]:
    """Values of number words. Used only to excuse a 'missing' number, never to flag one:
    Hebrew number words are ambiguous (e.g. שני = 'two' or 'second' or 'Monday')."""
    values: set[float] = set()
    words = [w.group(0).lower() for w in _WORD.finditer(text)]
    for i, word in enumerate(words):
        value = _word_value(word)
        if value is None:
            continue
        values.add(float(value))
        following = words[i + 1] if i + 1 < len(words) else ""
        if scale := _SCALES.get(following):
            values.add(float(value * scale))
        if 1 <= value <= 9 and following in _TEENS:  # (ה)אחד עשר = 11, שש עשרה = 16
            values.add(float(value + 10))
        if value in range(20, 100, 10) and following:
            # twenty-one / twenty one; עשרים ואחד (the unit carries the ו prefix)
            if following in _EN_UNITS:
                values.add(float(value + _EN_WORDS[following]))
            elif following.startswith("ו") and (unit := _is_unit(following)) is not None:
                values.add(float(value + unit))
    return values


def check_numbers(source: str, output: str) -> list[Issue]:
    src_mentions = digit_mentions(source)
    out_mentions = digit_mentions(output)
    src_values = {v for m in src_mentions for v in m.values} | word_number_values(source)
    out_values = {v for m in out_mentions for v in m.values} | word_number_values(output)

    issues = []
    for m in out_mentions:
        if not m.values & src_values:
            issues.append(
                Issue(
                    check="numbers",
                    severity=Severity.CRITICAL,
                    message=f"Number '{m.surface}' appears in the output but not in the source.",
                )
            )
    for m in src_mentions:
        if not m.values & out_values:
            issues.append(
                Issue(
                    check="numbers",
                    severity=Severity.ERROR,
                    message=f"Number '{m.surface}' from the source is missing in the output.",
                )
            )
    return issues


def check_length(source: str, output: str) -> list[Issue]:
    if len(output) > 3 * max(len(source), 40):
        return [
            Issue(
                check="length",
                severity=Severity.WARNING,
                message="Output is more than three times longer than the source.",
            )
        ]
    return []


def run_deterministic_checks(source: str, output: str, target: Lang) -> list[Issue]:
    issues = check_not_empty(output)
    if issues:
        return issues
    return [
        *check_target_language(output, target),
        *check_numbers(source, output),
        *check_length(source, output),
    ]
