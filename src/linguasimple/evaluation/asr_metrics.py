"""ASR metrics: WER/CER with Hebrew-aware normalization, numeral accuracy, noise mixing.

Normalization makes the comparison about words, not formatting:
- Unicode NFC, nikud and cantillation removed, geresh/gershayim and quotes unified
- punctuation removed, Latin lowercased, whitespace collapsed
- Hebrew numbers: both reference and hypothesis have digits rewritten as Hebrew words with the
  same rules, so "65" and "שישים וחמש" compare equal. Gender agreement is ignored for this
  (words are mapped to a gender-neutral value), because the score is about recognition.
- Code-switching: an English word listed in configs/hebrew/code_switching.yaml counts the same
  in either script, with or without a Hebrew prefix ("בוואטסאפ" = "ב-WhatsApp", "לינק" =
  "link"), since both are correct transcriptions of the same speech.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

_NIKUD = re.compile("[֑-ׇ]")
_PUNCT = re.compile(r"[^\w\s]|_")
_SPACES = re.compile(r"\s+")
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
_PREFIX_HYPHEN = re.compile("(?<![א-ת])([ובכלמהש]{1,3})[-־]")
# A one-letter prefix written as a word of its own ("ש 6", "ב דונלד"): no Hebrew word is one of
# these letters alone, so it joins the next word. (Two-letter tokens such as מה, בה are words.)
_PREFIX_SPACE = re.compile(r"(?<!\S)([ובכלמהש]) (?=[א-תA-Za-z0-9])")
_IN_WORD_MARK = re.compile("(?<=[א-ת])[\"'](?=[א-ת])")


def normalize(text: str, numbers_as_words: bool = True) -> str:
    text = unicodedata.normalize("NFC", text)
    # A Hebrew prefix joined by a hyphen or maqaf, or standing alone, is part of the next word:
    # ב-2024, ו־צה"ל, ב 2024.
    text = _PREFIX_HYPHEN.sub(r"\1", text)
    text = _PREFIX_SPACE.sub(r"\1", text)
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


@lru_cache(maxsize=1)
def _loanwords() -> tuple[dict[str, str], tuple[tuple[str, str], ...]]:
    """(single-word spelling -> key, (multi-word spelling, key) longest first), from the
    code-switching dictionary; empty if it is missing."""
    from linguasimple.core.settings import find_project_root
    from linguasimple.speech_prep.code_switch import CodeSwitchLexicon

    path = find_project_root() / "configs" / "hebrew" / "code_switching.yaml"
    if not path.exists():
        return {}, ()
    spellings = {
        normalize(k): v.replace(" ", "")
        for k, v in CodeSwitchLexicon.load(path).spellings().items()
    }
    single = {k: v for k, v in spellings.items() if " " not in k}
    multi = tuple(
        sorted(((k, v) for k, v in spellings.items() if " " in k), key=lambda x: -len(x[0]))
    )
    return single, multi


def _loanword_key(word: str, single: dict[str, str]) -> str:
    from linguasimple.hebrew.inflection import prefix_splits

    for prefix, stem in prefix_splits(word):
        if stem in single:
            return prefix + single[stem]
    return word


def words(text: str) -> list[str]:
    text = normalize(text)
    single, multi = _loanwords()
    for phrase, key in multi:  # "google maps" / "גוגל מפס" -> one token
        text = re.sub(rf"(?<!\S)([ובכלמהש]{{0,3}}){re.escape(phrase)}(?!\S)", rf"\g<1>{key}", text)
    return [_canonical(_loanword_key(w, single)) for w in text.split()]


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


# --- Morphology-aware scoring -----------------------------------------------------------------
# Hebrew writes prefixes (ו ה ב כ ל מ ש) as part of the word, so a missed "ב" makes a whole word
# wrong in WER. These measures separate morphology and spelling from wrong words.


def align(ref: Sequence[str], hyp: Sequence[str]) -> list[tuple[str, str, str]]:
    """Levenshtein alignment: ("=" | "S" | "D" | "I", reference word, hypothesis word)."""
    n, m = len(ref), len(hyp)
    d = [[i + j if not i or not j else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(
                d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1])
            )
    ops: list[tuple[str, str, str]] = []
    i, j = n, m
    while i or j:
        if i and j and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append(("=" if ref[i - 1] == hyp[j - 1] else "S", ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i and d[i][j] == d[i - 1][j] + 1:
            ops.append(("D", ref[i - 1], ""))
            i -= 1
        else:
            ops.append(("I", "", hyp[j - 1]))
            j -= 1
    return ops[::-1]


def _without_matres(word: str) -> str:
    """ו and י after the first letter removed: plene and defective spellings compare equal."""
    return word[:1] + word[1:].replace("ו", "").replace("י", "")


def substitution_kind(ref: str, hyp: str) -> str:
    """Why two Hebrew words differ, checked in this order:
    prefix:    the same word with other prefixes (מדרגות / במדרגות)
    spelling:  the same letters except ו/י (גליונות / גיליונות). Lenient: ו/י can also be a real
               difference (אותו / את)
    prefix+spelling, inflection (the same stem with another ending, hebrew.inflection), other."""
    from linguasimple.hebrew.inflection import base_forms, prefix_splits

    def stems(w: str) -> set[str]:
        return {s for _, s in prefix_splits(w)}

    if stems(ref) & stems(hyp):
        return "prefix"
    if _without_matres(ref) == _without_matres(hyp):
        return "spelling"
    if {_without_matres(s) for s in stems(ref)} & {_without_matres(s) for s in stems(hyp)}:
        return "prefix+spelling"
    if base_forms(ref) & base_forms(hyp):
        return "inflection"
    return "other"


def spelling_tolerant_errors(reference: str, hypothesis: str) -> ErrorCounts:
    """WER where words that differ only in ו/י count as correct (a lenient upper bound)."""
    ref = [_without_matres(w) for w in words(reference)]
    hyp = [_without_matres(w) for w in words(hypothesis)]
    return ErrorCounts(edit_distance(ref, hyp), len(ref))


def morpheme_errors(ref_units: Sequence[str], hyp_units: Sequence[str]) -> ErrorCounts:
    """Error rate over morphemes: words with their prefixes split off (by a segmenter, e.g.
    DictaBERT), so a wrong prefix costs one prefix, not the whole word."""
    return ErrorCounts(edit_distance(ref_units, hyp_units), len(ref_units))


def split_prefix_letters(prefix: str) -> list[str]:
    """A prefix segment as morphemes: וכשה -> ו, כש, ה; מה -> מ, ה."""
    from linguasimple.hebrew.inflection import PREFIX

    m = PREFIX.match(prefix)
    if m is None:
        return [prefix]
    vav, sub, prep = m.groups()
    parts = [p for p in (vav, sub) if p]
    if prep:
        parts += list(prep) if prep == "מה" else [prep]
    return parts
