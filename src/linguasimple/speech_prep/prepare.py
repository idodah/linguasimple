"""TTS front-end: turns a ValidatedOutput into SpeakableText.

All languages: markup removal, bidi-control removal, Unicode NFC, whitespace normalization.
Hebrew: dates, times, numbers (with gender agreement), percentages, shekel amounts and
acronyms become the words a speaker would say. Optional nikud comes with DictaBERT (Day 3).
"""

from __future__ import annotations

import re
import unicodedata

from linguasimple.core.gate import SpeakableText, ValidatedOutput, _mint_speakable
from linguasimple.core.types import Lang
from linguasimple.hebrew.acronyms import expand_acronyms
from linguasimple.hebrew.dates import verbalize_dates_and_times
from linguasimple.hebrew.numbers import verbalize_numbers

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


def prepare_for_speech(validated: ValidatedOutput) -> SpeakableText:
    if not isinstance(validated, ValidatedOutput):
        raise TypeError("speech preparation only accepts ValidatedOutput")
    return _mint_speakable(speech_text(validated.text, validated.language), validated.language)


def speech_text(text: str, language: Lang) -> str:
    """The exact text a TTS engine will read. Order matters: dates/times before numbers
    (numbers skip anything with / or :), numbers before acronyms (units like מ״ג set gender)."""
    text = normalize_for_speech(text)
    if language is Lang.HE:
        text = verbalize_dates_and_times(text)
        text = verbalize_numbers(text)
        text = expand_acronyms(text)
    return text
