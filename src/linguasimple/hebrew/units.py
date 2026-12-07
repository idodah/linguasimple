"""Currencies, measurement units and Latin-script acronyms in Hebrew text, for TTS.

Runs before number verbalization, so the Hebrew unit word that replaces a symbol also sets the
number's gender: "$5" -> "5 דולר" -> "חמישה דולר", "37°" -> "37 מעלות" -> "שלושים ושבע מעלות".

Latin acronyms ("MRI", "CT") are spelled with Hebrew names of the English letters, the way
Israelis say them, so a Hebrew voice does not switch accent mid-sentence. Acronyms read as
words (NASA, COVID) are left to the TTS engine. Other English words are also left as written:
the configured voices are multilingual and read them in English.
"""

from __future__ import annotations

import re

_NUM = r"\d(?:[\d,]*\d)?(?:\.\d+)?"

# Symbol before or after the amount: $5, 5$, € 20, 20 €
_CURRENCY_WORDS = {"$": "דולר", "€": "אירו"}
_CURRENCY_BEFORE = re.compile(rf"(?P<sym>[$€])\s?(?P<num>{_NUM})")
_CURRENCY_AFTER = re.compile(rf"(?P<num>{_NUM})\s?(?P<sym>[$€])")

# Latin unit abbreviations after a number. Longest first, so "km/h" wins over "km".
_UNITS = {
    "km/h": "קילומטר לשעה",
    "kg": "קילוגרם",
    "mg": "מיליגרם",
    "ml": "מיליליטר",
    "km": "קילומטר",
    "cm": "סנטימטר",
    "mm": "מילימטר",
    "°C": "מעלות צלזיוס",
    "°": "מעלות",
    "g": "גרם",
    "m": "מטר",
    "l": "ליטר",
    "L": "ליטר",
}
_UNIT = re.compile(
    rf"(?P<num>{_NUM})\s?(?P<unit>"
    + "|".join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True))
    + r")(?![A-Za-z])"
)

# Hebrew names of the English letters (with nikud, which speech validation allows).
LETTER_NAMES = {
    "A": "אֵיי", "B": "בִּי", "C": "סִי", "D": "דִּי", "E": "אִי", "F": "אֶף", "G": "גִ'י",
    "H": "אֵייץ'", "I": "אַיי", "J": "גֵ'יי", "K": "קֵיי", "L": "אֶל", "M": "אֶם", "N": "אֶן",
    "O": "אוֹ", "P": "פִּי", "Q": "קְיוּ", "R": "אָר", "S": "אֶס", "T": "טִי", "U": "יוּ",
    "V": "וִי", "W": "דַּאבֶּל יוּ", "X": "אֶקְס", "Y": "וַוי", "Z": "זֶד",
}  # fmt: skip
# Pronounced as words, not letter by letter.
READ_AS_WORDS = {
    "NASA", "NATO", "COVID", "UNESCO", "UNICEF", "AIDS", "LASER", "RADAR", "SCUBA", "OPEC",
    "FIFA", "UEFA", "GIF", "PIN", "SIM", "WIFI",
}  # fmt: skip
# An optional Hebrew prefix written with a hyphen ("ו-CT") is joined to the spelled letters.
_LATIN_ACRONYM = re.compile(
    r"(?:(?<![א-ת])(?P<prefix>[ובכלמהש]{1,3})[-־])?(?<![A-Za-z])(?P<acr>[A-Z]{2,6})(?![A-Za-z])"
)


def normalize_currency(text: str) -> str:
    text = _CURRENCY_BEFORE.sub(lambda m: f"{m.group('num')} {_CURRENCY_WORDS[m['sym']]}", text)
    return _CURRENCY_AFTER.sub(lambda m: f"{m.group('num')} {_CURRENCY_WORDS[m['sym']]}", text)


def normalize_units(text: str) -> str:
    return _UNIT.sub(lambda m: f"{m.group('num')} {_UNITS[m.group('unit')]}", text)


def spell_latin_acronyms(text: str) -> str:
    """MRI -> אֶם אָר אַיי. Only in text that contains Hebrew (a Hebrew-voiced sentence)."""

    def spell(m: re.Match[str]) -> str:
        acr = m.group("acr")
        if acr in READ_AS_WORDS:
            return m.group(0)
        return (m.group("prefix") or "") + " ".join(LETTER_NAMES[c] for c in acr)

    return _LATIN_ACRONYM.sub(spell, text)
