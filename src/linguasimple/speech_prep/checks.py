"""Checks that speech preparation kept the meaning of the display text.

Normalization only rewrites numbers, dates, times, currencies, units and Latin acronyms into
words.
So every other Hebrew word of the display text (negations included) must still be in the speech
text, and the speech text must not contain digits the display text did not have. A failed check
makes speech preparation fall back to the original text.
"""

from __future__ import annotations

import re
from collections import Counter

from linguasimple.speech_prep.nikud import strip_nikud

_HEBREW_WORD = re.compile("[א-ת]+")
# An abbreviation ends in a geresh after a letter.
_ABBREVIATION = re.compile("[א-ת]['׳][.,;:!?)]*$")
_PREFIX_LETTERS = re.compile("[ובכלמהש]{1,3}")
_DIGITS = re.compile(r"\d+")
_EDGE_PUNCT = "\"'.,;:!?()[]{}*_#…–—-•״׳“”‘’`"


def normalize_marks(text: str) -> str:
    """Hebrew gershayim/geresh and typographic quotes -> ASCII " and '."""
    return text.translate(str.maketrans({"״": '"', "׳": "'", "”": '"', "“": '"', "’": "'"}))


def _display_words(text: str) -> Counter[str]:
    """Hebrew words outside anything normalization may rewrite.

    Skipped: tokens with digits (numbers, dates, times, prefixed numbers), tokens with
    gershayim or geresh (acronyms, abbreviations, units), tokens with Latin letters (a prefix
    joins a spelled acronym), and אלף right after a number, which the number absorbs. Every
    other word, negations included, is checked.
    """
    words: Counter[str] = Counter()
    after_number = False
    for raw in strip_nikud(text).split():
        core = raw.strip(_EDGE_PUNCT)
        if not core:
            continue
        rewritable = bool(_ABBREVIATION.search(raw)) or any(
            c.isdigit() or c in "\"'״׳" or (c.isascii() and c.isalpha()) for c in core
        )
        absorbed = after_number and core == "אלף"
        after_number = any(c.isdigit() for c in core)
        if rewritable or absorbed:
            continue
        words.update(_HEBREW_WORD.findall(core))
    return words


def normalization_issues(display: str, speech: str) -> list[str]:
    issues: list[str] = []
    plain = normalize_marks(strip_nikud(speech))
    spoken = Counter(_HEBREW_WORD.findall(plain))
    missing = _display_words(display) - spoken
    # A number's prefix may move onto its noun (when "one" follows the noun).
    for word in list(missing):
        if any(w.endswith(word) and _PREFIX_LETTERS.fullmatch(w[: -len(word)]) for w in spoken):
            del missing[word]
    if missing:
        issues.append(f"words lost in normalization: {' '.join(sorted(missing.elements()))}")
    new_digits = Counter(_DIGITS.findall(plain)) - Counter(_DIGITS.findall(display))
    if new_digits:
        issues.append(f"digits added in normalization: {' '.join(sorted(new_digits))}")
    return issues
