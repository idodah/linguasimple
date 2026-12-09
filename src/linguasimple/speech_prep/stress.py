"""Lexical stress for words whose letters and nikud are the same but whose stress is not.

Standard nikud does not mark stress. Most words are stressed by rule or by RenikudPlus, which
predicts stress per letter from context. A few frequent pairs differ only in stress, and the
evaluation found RenikudPlus nearly random on the largest class, the feminine singular of hollow
verbs: בָּאָה is BA-a "she came" (past) or ba-A "she is coming" (present); likewise קמה, שבה,
גרה, רצה, שרה, שמה. It gives each verb one stress whatever the context. The pairs are listed in
configs/hebrew/stress.yaml.

For a listed word, the first evidence that applies:

1. Part of speech, for spellings listed by_pos (מנה: verb MA-na, noun ma-NA), from DictaBERT.
2. The English source: a past form of the verb ("came") or a present one ("is coming").
3. Hebrew time words in the sentence: אתמול, שלשום, בעבר, "בשבוע שעבר" (past); עכשיו, כרגע,
   מחר, תמיד, "כל יום", "בדרך כלל", "כבר שנים" (present). Both kinds: no decision.
4. A verb coordinated with it (היא קמה ושתתה קפה) whose tense DictaBERT gives, if not itself
   a listed form.
5. Otherwise RenikudPlus's stress stays.

The decision is reported, and with renikud.stress_marks = targeted (or non_final / all) it is
written as U+05AB on the stressed syllable of each decided word.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from linguasimple.core.types import Lang
from linguasimple.hebrew.inflection import prefix_splits
from linguasimple.hebrew.morphology import Analysis, MorphAnalyzer, Token
from linguasimple.speech_prep.g2p import STRESS_NIKUD
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.pronunciation import add_stress_mark

_WORD = re.compile("[א-ת][א-ת֑-ֽֿ-ׇ]*")
_VOWEL_MARKS = set("ֱֲֳִֵֶַָׇֹֻ")  # vowel points (not sheva)
_PAST, _PRESENT = 2, 1  # stress from the end
_PAST_CUES = ("אתמול", "שלשום", "שעבר", "שעברה", "בעבר")
_PRESENT_CUES = ("עכשיו", "כרגע", "מחר", "תמיד", "בקרוב", "כל יום", "כל בוקר", "כל ערב",
                 "כל שבוע", "בדרך כלל", "כבר שנים", "בימים אלה")  # fmt: skip


def _cue_pattern(cues: Sequence[str]) -> re.Pattern[str]:
    # Whole words, with up to two proclitics (ומאתמול) but not inside a word (למחרת).
    alternation = "|".join(re.escape(c) for c in cues)
    return re.compile(rf"(?<![א-ת])[ובלמשה]{{0,2}}(?:{alternation})(?![א-ת])")


_PAST_CUE, _PRESENT_CUE = _cue_pattern(_PAST_CUES), _cue_pattern(_PRESENT_CUES)


@dataclass(frozen=True)
class _Verb:
    spelling: str
    past: tuple[str, ...]
    present: tuple[str, ...]


@dataclass
class StressDecision:
    word: str  # plain, as written
    stress: int  # 1 = last syllable, 2 = the one before
    evidence: str
    model: int | None = None  # RenikudPlus's stress, when known
    changed: bool = field(init=False)

    def __post_init__(self) -> None:
        self.changed = self.model is not None and self.model != self.stress

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


class StressLexicon:
    def __init__(self, verbs: Sequence[_Verb], by_pos: dict[str, dict[str, int]]) -> None:
        self.verbs = {v.spelling: v for v in verbs}
        self.by_pos = by_pos
        self._en = {
            v.spelling: (_forms(v.past), _forms(v.present)) for v in verbs
        }  # compiled English cues

    @classmethod
    def load(cls, path: Path) -> StressLexicon:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        verbs = [
            _Verb(str(v["spelling"]), tuple(v.get("past") or ()), tuple(v.get("present") or ()))
            for v in data.get("hollow_verbs") or []
        ]
        by_pos = {
            str(e["spelling"]): {k: int(v) for k, v in e.items() if k != "spelling"}
            for e in data.get("by_pos") or []
        }
        return cls(verbs, by_pos)

    def entry(self, word: str) -> str | None:
        """The listed spelling of `word`, also with prefixes (ושבאה -> באה)."""
        for _, stem in prefix_splits(word):
            if stem in self.verbs or stem in self.by_pos:
                return stem
        return None

    def decide(
        self,
        text: str,
        analysis: Analysis,
        model: dict[int, int] | None = None,
        source_text: str = "",
        source_lang: Lang | None = None,
    ) -> dict[int, StressDecision]:
        """Word index (in `text`, unvocalized) -> decision, for each listed word."""
        tokens = _tokens_by_word(text, analysis)
        out: dict[int, StressDecision] = {}
        for i, m in enumerate(_WORD.finditer(text)):
            listed = self.entry(m.group())
            hit = tokens.get(i)
            if listed is None or hit is None:
                continue
            t_index, token = hit
            found = self._evidence(listed, t_index, token, analysis, text, source_text, source_lang)
            if found is None:
                continue
            stress, evidence = found
            out[i] = StressDecision(m.group(), stress, evidence, (model or {}).get(i))
        return out

    def _evidence(
        self,
        listed: str,
        t_index: int,
        token: Token,
        analysis: Analysis,
        text: str,
        source_text: str,
        source_lang: Lang | None,
    ) -> tuple[int, str] | None:
        if listed in self.by_pos:
            stress = self.by_pos[listed].get(token.pos)
            return (stress, f"pos:{token.pos}") if stress else None
        if token.pos not in ("VERB", "AUX") or token.feats.get("Gender") == "Masc":
            return None  # הוא רָצָה "he wanted" is another verb
        if source_lang is Lang.EN and source_text:
            past, present = self._en[listed]
            is_past, is_present = bool(past.search(source_text)), bool(present.search(source_text))
            if is_past != is_present:
                return (_PAST, "source:past") if is_past else (_PRESENT, "source:present")
        sentence = _sentence_of(token, analysis, text)
        past_cue = bool(_PAST_CUE.search(sentence))
        present_cue = bool(_PRESENT_CUE.search(sentence))
        if past_cue != present_cue:
            return (_PAST, "context:past") if past_cue else (_PRESENT, "context:present")
        for j, other in enumerate(analysis.tokens):
            linked = (other.head == t_index or token.head == j) and "conj" in (
                other.dep_func + token.dep_func
            )
            if j == t_index or not linked or other.pos != "VERB" or self.entry(other.text):
                continue
            tense = other.feats.get("Tense")
            if tense == "Past":
                return _PAST, f"conj:{other.text}"
            if tense == "Pres" or other.feats.get("VerbForm") == "Part":
                return _PRESENT, f"conj:{other.text}"
        return None


def _forms(words: Sequence[str]) -> re.Pattern[str]:
    alternation = "|".join(re.escape(w) for w in words) or "(?!)"
    return re.compile(rf"\b(?:{alternation})\b", re.IGNORECASE)


def _tokens_by_word(text: str, analysis: Analysis) -> dict[int, tuple[int, Token]]:
    by_start = {t.start: (i, t) for i, t in enumerate(analysis.tokens)}
    out = {}
    for i, m in enumerate(_WORD.finditer(text)):
        hit = by_start.get(m.start())
        if hit is not None and hit[1].text == m.group():
            out[i] = hit
    return out


def _sentence_of(token: Token, analysis: Analysis, text: str) -> str:
    same = [t for t in analysis.tokens if t.sentence == token.sentence]
    return text[same[0].start : same[-1].end] if same else text


def model_stress(g2p: Any, text: str) -> dict[int, int]:
    """RenikudPlus's stress (from the end) per Hebrew word index of unvocalized `text`."""
    result = g2p.analyze(text)
    starts = {m.start(): i for i, m in enumerate(_WORD.finditer(text))}
    out = {}
    for start, _, phones in result.word_phones():
        index = next((starts[s] for s in range(start, start + 4) if s in starts), None)
        vowels = [p for p in sorted(phones, key=lambda p: p.index) if p.vowel]
        stressed = [n for n, p in enumerate(vowels) if p.stressed]
        if index is not None and stressed:
            out[index] = len(vowels) - stressed[0]
    return out


