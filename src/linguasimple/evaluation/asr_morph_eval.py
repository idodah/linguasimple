"""Hebrew ASR errors and morphology: how much of WER is prefixes and spelling, not wrong words.

    uv run python -m linguasimple.evaluation.asr_morph_eval --run results/asr/fleurs-n100-merged

Rescores the saved Hebrew transcripts of an ASR run (utterances.jsonl); no audio, no API calls.
Writes morphology.md and morphology.json into the run directory. Per system and noise level:

- WER:             as in the run's summary (asr_metrics.word_errors)
- morpheme ER:     the same, after DictaBERT splits each word into its prefixes and the rest
                   (וּבַבַּיִת -> ו ב בית), so a missed prefix costs one unit, not the whole word.
                   Reference and hypothesis are segmented the same way.
- spelling-tolerant WER: words that differ only in ו/י after the first letter count as correct
                   (plene / defective spelling: גליונות = גיליונות). A lenient upper bound: ו/י
                   can also be a real difference (אותו / את).
- word errors by kind: substitutions split into prefix only, ו/י spelling, prefix + spelling,
                   inflection (same stem, another ending) and other words; plus deletions and
                   insertions (asr_metrics.substitution_kind).

Needs the `morph` extra (DictaBERT) for the morpheme error rate.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.evaluation.asr_metrics import (
    ErrorCounts,
    align,
    morpheme_errors,
    spelling_tolerant_errors,
    split_prefix_letters,
    substitution_kind,
    word_errors,
    words,
)
from linguasimple.hebrew.morphology import MorphAnalyzer, load_analyzer

KINDS = ("prefix", "spelling", "prefix+spelling", "inflection", "other", "deleted", "inserted")


def units(text_words: list[str], analyzer: MorphAnalyzer) -> list[str]:
    """Words with DictaBERT's prefix segments split off."""
    if not text_words:
        return []
    out: list[str] = []
    for token in analyzer.analyze(" ".join(text_words)).tokens:
        segs = token.segments
        if len(segs) > 1 and "".join(segs) == token.text:
            for prefix in segs[:-1]:
                out += split_prefix_letters(prefix)
            out.append(segs[-1])
        else:
            out.append(token.text)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--run", type=Path, required=True, help="an ASR run directory")
    args = p.parse_args(argv)

    from linguasimple.orchestrator import use_system_tls

    use_system_tls()
    config = load_config()
    analyzer = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
    if analyzer is None:
        raise SystemExit("needs hebrew.morphology: dictabert and `uv sync --extra morph`")

    groups: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "n": 0,
            "wer": ErrorCounts(0, 0),
            "mer": ErrorCounts(0, 0),
            "lenient": ErrorCounts(0, 0),
            "kinds": Counter(),
            "examples": defaultdict(list),
        }
    )
    with open(args.run / "utterances.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    for row in rows:
        if row["language"] != "he":
            continue
        g = groups[(row["dataset"], row["system"], str(row["snr"]))]
        ref, hyp = row["reference"], row["hypothesis"] or ""
        ref_words, hyp_words = words(ref), words(hyp)
        g["n"] += 1
        g["wer"] += word_errors(ref, hyp)
        g["lenient"] += spelling_tolerant_errors(ref, hyp)
        g["mer"] += morpheme_errors(units(ref_words, analyzer), units(hyp_words, analyzer))
        for op, r, h in align(ref_words, hyp_words):
            if op == "=":
                continue
            kind = {"D": "deleted", "I": "inserted"}.get(op) or substitution_kind(r, h)
            g["kinds"][kind] += 1
            if op == "S" and len(g["examples"][kind]) < 4:
                g["examples"][kind].append(f"{r} → {h}")

    lines = [
        f"# Hebrew ASR errors and morphology `{args.run.name}`",
        "",
        f"Rescored from `{(args.run / 'utterances.jsonl').as_posix()}` "
        "(linguasimple.evaluation.asr_morph_eval). Morpheme ER splits prefixes with DictaBERT "
        f"`{config.hebrew.dictabert_revision[:7]}`; spelling-tolerant WER is a lenient upper "
        "bound.",
        "",
        "| Dataset | Noise (SNR dB) | System | n | WER | Morpheme ER | Spelling-tolerant WER |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    summary: dict[str, Any] = {}
    for (dataset, system, snr), g in sorted(groups.items()):
        lines.append(
            f"| {dataset} | {snr} | {system} | {g['n']} | {g['wer'].rate:.1%} | "
            f"{g['mer'].rate:.1%} | {g['lenient'].rate:.1%} |"
        )
        summary[f"{dataset}/{system}/{snr}"] = {
            "n": g["n"],
            "wer": round(g["wer"].rate, 4),
            "morpheme_er": round(g["mer"].rate, 4),
            "spelling_tolerant_wer": round(g["lenient"].rate, 4),
            "word_errors": dict(g["kinds"]),
        }
    lines += [
        "",
        "Word errors by kind (share of all word errors):",
        "",
        "| Dataset | Noise | System | " + " | ".join(KINDS) + " |",
        "| --- | --- | --- | " + " | ".join("---" for _ in KINDS) + " |",
    ]
    for (dataset, system, snr), g in sorted(groups.items()):
        total = sum(g["kinds"].values()) or 1
        cells = [f"{g['kinds'][k]} ({g['kinds'][k] / total:.0%})" for k in KINDS]
        lines.append(f"| {dataset} | {snr} | {system} | " + " | ".join(cells) + " |")
    lines += ["", "Examples (clean audio):", ""]
    for (_, system, snr), g in sorted(groups.items()):
        if snr != "clean":
            continue
        for kind in KINDS[:5]:
            if g["examples"][kind]:
                lines.append(f"- {system}, {kind}: " + ", ".join(g["examples"][kind]))
    (args.run / "morphology.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (args.run / "morphology.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
