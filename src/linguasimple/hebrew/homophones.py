"""Hebrew homophones in speech transcripts: words spelled differently but said the same.

Israeli Hebrew no longer distinguishes several letter pairs: א/ע (both silent or a glottal stop),
ח/כ (both "kh"), כ/ק (both "k"), ט/ת (both "t") and ס/שׂ (both "s"). A recognizer that hears
"im" must choose between אם ("if") and עם ("with"); one that hears "vekhadome" may write
וקדומה, a non-word, for וכדומה. Some homophones differ in other letters (לא "no" / לו "to
him") and are listed in configs/hebrew/homophones.yaml.

For each word of a Hebrew transcript, HomophoneCorrector builds the spellings that sound the
same (up to two letter swaps, plus the listed groups, with any prefix kept) and keeps those that
are known words. If any remain, a masked language model scores each spelling in the sentence
(DictaBERT; the same model as the morphology analysis), and a word is replaced only when
another spelling scores higher by at least `margin` (natural-log units). A known word therefore
needs strong context to change, and an unknown word is replaced by a known one that fits.
"""

from __future__ import annotations

import dataclasses
import itertools
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml

from linguasimple.core.langid import detect_language
from linguasimple.core.types import Lang
from linguasimple.hebrew.inflection import prefix_splits
from linguasimple.providers.asr import Transcript

# Letters that sound the same in Israeli Hebrew (regular forms; finals are handled separately).
SOUND_ALIKE: dict[str, str] = {
    "א": "ע", "ע": "א", "ח": "כ", "כ": "חק", "ק": "כ", "ט": "ת", "ת": "ט", "ס": "ש", "ש": "ס",
}  # fmt: skip
_TO_FINAL = {"כ": "ך", "מ": "ם", "נ": "ן", "פ": "ף", "צ": "ץ"}
_FROM_FINAL = {v: k for k, v in _TO_FINAL.items()}
_WORD = re.compile("[א-ת]+(?:['\"״׳][א-ת]+)?")
MAX_SWAPS = 2
log = logging.getLogger(__name__)


def _regular(word: str) -> str:
    return "".join(_FROM_FINAL.get(c, c) for c in word)


def _final(word: str) -> str:
    return word[:-1] + _TO_FINAL.get(word[-1], word[-1]) if word else word


def respellings(word: str, max_swaps: int = MAX_SWAPS) -> set[str]:
    """Spellings of `word` that sound the same: up to `max_swaps` sound-alike letter swaps."""
    plain = _regular(word)
    slots = [i for i, c in enumerate(plain) if c in SOUND_ALIKE]
    out: set[str] = set()
    for n in range(1, min(max_swaps, len(slots)) + 1):
        for positions in itertools.combinations(slots, n):
            for letters in itertools.product(*(SOUND_ALIKE[plain[i]] for i in positions)):
                chars = list(plain)
                for i, c in zip(positions, letters, strict=True):
                    chars[i] = c
                out.add(_final("".join(chars)))
    out.discard(word)
    return out


class ContextScorer(Protocol):
    def known_word(self, word: str) -> bool: ...

    def word_scores(self, left: str, words: Sequence[str], right: str) -> list[float]: ...

    # Optional: def word_scores_many(self, items) -> list[list[float]], one batch for many words.


@dataclass(frozen=True)
class Correction:
    heard: str
    written: str
    gain: float  # score difference over the transcript's spelling (natural log)

    def as_dict(self) -> dict[str, object]:
        return {"heard": self.heard, "written": self.written, "gain": round(self.gain, 2)}


class HomophoneCorrector:
    def __init__(
        self,
        scorer: ContextScorer,
        groups: Sequence[Sequence[str]] = (),
        margin: float = 4.0,
        max_swaps: int = MAX_SWAPS,
    ) -> None:
        self.scorer = scorer
        self.margin = margin
        self.max_swaps = max_swaps
        self._groups: dict[str, set[str]] = {}
        for group in groups:
            for word in group:
                self._groups.setdefault(word, set()).update(w for w in group if w != word)

    @classmethod
    def load(cls, scorer: ContextScorer, path: Path, margin: float = 4.0) -> HomophoneCorrector:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(scorer, [list(g) for g in data.get("groups") or []], margin)

    def candidates(self, word: str) -> list[str]:
        """Known words that sound like `word` (prefixes kept as written)."""
        found = respellings(word, self.max_swaps)
        for prefix, stem in [("", word), *prefix_splits(word)]:
            found.update(prefix + alt for alt in self._groups.get(stem, ()))
        return sorted(w for w in found if w != word and self._known(w))

    def _known(self, word: str) -> bool:
        if self.scorer.known_word(word):
            return True
        return any(self.scorer.known_word(stem) for _, stem in prefix_splits(word))

    def proposals(self, text: str) -> list[tuple[int, int, Correction]]:
        """(start, end, best other spelling with its gain) for every word that has a known
        sound-alike scoring higher than the transcript's spelling, whatever the margin. All
        words of the text are scored in one batch."""
        items: list[tuple[re.Match[str], list[str]]] = []
        for m in _WORD.finditer(text):
            word = m.group(0)
            if any(c in word for c in "'\"״׳"):
                continue  # acronyms and abbreviations
            options = self.candidates(word)
            if options:
                items.append((m, [word, *options]))
        if not items:
            return []
        requests = [(text[: m.start()], spellings, text[m.end() :]) for m, spellings in items]
        many = getattr(self.scorer, "word_scores_many", None)
        all_scores = many(requests) if many else [self.scorer.word_scores(*r) for r in requests]
        out = []
        for (m, spellings), scores in zip(items, all_scores, strict=True):
            best = max(range(len(spellings)), key=lambda i: scores[i])
            if best:
                gain = scores[best] - scores[0]
                out.append((m.start(), m.end(), Correction(spellings[0], spellings[best], gain)))
        return out

    @staticmethod
    def apply(
        text: str, proposals: list[tuple[int, int, Correction]], margin: float
    ) -> tuple[str, list[Correction]]:
        kept = [(a, b, c) for a, b, c in proposals if c.gain >= margin]
        out, pos = [], 0
        for a, b, c in kept:
            out += [text[pos:a], c.written]
            pos = b
        out.append(text[pos:])
        return "".join(out), [c for _, _, c in kept]

    def correct(self, text: str) -> tuple[str, list[Correction]]:
        """The transcript with homophones respelled where the context clearly prefers it."""
        return self.apply(text, self.proposals(text), self.margin)


Corrector = Callable[[str], tuple[str, list[Correction]]]


def correct_transcript(transcript: Transcript, correct: Corrector | None) -> Transcript:
    """A Hebrew transcript with homophones respelled; the recognizer's text is kept in
    `heard`. Other transcripts, and failures, pass through unchanged."""
    if correct is None or not transcript.text.strip():
        return transcript
    language = transcript.language or detect_language(transcript.text)
    if language is not Lang.HE:
        return transcript
    try:
        text, changes = correct(transcript.text)
    except Exception:  # never lose a transcript to the post-processing
        log.exception("homophone correction failed; keeping the transcript as heard")
        return transcript
    if not changes:
        return transcript
    log.info("homophones: %s", [c.as_dict() for c in changes])
    return dataclasses.replace(
        transcript,
        text=text,
        heard=transcript.text,
        corrections=tuple(c.as_dict() for c in changes),
    )


def build_corrector(scorer: ContextScorer | None, path: Path, margin: float) -> Corrector | None:
    if scorer is None or not path.exists():
        return None
    return HomophoneCorrector.load(scorer, path, margin).correct
