"""ASR metrics: WER/CER with Hebrew-aware normalization, numeral accuracy, noise mixing.

Normalization makes the comparison about words, not formatting:
- Unicode NFC, nikud and cantillation removed, geresh/gershayim and quotes unified
- punctuation removed, Latin lowercased, whitespace collapsed
- Hebrew numbers: both reference and hypothesis have digits rewritten as Hebrew words with the
  same rules, so "65" and "שישים וחמש" compare equal. Gender agreement is ignored for this
  (words are mapped to a gender-neutral value), because the score is about recognition.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

_NIKUD = re.compile("[֑-ׇ]")
_PUNCT = re.compile(r"[^\w\s]|_")
_SPACES = re.compile(r"\s+")
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
_PREFIX_HYPHEN = re.compile("(?<![א-ת])([ובכלמהש]{1,3})[-־]")
_IN_WORD_MARK = re.compile("(?<=[א-ת])[\"'](?=[א-ת])")


def normalize(text: str, numbers_as_words: bool = True) -> str:
    text = unicodedata.normalize("NFC", text)
    # A one-letter Hebrew prefix joined by a hyphen or maqaf is part of the word: ב-2024, ו־צה"ל.
    text = _PREFIX_HYPHEN.sub(r"\1", text)
    text = _NIKUD.sub("", text)
    text = text.replace("״", '"').replace("׳", "'").replace("־", " ").replace("-", " ")
    # Gershayim/geresh inside Hebrew words belong to the word: צה"ל -> צהל, not "צה ל".
    text = _IN_WORD_MARK.sub("", text)
    if numbers_as_words:
        text = _hebrew_digits_to_words(text)
    text = _PUNCT.sub(" ", text).lower()
    return _SPACES.sub(" ", text).strip()


def _hebrew_digits_to_words(text: str) -> str:
    """Digits -> feminine counting-form words, only in Hebrew text (keeps English digits)."""
    if not re.search("[א-ת]", text):
        return text
    from linguasimple.hebrew.numbers import cardinal

    def say(digits: str) -> str:
        value = int(digits)
        return cardinal(value, "f") if value < 10**12 else digits

    def repl(m: re.Match[str]) -> str:
        raw = m.group(0)
        if "," in raw:
            raw = raw.replace(",", "") if _THOUSANDS.match(raw) else raw.replace(",", ".")
        parts = raw.split(".")
        if len(parts) == 2:  # a decimal: 3.5
            return f"{say(parts[0])} נקודה {say(parts[1])}"
        return " ".join(say(p) for p in parts)  # a plain number, or a date/version like 1.1.11

    _THOUSANDS = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")

    return _DIGITS.sub(repl, text)


# Gender variants of number words collapse to one form, so "שלושה"/"שלוש" both count as correct.
_NUMBER_WORD_VARIANTS = {
    "אחד": "אחת", "שניים": "שתיים", "שני": "שתיים", "שתי": "שתיים", "שלושה": "שלוש",
    "שלושת": "שלוש", "ארבעה": "ארבע", "ארבעת": "ארבע", "חמישה": "חמש", "חמשת": "חמש",
    "שישה": "שש", "ששת": "שש", "שבעה": "שבע", "שבעת": "שבע", "שמונת": "שמונה", "תשעה": "תשע",
    "תשעת": "תשע", "עשרה": "עשר", "עשרת": "עשר", "שנים": "שתים",
}  # fmt: skip


def _canonical(word: str) -> str:
    """Collapse number-word gender, also after one-letter prefixes: ושלושה, השישה, לשתי."""
    for cut in range(3):  # up to two prefix letters: והאחד
        prefix, stem = word[:cut], word[cut:]
        if all(c in "והבלמש" for c in prefix) and stem in _NUMBER_WORD_VARIANTS:
            return prefix + _NUMBER_WORD_VARIANTS[stem]
    return word


def words(text: str) -> list[str]:
    return [_canonical(w) for w in normalize(text).split()]


def edit_distance(ref: Sequence[str], hyp: Sequence[str]) -> int:
    previous = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        current = [i]
        for j, h in enumerate(hyp, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (r != h)))
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class ErrorCounts:
    errors: int
    total: int

    @property
    def rate(self) -> float:
        return self.errors / self.total if self.total else 0.0

    def __add__(self, other: ErrorCounts) -> ErrorCounts:
        return ErrorCounts(self.errors + other.errors, self.total + other.total)


def word_errors(reference: str, hypothesis: str) -> ErrorCounts:
    ref, hyp = words(reference), words(hypothesis)
    return ErrorCounts(edit_distance(ref, hyp), len(ref))


def char_errors(reference: str, hypothesis: str) -> ErrorCounts:
    ref = list(" ".join(words(reference)))
    hyp = list(" ".join(words(hypothesis)))
    return ErrorCounts(edit_distance(ref, hyp), len(ref))


def numbers_in(text: str) -> list[float]:
    """Numeric values in a text: digits, plus Hebrew/English number words (via validation)."""
    from linguasimple.validation.checks import digit_mentions, word_number_values

    values = [min(m.values) for m in digit_mentions(text)]
    return sorted(values) + sorted(word_number_values(text) - set(values))


_CLOCK = re.compile(r"(?<![\d:.])(\d{1,2}):(\d{2})(?![\d:])")
_HALF = ("חצי", "half")
_QUARTER = ("רבע", "quarter")


def _said(words_: set[str], options: tuple[str, ...]) -> bool:
    return any(w.endswith(o) for w in words_ for o in options)  # וחצי, ורבע


def numeral_recall(reference: str, hypothesis: str) -> ErrorCounts:
    """Share of the reference's digit numbers that the hypothesis also contains (as digits or
    words). 'errors' = missed numbers, 'total' = numbers in the reference.

    A clock time ("6:30") is one number. It counts as recognized when the hour is there and the
    minutes are too, as digits or words, or as half/quarter ("שש וחצי", "half past six")."""
    from linguasimple.validation.checks import digit_mentions, word_number_values

    hyp_values = {v for m in digit_mentions(hypothesis) for v in m.values}
    hyp_values |= word_number_values(hypothesis)
    hyp_words = set(normalize(hypothesis, numbers_as_words=False).split())

    missed = total = 0
    for m in _CLOCK.finditer(reference):
        hour, minute = int(m.group(1)), int(m.group(2))
        total += 1
        hour_ok = bool({float(hour), float(hour % 12 or 12), float(hour + 12)} & hyp_values)
        minute_ok = (
            minute == 0
            or float(minute) in hyp_values
            or (minute == 30 and _said(hyp_words, _HALF))
            or (minute in (15, 45) and _said(hyp_words, _QUARTER))
        )
        missed += not (hour_ok and minute_ok)

    for mention in digit_mentions(_CLOCK.sub(" ", reference)):
        total += 1
        missed += not mention.values & hyp_values
    return ErrorCounts(missed, total)


def add_noise(samples, snr_db: float, seed: int = 0):  # type: ignore[no-untyped-def]
    """Mix white noise into 16 kHz float32 samples at the given signal-to-noise ratio."""
    import numpy as np

    rng = np.random.default_rng(seed)
    signal_power = float(np.mean(samples.astype(np.float64) ** 2)) or 1e-12
    noise = rng.standard_normal(len(samples))
    noise *= np.sqrt(signal_power / 10 ** (snr_db / 10))
    return np.clip(samples + noise, -1.0, 1.0).astype(np.float32)
