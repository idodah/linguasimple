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
    """Gender/number agreement errors found by DictaBERT. ERROR, never CRITICAL: they trigger a
    revision but never block speech, because the parser itself can be wrong."""
    try:
        errors = agreement_errors(analyzer.analyze(text))
    except Exception:
        log.exception("morphological analysis failed; agreement check skipped")
        return []
    return [
        Issue(check="hebrew.agreement", severity=Severity.ERROR, message=e.message())
        for e in errors
    ]


# Minimum share of Hebrew letters (among Hebrew + Latin letters) for Hebrew output, and the
# maximum share for English output. Hebrew text legitimately contains English names and terms.
MIN_HEBREW_SHARE = 0.5
MAX_HEBREW_SHARE_IN_ENGLISH = 0.2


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
    if target is Lang.HE and share < MIN_HEBREW_SHARE:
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


@dataclass(frozen=True)
class NumberMention:
    surface: str
    values: frozenset[float]  # a mention can match several values: "3 million" -> {3, 3e6}


def _word_value(word: str) -> int | None:
    lower = word.lower()
    if lower in _EN_WORDS:
        return _EN_WORDS[lower]
    if lower in _HE_WORDS:
        return _HE_WORDS[lower]
    # Hebrew words take up to two one-letter prefixes (ו, ב, ל, ...): "ושלושה", "בשלושה"
    for _ in range(2):
        if len(lower) > 2 and lower[0] in _HE_PREFIXES:
            lower = lower[1:]
            if lower in _HE_WORDS:
                return _HE_WORDS[lower]
    return None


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
    words = list(_WORD.finditer(text))
    for i, w in enumerate(words):
        value = _word_value(w.group(0))
        if value is None:
            continue
        values.add(float(value))
        if i + 1 < len(words) and (scale := _SCALES.get(words[i + 1].group(0).lower())):
            values.add(float(value * scale))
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
