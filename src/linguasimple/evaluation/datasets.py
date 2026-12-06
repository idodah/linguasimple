"""Evaluation audio: FLEURS test subsets (CC-BY-4.0) and your own recordings.

FLEURS is downloaded once from the Hugging Face Hub at a pinned revision. Only the selected
utterances are extracted from the test archive into the cache directory.
"""

from __future__ import annotations

import csv
import random
import tarfile
from dataclasses import dataclass, field
from pathlib import Path

from linguasimple.core.types import Lang

FLEURS_REPO = "google/fleurs"
FLEURS_REVISION = "70bb2e84b976b7e960aa89f1c648e09c59f894dd"
FLEURS_CONFIG = {Lang.HE: "he_il", Lang.EN: "en_us"}


@dataclass(frozen=True)
class Utterance:
    id: str
    audio: Path
    reference: str
    language: Lang
    dataset: str
    tags: tuple[str, ...] = field(default=())


def unquote_csv(cell: str) -> str:
    """FLEURS quotes cells that contain quotes, CSV style: '"ארה""ב"' -> 'ארה"ב'. The file
    must be read with QUOTE_NONE (some cells hold unbalanced quotes), so undo it here."""
    if len(cell) >= 2 and cell[0] == cell[-1] == '"':
        return cell[1:-1].replace('""', '"')
    return cell


def fleurs(language: Lang, n: int, cache_dir: Path, seed: int = 13) -> list[Utterance]:
    """n test utterances, a seeded sample without repeated sentences (FLEURS reads each
    sentence by several speakers; keeping one reading avoids counting a sentence twice)."""
    from huggingface_hub import hf_hub_download

    config = FLEURS_CONFIG[language]
    tsv = hf_hub_download(
        FLEURS_REPO, f"data/{config}/test.tsv", repo_type="dataset", revision=FLEURS_REVISION
    )
    rows = []
    with open(tsv, encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            # id, file name, raw transcription, normalized transcription, ...
            rows.append((row[0], row[1], unquote_csv(row[2])))
    seen: set[str] = set()
    unique = []
    for sentence_id, file_name, raw in sorted(rows):
        if sentence_id not in seen:
            seen.add(sentence_id)
            unique.append((sentence_id, file_name, raw))
    chosen = random.Random(seed).sample(unique, min(n, len(unique)))

    out_dir = cache_dir / "fleurs" / config
    out_dir.mkdir(parents=True, exist_ok=True)
    missing = {fn for _, fn, _ in chosen if not (out_dir / fn).exists()}
    if missing:
        archive = hf_hub_download(
            FLEURS_REPO,
            f"data/{config}/audio/test.tar.gz",
            repo_type="dataset",
            revision=FLEURS_REVISION,
        )
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                name = Path(member.name).name
                if member.isfile() and name in missing:
                    source = tar.extractfile(member)
                    if source is not None:
                        (out_dir / name).write_bytes(source.read())
    return [
        Utterance(f"fleurs-{config}-{sid}", out_dir / fn, raw, language, "fleurs")
        for sid, fn, raw in chosen
    ]


@dataclass(frozen=True)
class ParallelSentence:
    id: str
    en: str
    he: str

    def text(self, lang: Lang) -> str:
        return self.en if lang is Lang.EN else self.he


def fleurs_parallel(n: int, seed: int = 13, min_words: int = 18) -> list[ParallelSentence]:
    """n English-Hebrew sentence pairs from the FLEURS test transcripts (FLoRes-based, so the
    same sentence id is a human translation in both languages). Only longer sentences
    (>= min_words English words) are kept: short ones leave little to simplify."""
    from huggingface_hub import hf_hub_download

    texts: dict[Lang, dict[str, str]] = {}
    for lang, config in FLEURS_CONFIG.items():
        tsv = hf_hub_download(
            FLEURS_REPO, f"data/{config}/test.tsv", repo_type="dataset", revision=FLEURS_REVISION
        )
        with open(tsv, encoding="utf-8") as f:
            rows = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            texts[lang] = {}
            for row in rows:
                texts[lang].setdefault(row[0], unquote_csv(row[2]))
    shared = sorted(set(texts[Lang.EN]) & set(texts[Lang.HE]), key=int)
    long = [i for i in shared if len(texts[Lang.EN][i].split()) >= min_words]
    chosen = sorted(random.Random(seed).sample(long, min(n, len(long))), key=int)
    return [ParallelSentence(f"fleurs-{i}", texts[Lang.EN][i], texts[Lang.HE][i]) for i in chosen]


def own_recordings(folder: Path) -> list[Utterance]:
    """Your recordings: audio files plus references.tsv with columns file, language, text, tags.
    tags is a comma-separated list such as numbers,names,codeswitch."""
    out = []
    with open(folder / "references.tsv", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            tags = tuple(t.strip() for t in (row.get("tags") or "").split(",") if t.strip())
            out.append(
                Utterance(
                    id=f"own-{Path(row['file']).stem}",
                    audio=folder / row["file"],
                    reference=row["text"],
                    language=Lang(row["language"]),
                    dataset="own",
                    tags=tags,
                )
            )
    return out
