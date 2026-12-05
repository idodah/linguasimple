"""TTS front-end: turns a ValidatedOutput into SpeakableText.

All languages: markup removal, bidi-control removal, Unicode NFC, whitespace normalization.
Hebrew: dates, times, numbers (with gender agreement), percentages, shekel amounts and
acronyms become the words a speaker would say. Optional nikud comes with DictaBERT (Day 3).
"""

from __future__ import annotations

import logging
import re
import unicodedata

from linguasimple.core.gate import SpeakableText, ValidatedOutput, _mint_speakable
from linguasimple.core.types import Lang
from linguasimple.hebrew.acronyms import expand_acronyms
from linguasimple.hebrew.dates import verbalize_dates_and_times
from linguasimple.hebrew.morphology import MorphAnalyzer, counted_genders
from linguasimple.hebrew.numbers import normalize_shekel, verbalize_numbers

log = logging.getLogger(__name__)

_BIDI_CONTROLS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c]")
_MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.MULTILINE)
_EMPHASIS = re.compile(r"(\*\*|__|\*|`)")
_SPACES = re.compile(r"[ \t]+")


def normalize_for_speech(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _BIDI_CONTROLS.sub("", text)
    text = _MARKDOWN_HEADING.sub("", text)
    text = _EMPHASIS.sub("", text)
    lines = []
    for raw in text.splitlines():
        line = _SPACES.sub(" ", _BULLET.sub("", raw)).strip()
        if not line:
            continue
        # A bullet or heading without final punctuation becomes its own sentence (natural pause).
        if line[-1] not in ".!?:;,…":
            line += "."
        lines.append(line)
    return " ".join(lines)


def prepare_for_speech(
    validated: ValidatedOutput, analyzer: MorphAnalyzer | None = None
) -> SpeakableText:
    if not isinstance(validated, ValidatedOutput):
        raise TypeError("speech preparation only accepts ValidatedOutput")
    text = speech_text(validated.text, validated.language, analyzer)
    return _mint_speakable(text, validated.language)


def speech_text(text: str, language: Lang, analyzer: MorphAnalyzer | None = None) -> str:
    """The exact text a TTS engine will read. Order matters: dates/times before numbers
    (numbers skip anything with / or :), numbers before acronyms (units like מ״ג set gender).
    With an analyzer, number gender comes from DictaBERT's parse of the text at that point."""
    text = normalize_for_speech(text)
    if language is Lang.HE:
        text = normalize_shekel(verbalize_dates_and_times(text))
        counted = None
        if analyzer is not None:
            try:
                counted = counted_genders(analyzer.analyze(text))
            except Exception:  # the rule-based fallback is always available
                log.exception("morphological analysis failed; using rule-based number gender")
        text = verbalize_numbers(text, counted)
        text = expand_acronyms(text)
    return text
