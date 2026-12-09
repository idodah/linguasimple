"""Homograph readings: the nikud backend alone versus the backend plus the homograph dictionary.

    uv run python -m linguasimple.evaluation.homograph_eval --run v1

Data: eval_data/homographs/cases.jsonl. Each case has an English source (empty for Hebrew-only
cases, as in simplification), the Hebrew display text and gold nikud for its homographs, in
order of occurrence. split=dev cases were written together with configs/hebrew/homographs.yaml
(its cue words were chosen while looking at them); split=test cases were written afterwards,
in new wording, and were not used to change the dictionary.

Conditions (each runs speech_prep.hebrew as configured, with the backend's models on this
machine; no API calls unless the backend is llm):
- backend:          the nikud backend only (homographs.enabled = false)
- dictionary_he:    + the dictionary, Hebrew only (grammar and Hebrew context; source dropped)
- dictionary:       + the dictionary with the English source
- *_morph:          the same, with DictaBERT's prefix split and part of speech (hebrew.morphology;
                    dictionary_morph is the app's configuration)

split=morph cases are inflected look-alikes (the infinitive לספר "to tell" vs ל + ספר, מספר
"from a book", stacked prefixes such as כשהספר, מההרים), written before the morphology rules.

A target is correct when its nikud sounds like the gold (speech_prep.g2p.readings_match:
vowels, b/v k/χ p/f, shin/sin). "Broken" counts targets the backend read correctly and the
dictionary changed to a wrong reading.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import load_analyzer
from linguasimple.orchestrator import build_diacritizer, build_homographs
from linguasimple.speech_prep.g2p import readings_match
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer

DATA = Path("eval_data/homographs/cases.jsonl")
CONDITIONS = ("backend", "dictionary_he", "dictionary", "dictionary_he_morph", "dictionary_morph")
_WORD = re.compile("[א-ת][א-ת֑-ֽֿ-ׇ]*")


def target_words(text: str, targets: list[list[str]]) -> list[str]:
    """The spoken form of each target, matched in order of occurrence."""
    words = _WORD.findall(text)
    out = []
    for surface, _ in targets:
        i = next((i for i, w in enumerate(words) if strip_nikud(w) == surface), None)
        out.append(words.pop(i) if i is not None else surface)
    return out


def score(rows: list[dict[str, Any]], condition: str, split: str | None) -> dict[str, Any]:
    picked = [r for r in rows if split is None or r["split"] == split]
    targets = [t for r in picked for t in r["conditions"][condition]["targets"]]
    return {"correct": sum(t["correct"] for t in targets), "n": len(targets)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/homographs"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    args = p.parse_args(argv)

    from linguasimple.orchestrator import use_system_tls

    use_system_tls()
    config = load_config()
    settings = config.speech_prep.hebrew
    diacritizer = build_diacritizer(config, None, None)  # type: ignore[arg-type]
    resolver = build_homographs(config)
    if resolver is None:
        raise SystemExit("speech_prep.hebrew.homographs.enabled is false")
    analyzer = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
    if analyzer is None:
        raise SystemExit("the *_morph conditions need hebrew.morphology: dictabert (--extra morph)")
    rules = SpeechPreparer(settings, None, diacritizer, homographs=resolver)
    morph = SpeechPreparer(settings, analyzer, diacritizer, homographs=resolver)
    preparers = {
        "backend": SpeechPreparer(settings, None, diacritizer),
        "dictionary_he": rules,
        "dictionary": rules,
        "dictionary_he_morph": morph,
        "dictionary_morph": morph,
    }
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]

    rows: list[dict[str, Any]] = []
    for case in cases:
        row: dict[str, Any] = {**case, "conditions": {}}
        for name, preparer in preparers.items():
            source = case["source"] if name.startswith("dictionary") and "_he" not in name else ""
            start = time.perf_counter()
            text, report = preparer.prepare_text(
                case["display"], Lang.HE, source, Lang.EN if source else None
            )
            spoken = target_words(text, case["targets"])
            row["conditions"][name] = {
                "speech_text": text,
                "seconds": round(time.perf_counter() - start, 3),
                "homographs": report.homographs,
                "targets": [
                    {"word": s, "gold": g, "spoken": w, "correct": readings_match(w, g)}
                    for (s, g), w in zip(case["targets"], spoken, strict=True)
                ],
            }
        rows.append(row)

    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text(summary(rows, args, config), encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))
    return 0


def summary(rows: list[dict[str, Any]], args: argparse.Namespace, config: Any) -> str:
    settings = config.speech_prep.hebrew
    splits = sorted({r["split"] for r in rows})
    lines = [
        f"# Homograph readings `{args.run}`",
        "",
        f"- {len(rows)} sentences ({args.data.as_posix()}): "
        + ", ".join(f"{sum(r['split'] == s for r in rows)} {s}" for s in splits)
        + f"; {sum(not r['source'] for r in rows)} without an English source",
        f"- backend `{settings.backend}` ({settings.diacritization} nikud), dictionary "
        f"`{settings.homographs.lexicon}`",
        "- dev cases were written with the dictionary; test cases afterwards, not used to tune it",
        "",
        "| condition | " + " | ".join(splits) + " | all | broken by the dictionary |",
        "| --- | " + " | ".join("---" for _ in splits) + " | --- | --- |",
    ]
    for c in CONDITIONS:
        cells = []
        for split in [*splits, None]:
            s = score(rows, c, split)
            cells.append(f"{s['correct']}/{s['n']} ({s['correct'] / s['n']:.0%})")
        broken = sum(
            b["correct"] and not t["correct"]
            for r in rows
            for b, t in zip(
                r["conditions"]["backend"]["targets"], r["conditions"][c]["targets"], strict=True
            )
        )
        lines.append(f"| {c} | " + " | ".join(cells) + f" | {broken} |")

    evidence: Counter[str] = Counter()
    for r in rows:
        for d in r["conditions"]["dictionary_morph"]["homographs"]:
            if d["changed"]:
                evidence[d["evidence"].split(":")[0]] += 1
    lines += [
        "",
        "Changes the dictionary made (dictionary_morph, the app), by evidence: "
        + (", ".join(f"{k} {v}" for k, v in evidence.most_common()) or "none"),
        "",
        "## Wrong readings",
        "",
        "| case | split | condition | word | spoken | gold |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        for c in CONDITIONS:
            for t in r["conditions"][c]["targets"]:
                if not t["correct"]:
                    lines.append(
                        f"| {r['id']} | {r['split']} | {c} | {t['word']} | {t['spoken']} | "
                        f"{t['gold']} |"
                    )
    lines += ["", "## Dictionary decisions (dictionary_morph, the app)", ""]
    for r in rows:
        for d in r["conditions"]["dictionary_morph"]["homographs"]:
            mark = "changed" if d["changed"] else "kept"
            lines.append(
                f"- {r['id']}: {d['word']} → {d['reading']} ({d['sense']}; {d['evidence']}; {mark})"
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
