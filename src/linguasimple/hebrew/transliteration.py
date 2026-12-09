"""English words left untranslated in a Hebrew answer, written in Hebrew letters.

A translation model sometimes writes an English word in Hebrew letters instead of translating
it. Some such words are normal Hebrew loanwords (טלפון, אינטרנט), but others are not, and some
are real Hebrew words with another meaning: asked for "The barber counted how many pages there
are in his book", gpt-5.4-mini wrote הברבר ("the barbarian / the Berber") every time, avoiding
"הספר ספר" (barber and counted are both written ספר), and the judge passed it.

The test compares consonant skeletons, with sounds Hebrew spelling merges put in one class
(b/v/w, p/f, k/c/q/kh, s/z/sh/ts, t/th). Vowels and the letters that mostly write vowels
(א ה ע ו י; English a e i o u y w h) are ignored: barber -> BRBR, ברבר -> BRBR. A match is a
candidate, not an error: the validation feedback asks the model to keep the word only if it
is the usual Hebrew word.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from linguasimple.hebrew.inflection import prefix_splits

_HE_CLASS = {
    "ב": "B", "פ": "P", "ף": "P", "כ": "K", "ך": "K", "ק": "K", "ח": "K", "ג": "G", "ד": "D",
    "ת": "T", "ט": "T", "ס": "S", "ש": "S", "ז": "S", "צ": "S", "ץ": "S", "ל": "L", "מ": "M",
    "ם": "M", "נ": "N", "ן": "N", "ר": "R",
}  # fmt: skip
_EN_DIGRAPHS = (("sch", "S"), ("ph", "P"), ("ck", "K"), ("ch", "S"), ("sh", "S"), ("th", "T"),
                ("kh", "K"), ("gh", ""), ("qu", "KB"))  # fmt: skip
_EN_CLASS = {"b": "B", "v": "B", "f": "P", "p": "P", "k": "K", "q": "K", "g": "G", "j": "G",
             "d": "D", "t": "T", "s": "S", "z": "S", "x": "KS", "l": "L", "m": "M", "n": "N",
             "r": "R"}  # fmt: skip
_STOPWORDS = {
    "this",
    "that",
    "with",
    "from",
    "have",
    "were",
    "there",
    "their",
    "about",
    "what",
    "when",
    "which",
    "will",
    "would",
    "could",
    "should",
    "these",
    "those",
    "into",
}
_EN_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_HE_WORD = re.compile("[א-ת][א-ת'׳\"״]*")
MIN_SKELETON = 4  # 3 matched by chance (don't / מדיניות, north / נראתה)


def hebrew_skeleton(word: str) -> str:
    return "".join(_HE_CLASS.get(ch, "") for ch in word)


def english_skeleton(word: str) -> str:
    w, out, i = word.lower(), [], 0
    while i < len(w):
        for digraph, cls in _EN_DIGRAPHS:
            if w.startswith(digraph, i):
                out.append(cls)
                i += len(digraph)
                break
        else:
            ch = w[i]
            if ch == "c":  # soft before e/i/y: cent, city
                out.append("S" if w[i + 1 : i + 2] in ("e", "i", "y") else "K")
            else:
                out.append(_EN_CLASS.get(ch, ""))
            i += 1
    skeleton = "".join(out)
    return re.sub(r"(.)\1+", r"\1", skeleton)  # doubled letters: barber, coffee


def _names(source: str) -> set[str]:
    """Capitalized words, also at the start of a sentence (Kennedy said...): names are
    transliterated on purpose. A capitalized common word is missed, a small loss."""
    return {m.group().lower() for m in _EN_WORD.finditer(source) if m.group()[0].isupper()}


@dataclass(frozen=True)
class Transliteration:
    english: str
    hebrew: str  # as written in the answer (with any prefix)


def transliterated_words(
    source: str, output: str, allowed: frozenset[str] = frozenset()
) -> list[Transliteration]:
    """Words of the English `source` that the Hebrew `output` writes in Hebrew letters.
    `allowed`: English words (lowercase) whose transliteration is the usual Hebrew word."""
    names = _names(source)
    english: dict[str, str] = {}
    for m in _EN_WORD.finditer(source):
        word = m.group().lower()
        if len(word) < 4 or word in _STOPWORDS or word in names or word in allowed:
            continue
        if len(skeleton := english_skeleton(word)) >= MIN_SKELETON:
            english.setdefault(skeleton, word)
    found = []
    for m in _HE_WORD.finditer(output):
        written = m.group()
        for _, stem in prefix_splits(written.replace("'", "").replace("׳", "")):
            skeleton = re.sub(r"(.)\1+", r"\1", hebrew_skeleton(stem))
            if skeleton in english:
                found.append(Transliteration(english[skeleton], written))
                break
    return found
