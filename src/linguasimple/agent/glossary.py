"""Glossary retrieval for the explain-term tool.

Deterministic lookup over a small curated glossary, in order:
1. the exact term, then the term without Hebrew one-letter prefixes (הנוגדי -> נוגדי)
2. an inflected form (hebrew.inflection): prefixes, plural, feminine and construct endings and
   ו/י spelling variants are undone word by word, so "לתופעות הלוואי" finds "תופעת לוואי" and
   "ביופסיות" finds "ביופסיה"; English plurals likewise ("biopsies")
3. whole-word containment: the query's words appear in a term in order, or the reverse
   ("blood thinner medication"), or a run of the query's words is an inflected form of a term
   ("הפניות לרופא"). Not raw substrings: "דלק" (fuel) is not "דלקת".
A vector index is unnecessary at this size; every result carries its entry id and the
glossary's source.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from linguasimple.core.types import Lang
from linguasimple.hebrew.inflection import phrase_matches

_HE_PREFIXES = "ובכלמהש"


@dataclass(frozen=True)
class GlossaryEntry:
    id: str
    domain: str
    terms: tuple[str, ...]
    definitions: dict[str, str]


def _norm(term: str) -> str:
    return " ".join(term.lower().replace("״", '"').replace("־", " ").replace("-", " ").split())


def _without_prefixes(term: str) -> list[str]:
    variants = [term]
    while len(term) > 3 and term[0] in _HE_PREFIXES:
        term = term[1:]
        variants.append(term)
    return variants


def _contains_words(text: str, part: str) -> bool:
    return f" {part} " in f" {text} "


def _contains_term(query: str, term: str) -> bool:
    """Some run of the query's words is an inflected form of the term ("הפניות לרופא")."""
    words, n = query.split(), len(term.split())
    return any(phrase_matches(" ".join(words[i : i + n]), term) for i in range(len(words) - n + 1))


class Glossary:
    def __init__(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        self.source: str = data["source"]
        self.entries = [
            GlossaryEntry(
                id=e["id"],
                domain=e["domain"],
                terms=tuple(e["terms"]),
                definitions={"en": e["en"], "he": e["he"]},
            )
            for e in data["entries"]
        ]
        self._index: dict[str, GlossaryEntry] = {_norm(t): e for e in self.entries for t in e.terms}

    def lookup(self, term: str, limit: int = 3) -> list[GlossaryEntry]:
        query = _norm(term)
        for variant in _without_prefixes(query):
            if variant in self._index:
                return [self._index[variant]]
        hits: list[GlossaryEntry] = []
        for key, entry in self._index.items():
            if entry not in hits and phrase_matches(query, key):
                hits.append(entry)
        if hits:
            return hits[:limit]
        for key, entry in self._index.items():
            shorter, longer = sorted((key, query), key=len)
            overlaps = _contains_words(longer, shorter) and len(shorter) >= 3
            if entry not in hits and (overlaps or _contains_term(query, key)):
                hits.append(entry)
        return hits[:limit]

    def lookup_text(self, term: str, language: Lang) -> str:
        """Tool output for the model: definitions with entry ids, or an explicit miss."""
        hits = self.lookup(term)
        if not hits:
            return f'No glossary entry for "{term}".'
        lines = [f"[{e.id}] ({e.domain}) {e.definitions[language.value]}" for e in hits]
        return "\n".join(lines)
