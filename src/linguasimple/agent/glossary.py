"""Glossary retrieval for the explain-term tool.

Deterministic lookup over a small curated glossary: exact term match first, then match after
removing Hebrew one-letter prefixes (הנוגדי -> נוגדי), then substring match. A vector index
is unnecessary at this size; every result carries its entry id and the glossary's source.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from linguasimple.core.types import Lang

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
            overlaps = (key in query or query in key) and len(min(key, query, key=len)) >= 3
            if overlaps and entry not in hits:
                hits.append(entry)
        return hits[:limit]

    def lookup_text(self, term: str, language: Lang) -> str:
        """Tool output for the model: definitions with entry ids, or an explicit miss."""
        hits = self.lookup(term)
        if not hits:
            return f'No glossary entry for "{term}".'
        lines = [f"[{e.id}] ({e.domain}) {e.definitions[language.value]}" for e in hits]
        return "\n".join(lines)
