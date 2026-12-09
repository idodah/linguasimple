"""Homograph readings from a pronunciation dictionary (configs/hebrew/homographs.yaml).

Runs after the nikud models, on the speech text. For each word whose letters are a dictionary
spelling (with or without the prefixes ו, ש, כש, ה, ב, כ, ל, מ, מה), the reading is chosen by:
1. grammar: an article prefix (ה) rules out verbs, adverbs, prepositions and particles; a
   preposition prefix (ב, כ, ל, מ) rules out verbs; a following את means a verb; a following של,
   or a preceding את, כל or preposition, rules out a verb. One reading left -> it is chosen.
2. the source text (English): cue words of the remaining readings. One reading cued -> chosen.
   Several cued and as many cues as occurrences in the Hebrew -> paired in order.
3. morphology (with DictaBERT, hebrew.morphology): its part of speech, verb or not; one
   reading left -> chosen.
4. Hebrew context: cue words within three words; exactly one reading cued -> chosen (not when
   the same spelling occurs again within those words).
5. otherwise the model's reading stays.
Prefixes are split by rule (hebrew.inflection), which cannot tell a prefix from the first
letter of an inflected verb: לספר is ל + סֵפֶר ("to a book") or the infinitive לְסַפֵּר ("to
tell"). Such look-alikes are dictionary entries of their own, and with DictaBERT a word it
reads as one verb with no prefix is left to the nikud model. A listed prefixed form composes
with more prefixes: ההרים הֶהָרִים -> מההרים מֵהֶהָרִים.
A chosen reading replaces the model's nikud only when the two sound different
(g2p.readings_match). Words that had nikud before the models ran are left as written. Every
decision is reported (word, reading, sense, evidence, whether the text changed).
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from linguasimple.core.types import Lang
from linguasimple.hebrew.inflection import PREFIX as _PREFIX
from linguasimple.hebrew.inflection import prefix_splits
from linguasimple.hebrew.morphology import MorphAnalyzer, Token
from linguasimple.speech_prep.g2p import readings_match
from linguasimple.speech_prep.nikud import _clusters, has_nikud, prefix_vowels, strip_nikud

log = logging.getLogger(__name__)

POS = frozenset({"noun", "adj", "verb", "adv", "prep", "particle"})
_AFTER_ARTICLE = frozenset({"noun", "adj"})
_WORD = re.compile("[א-ת][א-ת֑-ֽֿ-ׇ]*")  # letters and marks; maqaf and geresh end a word
_VERB_POS = ("VERB", "AUX")  # DictaBERT (UD) tags
_PREPOSITIONS = frozenset(
    [
        "על",
        "אל",
        "עם",
        "של",
        "ליד",
        "אחרי",
        "לפני",
        "בלי",
        "כמו",
        "מול",
        "בתוך",
        "מתחת",
        "מעל",
        "בין",
        "אצל",
        "לגבי",
        "בשביל",
    ]
)
_DAGESH = "ּ"
_WINDOW = 3


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _plain(word: str) -> str:
    return _nfc(strip_nikud(word))


@dataclass(frozen=True)
class Reading:
    spelling: str
    nikud: str
    pos: frozenset[str]
    sense: str
    en: tuple[str, ...] = ()
    he: tuple[str, ...] = ()
    forms: tuple[tuple[str, str], ...] = ()  # (prefixed spelling, full nikud)

    @property
    def is_verb(self) -> bool:
        return "verb" in self.pos

    def form(self, surface: str) -> tuple[str, str] | None:
        """(extra prefix, listed vocalized form) when `surface` is a listed form, possibly with
        more prefixes in front: מההרים = מ + ההרים."""
        for listed, vocalized in sorted(self.forms, key=lambda f: -len(f[0])):
            if surface == listed:
                return "", vocalized
            lead = surface[: -len(listed)]
            own = listed[: len(listed) - len(self.spelling)]
            if surface.endswith(listed) and _PREFIX.match(lead + own):
                return lead, vocalized
        return None


@dataclass
class Decision:
    word: str  # the word as it appears (no nikud)
    reading: str  # the nikud spoken
    sense: str
    evidence: str  # grammar | source:<cue> | source:aligned | context:<word> | model
    changed: bool  # the model's nikud was replaced

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class HomographLexicon:
    """Spelling -> readings, loaded from YAML and checked: every nikud has exactly the letters of
    its spelling, every form ends with the spelling, every pos is known."""

    def __init__(self, entries: dict[str, list[Reading]]) -> None:
        self.entries = entries
        self._cues: dict[str, re.Pattern[str]] = {}
        for readings in entries.values():
            for r in readings:
                if r.en:
                    words = "|".join(re.escape(w) for w in r.en)
                    self._cues[r.nikud] = re.compile(rf"\b(?:{words})(?:'s)?\b", re.IGNORECASE)

    @classmethod
    def load(cls, path: Path) -> HomographLexicon:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        entries: dict[str, list[Reading]] = {}
        for spelling, items in (data.get("entries") or {}).items():
            spelling = _nfc(str(spelling))
            readings = [_reading(spelling, item) for item in items]
            if len(readings) < 2:
                raise ValueError(f"{path}: {spelling} needs at least two readings")
            entries[spelling] = readings
        return cls(entries)

    def lookup(self, plain: str) -> tuple[str, str] | None:
        """(prefix, spelling) for a word without nikud, the exact spelling first."""
        for prefix, rest in prefix_splits(plain):  # ("", plain) first, then shortest prefix
            if rest in self.entries:
                return prefix, rest
        return None

    def translation_hints(self, source: str, output: str) -> list[str]:
        """For a revision: the dictionary word for source nouns the answer seems to lack. A model
        may avoid a spelling that would repeat (הספר ספר ... בספר for "the barber counted ... in
        his book") and write another word (הספרן "the librarian"). When the source has more cue
        words of a spelling than the answer has forms of it, each noun cue gets a hint (verbs
        are left out: their spelling depends on the subject, ספר / ספרה / ספרו)."""

        def base(spelling: str) -> str:  # look-alike entries with a prefix (לספר) count as ספר
            rest = spelling[1:]
            return rest if spelling[:1] in "ובכלמהש" and rest in self.entries else spelling

        counts: Counter[str] = Counter()
        for m in re.finditer("[א-ת]+", output):
            if (found := self.lookup(m.group())) is not None:
                counts[base(found[1])] += 1
        hints = []
        for spelling in self.entries:
            if base(spelling) != spelling:
                continue
            cues = self.cue_matches(spelling, source)
            if len(cues) <= counts[spelling]:
                continue
            for _, cue, r in cues:
                if "noun" not in r.pos:
                    continue
                hint = (
                    f'"{cue}" is usually {spelling} ({r.nikud}, {r.sense}) in Hebrew. If the same '
                    "spelling also stands for another word in the sentence, that is normal Hebrew."
                )
                if hint not in hints:
                    hints.append(hint)
        return hints

    def cue_matches(self, spelling: str, source: str) -> list[tuple[int, str, Reading]]:
        """(position, cue word, reading) for every English cue in the source, in order."""
        found = []
        for r in self.entries[spelling]:
            if (pattern := self._cues.get(r.nikud)) is not None:
                found += [(m.start(), m.group(), r) for m in pattern.finditer(source)]
        return sorted(found, key=lambda x: x[0])


def _reading(spelling: str, item: dict[str, Any]) -> Reading:
    nikud = _nfc(str(item["nikud"]))
    if _plain(nikud) != spelling:
        raise ValueError(f"homographs: {nikud} is not a reading of {spelling}")
    pos = item.get("pos", "noun")
    pos_set = frozenset([pos] if isinstance(pos, str) else pos)
    if not pos_set <= POS:
        raise ValueError(f"homographs: {spelling} {nikud}: unknown pos {sorted(pos_set - POS)}")
    forms = tuple((_nfc(k), _nfc(v)) for k, v in (item.get("forms") or {}).items())
    for surface, vocalized in forms:
        if not surface.endswith(spelling) or _plain(vocalized) != surface:
            raise ValueError(f"homographs: form {surface}: {vocalized} does not fit {spelling}")
    return Reading(
        spelling=spelling,
        nikud=nikud,
        pos=pos_set,
        sense=str(item.get("sense", "")),
        en=tuple(str(w) for w in item.get("en") or ()),
        he=tuple(_nfc(str(w)) for w in item.get("he") or ()),
        forms=forms,
    )


@dataclass
class _Occurrence:
    start: int
    end: int
    word: str  # as in the text (with the model's nikud)
    plain: str
    prefix: str
    spelling: str
    candidates: list[Reading] = field(default_factory=list)
    chosen: Reading | None = None
    evidence: str = "model"
    index: int = 0  # word index in the text
    pos: str = ""  # DictaBERT's part of speech, if analyzed


class HomographResolver:
    def __init__(self, lexicon: HomographLexicon) -> None:
        self.lexicon = lexicon

    @classmethod
    def load(cls, path: Path) -> HomographResolver:
        return cls(HomographLexicon.load(path))

    def resolve(
        self,
        text: str,
        given: str = "",
        source_text: str = "",
        source_lang: Lang | None = None,
        analyzer: MorphAnalyzer | None = None,
    ) -> tuple[str, list[Decision]]:
        """`text` is the speech text after the nikud models; `given` the same text before them
        (its words with nikud are kept as written). With an analyzer (DictaBERT), its prefix
        split and part of speech are used. Returns the new text and the decisions."""
        words = list(_WORD.finditer(text))
        plains = [_plain(m.group()) for m in words]
        given_marks = _given_marks(given, plains)
        hits = [None if given_marks[i] else self.lexicon.lookup(w) for i, w in enumerate(plains)]
        tokens = _tokens(text, analyzer) if analyzer and any(hits) else {}
        occurrences: list[_Occurrence] = []
        for i, m in enumerate(words):
            if (hit := hits[i]) is None:
                continue
            prefix, spelling = hit
            token = tokens.get(i)
            if prefix and token and len(token.segments) <= 1 and token.pos in _VERB_POS:
                continue  # one verb, no prefix: an infinitive or participle, not prefix + word
            occ = _Occurrence(m.start(), m.end(), m.group(), plains[i], prefix, spelling)
            occ.index, occ.pos = i, token.pos if token else ""
            occ.candidates = _grammar(
                self.lexicon.entries[spelling],
                prefix,
                plains[i - 1] if i else "",
                plains[i + 1] if i + 1 < len(plains) else "",
            )
            if len(occ.candidates) == 1:
                occ.chosen, occ.evidence = occ.candidates[0], "grammar"
            occurrences.append(occ)
        if source_text and source_lang is Lang.EN:
            self._source(occurrences, source_text)
        for occ in occurrences:  # Hebrew-only evidence where the source did not decide
            if occ.chosen is None and occ.pos:
                _morphology(occ)
            if occ.chosen is None:
                found = _context(occ.candidates, plains, occ.index, self.lexicon)
                if found is not None:
                    occ.chosen, occ.evidence = found
        return self._apply(text, occurrences)

    def _source(self, occurrences: list[_Occurrence], source: str) -> None:
        by_spelling: dict[str, list[_Occurrence]] = defaultdict(list)
        for occ in occurrences:
            by_spelling[occ.spelling].append(occ)
        for spelling, occs in by_spelling.items():
            matches = self.lexicon.cue_matches(spelling, source)
            if not matches:
                continue
            cued = {r.nikud: (cue, r) for _, cue, r in matches}
            if len(cued) == 1:
                cue, reading = next(iter(cued.values()))
                for occ in occs:
                    if occ.chosen is None and reading in occ.candidates:
                        occ.chosen, occ.evidence = reading, f"source:{cue.lower()}"
                continue
            if len(matches) == len(occs) and all(
                r in occ.candidates for (_, _, r), occ in zip(matches, occs, strict=True)
            ):
                for (_, cue, r), occ in zip(matches, occs, strict=True):
                    if occ.chosen is None:
                        occ.chosen, occ.evidence = r, f"source:{cue.lower()} (in order)"
                continue
            for occ in occs:
                left = [cued[r.nikud] for r in occ.candidates if r.nikud in cued]
                if occ.chosen is None and len(left) == 1:
                    occ.chosen, occ.evidence = left[0][1], f"source:{left[0][0].lower()}"

    def _apply(self, text: str, occurrences: list[_Occurrence]) -> tuple[str, list[Decision]]:
        decisions: list[Decision] = []
        out = text
        for occ in reversed(occurrences):
            if occ.chosen is None:
                continue
            if (form := occ.chosen.form(occ.plain)) is not None:
                lead, vocalized = form
                target = _nfc(_prefix_head(occ.word, lead, vocalized) + vocalized)
            else:
                target = _with_prefix(occ.word, occ.prefix, occ.chosen)
            changed = not readings_match(occ.word, target)
            if changed:
                out = out[: occ.start] + target + out[occ.end :]
            decisions.append(
                Decision(
                    occ.plain,
                    target if changed else occ.word,
                    occ.chosen.sense,
                    occ.evidence,
                    changed,
                )
            )
        decisions.reverse()
        return _nfc(out), decisions


def _tokens(text: str, analyzer: MorphAnalyzer) -> dict[int, Token]:
    """DictaBERT's token for each word index of `text` (analyzed without nikud)."""
    plain = _plain(text)
    try:
        analysis = analyzer.analyze(plain)
    except Exception:  # the rules still apply without it
        log.exception("morphological analysis failed; homograph rules only")
        return {}
    by_start = {t.start: t for t in analysis.tokens}
    out = {}
    for i, m in enumerate(_WORD.finditer(plain)):
        token = by_start.get(m.start())
        if token is not None and token.text == m.group():
            out[i] = token
    return out


def _morphology(occ: _Occurrence) -> None:
    """Narrow by DictaBERT's verb / not-verb reading; choose if one reading is left."""
    verb = occ.pos in _VERB_POS
    narrowed = [r for r in occ.candidates if (r.is_verb if verb else bool(r.pos - {"verb"}))]
    if len(narrowed) == 1:
        occ.chosen, occ.evidence = narrowed[0], f"morphology:{occ.pos}"
    elif narrowed:
        occ.candidates = narrowed


def _given_marks(given: str, plains: list[str]) -> list[bool]:
    """Per word of the text, whether it had nikud before the models ran."""
    if not given:
        return [False] * len(plains)
    before = [m.group() for m in _WORD.finditer(given)]
    if [_plain(w) for w in before] != plains:
        return [False] * len(plains)
    return [has_nikud(w) for w in before]


def _grammar(readings: list[Reading], prefix: str, prev: str, nxt: str) -> list[Reading]:
    left = list(readings)
    m = _PREFIX.match(prefix) if prefix else None
    nominal = m.group(3) if m else None
    if nominal and nominal.endswith("ה"):
        left = [r for r in left if r.pos & _AFTER_ARTICLE]
    elif nominal:
        left = [r for r in left if r.pos != {"verb"}]
    if nxt == "את" and any(r.is_verb for r in left):
        left = [r for r in left if r.is_verb]
    elif nxt == "של" or prev in ("את", "כל") or prev in _PREPOSITIONS:
        left = [r for r in left if r.pos != {"verb"}] or left
    return left or list(readings)


def _strip_prefix(plain: str) -> str:
    m = re.match("^[והבלמשכ]{1,2}", plain)
    return plain[m.end() :] if m and len(plain) - m.end() >= 2 else plain


def _context(
    candidates: list[Reading], plains: list[str], i: int, lexicon: HomographLexicon
) -> tuple[Reading, str] | None:
    """The one candidate with a Hebrew cue word within _WINDOW words (prefixes ignored). Not
    used when the same spelling occurs again within the window: a cue word there could belong
    to either occurrence (הספר ספר כמה עמודים: עמודים is about the book, not the barber)."""
    near = plains[max(0, i - _WINDOW) : i] + plains[i + 1 : i + 1 + _WINDOW]
    spelling = candidates[0].spelling
    if any((hit := lexicon.lookup(w)) and hit[1] == spelling for w in near):
        return None
    near_set = set(near) | {_strip_prefix(w) for w in near}
    hits = [(r, w) for r in candidates for w in r.he if w in near_set]
    if len({r.nikud for r, _ in hits}) == 1:
        return hits[0][0], f"context:{hits[0][1]}"
    return None


def _prefix_head(word: str, prefix: str, following: str) -> str:
    """The prefix letters with the model's marks, or standard vowels if the model left the word
    without nikud."""
    if not prefix:
        return ""
    if has_nikud(word):
        return "".join(c + m for c, m in _clusters(word)[: len(prefix)])
    return prefix_vowels(prefix, following)


def _with_prefix(word: str, prefix: str, reading: Reading) -> str:
    """The model's prefix marks + the reading's nikud. The first letter after the prefix keeps
    the model's dagesh (forte after the article, none after ו), when the model vocalized it.
    Without the model's nikud the prefix gets its standard vowel (nikud.prefix_vowels)."""
    if not prefix:
        return reading.nikud
    model = _clusters(word)
    vocalized = has_nikud(word)
    if not vocalized:
        return _nfc(prefix_vowels(prefix, reading.nikud) + reading.nikud)
    head = "".join(c + m for c, m in model[: len(prefix)])
    body = _clusters(reading.nikud)
    first_marks = body[0][1].replace(_DAGESH, "")
    if _DAGESH in model[len(prefix)][1]:
        first_marks = _DAGESH + first_marks
    body[0][1] = first_marks
    return _nfc(head + "".join(c + m for c, m in body))