def mark_stress(word: str, stress: int) -> str:
    """`word` (vocalized) with U+05AB on its `stress`-th syllable from the end (any existing
    stress mark is moved). Unchanged if the word has fewer vowels than that."""
    word = word.replace(STRESS_NIKUD, "")
    letters: list[tuple[int, str]] = []  # (letter number, its marks)
    for ch in unicodedata.normalize("NFD", word):
        if "א" <= ch <= "ת":
            letters.append((len(letters), ""))
        elif letters:
            n, marks = letters[-1]
            letters[-1] = (n, marks + ch)
    plain = strip_nikud(word)
    voweled = [
        n
        for n, marks in letters
        if set(marks) & _VOWEL_MARKS or (plain[n] == "ו" and "ּ" in marks and n > 0)
    ]
    if len(voweled) < stress:
        return word
    return add_stress_mark(word, voweled[-stress])


def resolve_stress(
    text: str,
    lexicon: StressLexicon,
    analyzer: MorphAnalyzer,
    g2p: Any = None,
    source_text: str = "",
    source_lang: Lang | None = None,
    write_marks: bool = False,
) -> tuple[str, list[StressDecision]]:
    """Decide the listed words of vocalized `text`; with `write_marks`, mark their stress."""
    plain = unicodedata.normalize("NFC", strip_nikud(text))
    words = list(_WORD.finditer(text))
    if len(words) != len(list(_WORD.finditer(plain))):
        return text, []
    if not any(lexicon.entry(m.group()) for m in _WORD.finditer(plain)):
        return text, []
    model = model_stress(g2p, plain) if g2p is not None else None
    decided = lexicon.decide(plain, analyzer.analyze(plain), model, source_text, source_lang)
    if not write_marks or not decided:
        return text, list(decided.values())
    out, pos = [], 0
    for i, m in enumerate(words):
        if i in decided:
            out += [text[pos : m.start()], mark_stress(m.group(), decided[i].stress)]
            pos = m.end()
    out.append(text[pos:])
    return "".join(out), list(decided.values())
