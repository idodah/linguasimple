"""Rule-based Hebrew word forms: prefixes, spelling variants and inflection suffixes.

Hebrew attaches up to three proclitics to a word (ו "and", ש/כש "that/when", the prepositions
ב כ ל מ, the article ה) and inflects nouns and adjectives for number, gender and construct
state with suffixes. One
dictionary word therefore appears in many written forms. These rules map a written form to the
forms a dictionary lists, without a model:

- prefix_splits:  every (prefix, stem) the proclitic grammar allows
- spelling_key:   final letters as regular letters, יי -> י and וו -> ו
- base_forms:     stems with plural, feminine and construct suffixes undone (one direction only:
                  inflected -> listed form, never the reverse)
- phrase_matches: a query matches a dictionary phrase word by word; the first word may carry any
                  prefixes, later ones the article or a preposition

DictaBERT (hebrew.morphology) does the same from context with a model; these rules are the
always-available fallback and are deterministic.
"""

from __future__ import annotations

import re
import unicodedata

# ו, then ש / כש, then a preposition, the article, or מ + article. Group 3 = nominal prefix.
PREFIX = re.compile("^(ו)?(כש|ש)?(מה|[בכלמה])?$")
_FINALS = str.maketrans("ךםןףץ", "כמנפצ")
_HEBREW = re.compile("[א-ת]")
_NIKUD = re.compile("[֑-ׇ]")

# Suffix rules, on the letters as written: inflected ending -> listed endings. Longest endings
# first; every rule that applies contributes candidates.
_SUFFIXES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ויות", ("ות",)),
    ("יות", ("יה", "ית")),
    ("יים", ("י",)),
    ("ות", ("ה", "ת", "")),
    ("ים", ("", "ה")),
    ("ית", ("י",)),
    ("ת", ("", "ה")),
    ("ה", ("",)),
    ("י", ("", "ה")),  # also the construct plural
)
_EN_SUFFIXES = (("ies", "y"), ("es", ""), ("s", ""))


def spelling_key(word: str) -> str:
    word = unicodedata.normalize("NFC", _NIKUD.sub("", word))
    word = word.translate(_FINALS)
    return word.replace("יי", "י").replace("וו", "ו")


def prefix_splits(word: str, min_stem: int = 2) -> list[tuple[str, str]]:
    """("", word) and every (prefix, stem) whose prefix is a valid proclitic sequence."""
    out = [("", word)]
    for i in range(1, min(5, len(word) - min_stem + 1)):  # four letters: the longest prefix
        if PREFIX.match(word[:i]):
            out.append((word[:i], word[i:]))
    return out


def _unsuffix(stem: str) -> set[str]:
    forms = {stem}
    for ending, replacements in _SUFFIXES:
        if stem.endswith(ending) and len(stem) - len(ending) >= 2:
            forms |= {stem[: -len(ending)] + r for r in replacements}
    return forms


def base_forms(word: str, prefixes: bool = True, suffixes: bool = True) -> set[str]:
    """Spelling keys of the forms `word` may be an inflection of (itself included)."""
    word = word.lower()
    if not _HEBREW.search(word):
        out = {word}
        if suffixes:
            out |= {word[: -len(e)] + r for e, r in _EN_SUFFIXES if word.endswith(e)}
        return out
    word = unicodedata.normalize("NFC", _NIKUD.sub("", word))
    out = set()
    for _, stem in prefix_splits(word) if prefixes else [("", word)]:
        # Endings are undone on the letters as written (final letters, doubled יי), then keyed.
        out |= {spelling_key(f) for f in (_unsuffix(stem) if suffixes else {stem})}
    return {f for f in out if len(f) >= 2}


def phrase_matches(query: str, phrase: str) -> bool:
    """Does `query` (as written) name the dictionary `phrase`? Same number of words; each query
    word must reduce (prefixes, then suffixes) to the phrase word, or to the phrase word without
    its own prefixes."""
    q, p = query.split(), phrase.split()
    if len(q) != len(p) or not q:
        return False
    for qw, pw in zip(q, p, strict=True):
        listed = base_forms(pw, prefixes=True, suffixes=False)
        if not base_forms(qw) & listed:
            return False
    return True
