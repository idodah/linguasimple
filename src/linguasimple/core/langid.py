"""Script-based language identification for Hebrew vs English.

With only two languages in scope, the share of Hebrew letters is more reliable than a
general-purpose language identifier, especially on short or code-switched text.
"""

from __future__ import annotations

import re

from linguasimple.core.types import Lang

HEBREW_LETTER = re.compile(r"[א-ת]")
LATIN_LETTER = re.compile(r"[A-Za-z]")


def hebrew_share(text: str) -> float | None:
    """Share of Hebrew letters among Hebrew + Latin letters; None if there are none."""
    he = len(HEBREW_LETTER.findall(text))
    latin = len(LATIN_LETTER.findall(text))
    return None if he + latin == 0 else he / (he + latin)


def detect_language(text: str) -> Lang | None:
    share = hebrew_share(text)
    if share is None:
        return None
    return Lang.HE if share >= 0.5 else Lang.EN


def other_language(lang: Lang) -> Lang:
    return Lang.EN if lang is Lang.HE else Lang.HE
