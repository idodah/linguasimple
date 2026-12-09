"""The hidden definite article after the prefixes ב, כ, ל (speech preparation).

Hebrew writes the article ה as a prefix (הַבַּיִת "the house"), but after ב/כ/ל it merges into
the preposition and disappears from the spelling: בבית is בְּבַיִת "in a house" or בַּבַּיִת
"in the house". Only the vowel of the prefix (and a dagesh in the next letter) tells them apart,
so a nikud model must guess, and the evaluation found it mostly guesses "the".

For each noun DictaBERT splits as [ו/ש/כש]* + ב/כ/ל + noun, the first evidence that applies:

1. Hebrew grammar. A following adjective agrees in definiteness (בבית הגדול: the; בבית גדול:
   a). A following של makes it definite (בבית שלי: בַּבַּיִת). A noun in construct with the next
   noun never takes the article (בבית ספר, בבית החולים: בְּבֵית).
2. The English source. Prepositional phrases with an explicit determiner ("in the", "to a")
   are paired in order with the Hebrew nouns of the same prefix (in/at/inside/into: ב, to/for:
   ל, like: כ), only when the counts match.
3. Otherwise the model's reading stays.

The prefix vowel and the noun's first letter are then rewritten: definite = patah and a dagesh
(qamats before א ע ר, patah without dagesh before ה ח); indefinite = sheva (hiriq before a
sheva, a hataf vowel's short vowel before a hataf). Letters never change.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass

from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import MorphAnalyzer, Token
from linguasimple.speech_prep.nikud import strip_nikud

log = logging.getLogger(__name__)

_SHEVA, _PATAH, _QAMATS, _HIRIQ, _SEGOL, _DAGESH = "ְ", "ַ", "ָ", "ִ", "ֶ", "ּ"
_HATAF = {"ֲ": _PATAH, "ֱ": _SEGOL, "ֳ": _QAMATS}
_VOWELS = set("ְֱֲֳִֵֶַָׇֹֻ")
_WORD = re.compile("[א-ת][א-ת֑-ֽֿ-ׇ]*")
_PREPOSITIONS = "בכל"
_OUTER = "וש"  # conjunction and relative prefixes that may stand before them

# English preposition -> Hebrew prefix letter; determiner -> definite?
_EN_PREP = {"in": "ב", "at": "ב", "inside": "ב", "into": "ב", "to": "ל", "for": "ל",
            "towards": "ל", "like": "כ"}  # fmt: skip
_EN_DET = {"the": True, "this": True, "that": True, "these": True, "those": True,
           "a": False, "an": False}  # fmt: skip
_EN_PP = re.compile(r"\b(" + "|".join(_EN_PREP) + r")\s+(" + "|".join(_EN_DET) + r")\b", re.I)


@dataclass(frozen=True)
class ArticleDecision:
    word: str  # as the model vocalized it
    definite: bool
    evidence: str
    spoken: str  # after the decision
    changed: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "word": self.word,
            "definite": self.definite,
            "evidence": self.evidence,
            "spoken": self.spoken,
            "changed": self.changed,
        }


def _clusters(word: str) -> list[list[str]]:
    out: list[list[str]] = []
    for ch in unicodedata.normalize("NFD", word):
        if "א" <= ch <= "ת" or not out:
            out.append([ch, ""])
        else:
            out[-1][1] += ch
    return out


def _vowel(marks: str) -> str:
    return "".join(c for c in marks if c in _VOWELS)


def model_reading(word: str, prep_index: int) -> bool | None:
    """Whether the model read the prefix at `prep_index` as carrying the article."""
    clusters = _clusters(word)
    if prep_index + 1 >= len(clusters):
        return None
    vowel = _vowel(clusters[prep_index][1])
    if vowel in (_PATAH, _QAMATS):
        return True
    if vowel in (_SHEVA, _HIRIQ):
        return False
    return None


def with_article(word: str, prep_index: int, definite: bool) -> str:
    """`word` with the prefix at `prep_index` vocalized with or without the article."""
    clusters = _clusters(word)
    prep, first = clusters[prep_index], clusters[prep_index + 1]
    base_marks = "".join(c for c in prep[1] if c not in _VOWELS)
    first_vowel = _vowel(first[1])
    first_other = "".join(c for c in first[1] if c not in _VOWELS and c != _DAGESH)
    letter = first[0]
    if definite:
        if letter in "אער":
            prep[1], first[1] = base_marks + _QAMATS, first_other + first_vowel
        elif letter in "הח":
            prep[1], first[1] = base_marks + _PATAH, first_other + first_vowel
        else:
            prep[1], first[1] = base_marks + _PATAH, first_other + _DAGESH + first_vowel
    elif first_vowel == _SHEVA and letter == "י":
        prep[1], first[1] = base_marks + _HIRIQ, first_other  # בִּירוּשָׁלַיִם
    elif first_vowel == _SHEVA:
        prep[1], first[1] = base_marks + _HIRIQ, first_other + first_vowel
    elif first_vowel in _HATAF:
        prep[1], first[1] = base_marks + _HATAF[first_vowel], first_other + first_vowel
    else:
        prep[1], first[1] = base_marks + _SHEVA, first_other + first_vowel
    return unicodedata.normalize("NFC", "".join(c + m for c, m in clusters))


@dataclass
class _Candidate:
    index: int  # word index in the text
    token_index: int
    prep: str
    prep_index: int  # letter index of ב/כ/ל in the word


def _candidates(tokens: dict[int, tuple[int, Token]]) -> list[_Candidate]:
    out = []
    for index, (t_index, token) in sorted(tokens.items()):
        segs = token.segments
        if token.pos != "NOUN" or len(segs) < 2 or "".join(segs) != token.text:
            continue
        prefixes, prep = segs[:-1], segs[-2]
        if prep not in _PREPOSITIONS or any(p not in _OUTER and p != "כש" for p in prefixes[:-1]):
            continue
        out.append(_Candidate(index, t_index, prep, sum(len(p) for p in prefixes[:-1])))
    return out


def _grammar(c: _Candidate, analysis_tokens: tuple[Token, ...]) -> tuple[bool, str] | None:
    nxt_i = c.token_index + 1
    if nxt_i >= len(analysis_tokens):
        return None
    nxt = analysis_tokens[nxt_i]
    if nxt.sentence != analysis_tokens[c.token_index].sentence:
        return None
    if nxt.head == c.token_index and nxt.dep_func.startswith("compound"):
        return False, "construct"
    if nxt.text.startswith("של") and nxt.pos in ("ADP", "PRON"):
        return True, "של"
    if nxt.pos == "ADJ" and nxt.head == c.token_index:
        return nxt.segments[0] == "ה", "adjective"
    return None


def _source(cands: list[_Candidate], source_text: str) -> dict[int, bool]:
    """Word index -> definite, from English PPs with a determiner, paired in order per prefix."""
    phrases: dict[str, list[bool]] = {}
    for m in _EN_PP.finditer(source_text):
        phrases.setdefault(_EN_PREP[m.group(1).lower()], []).append(_EN_DET[m.group(2).lower()])
    out = {}
    for prep, found in phrases.items():
        hebrew = [c for c in cands if c.prep == prep]
        if len(hebrew) == len(found):
            out.update({c.index: d for c, d in zip(hebrew, found, strict=True)})
    return out


def resolve_articles(
    text: str,
    analyzer: MorphAnalyzer,
    source_text: str = "",
    source_lang: Lang | None = None,
    skip: frozenset[str] = frozenset(),
) -> tuple[str, list[ArticleDecision]]:
    """The vocalized `text` with each hidden article after ב/כ/ל decided where evidence allows.
    Words in `skip` (plain spellings, e.g. those the homograph dictionary decided) are kept."""
    words = list(_WORD.finditer(text))
    plain = unicodedata.normalize("NFC", strip_nikud(text))
    analysis = analyzer.analyze(plain)
    by_start = {t.start: (i, t) for i, t in enumerate(analysis.tokens)}
    tokens: dict[int, tuple[int, Token]] = {}
    for i, m in enumerate(_WORD.finditer(plain)):
        hit = by_start.get(m.start())
        if hit is not None and hit[1].text == m.group():
            tokens[i] = hit
    if len(words) != len(list(_WORD.finditer(plain))):
        return text, []
    cands = _candidates(tokens)
    if not cands:
        return text, []
    from_source = _source(cands, source_text) if source_lang is Lang.EN and source_text else {}

    decisions: list[ArticleDecision] = []
    replace: dict[int, str] = {}
    for c in cands:
        if tokens[c.index][1].text in skip:
            continue
        found = _grammar(c, analysis.tokens)
        if found is None and c.index in from_source:
            found = (from_source[c.index], "source")
        if found is None:
            continue
        definite, evidence = found
        word = words[c.index].group()
        before = model_reading(word, c.prep_index)
        spoken = word if before is definite else with_article(word, c.prep_index, definite)
        decisions.append(ArticleDecision(word, definite, evidence, spoken, spoken != word))
        if spoken != word:
            replace[c.index] = spoken
    if not replace:
        return text, decisions
    out, pos = [], 0
    for i, m in enumerate(words):
        if i in replace:
            out += [text[pos : m.start()], replace[i]]
            pos = m.end()
    out.append(text[pos:])
    return "".join(out), decisions
