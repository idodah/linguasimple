"""DictaBERT agreement check: detection on planted errors, plus the flags it raised on real
CLTS outputs (for manual review).

    uv run python -m linguasimple.evaluation.morph_eval --clts-run results/clts/<run>

Data: eval_data/morphology/agreement.tsv (correct sentences and sentences with one planted
subject-verb or noun-adjective error). Runs locally on CPU; no API calls.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.hebrew.morphology import DictaBertAnalyzer, agreement_errors

DATA = Path("eval_data/morphology/agreement.tsv")


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    tp = sum(r["label"] != "ok" and r["flagged"] for r in rows)
    fn = sum(r["label"] != "ok" and not r["flagged"] for r in rows)
    fp = sum(r["label"] == "ok" and r["flagged"] for r in rows)
    tn = sum(r["label"] == "ok" and not r["flagged"] for r in rows)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    by_relation = {}
    for relation in ("subject-verb", "noun-adjective"):
        group = [r for r in rows if r["label"] == relation]
        by_relation[relation] = {
            "detected": sum(r["flagged"] for r in group),
            "right_relation": sum(relation in r["relations"] for r in group),
            "n": len(group),
        }
    return {
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "by_relation": by_relation,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--clts-run", type=Path, help="also list flags on this CLTS run's outputs")
    p.add_argument("--out", type=Path, default=Path("results/morphology"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    args = p.parse_args(argv)

    from linguasimple.orchestrator import use_system_tls

    use_system_tls()
    config = load_config()
    analyzer = DictaBertAnalyzer(config.hebrew.dictabert_revision)
    with open(args.data, encoding="utf-8") as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    rows = []
    for case in cases:
        errors = agreement_errors(analyzer.analyze(case["sentence"]))
        rows.append(
            {
                **case,
                "flagged": bool(errors),
                "relations": sorted({e.relation for e in errors}),
                "messages": [e.message() for e in errors],
            }
        )
    summary = score(rows)

    lines = [
        f"# Hebrew agreement check `{args.run}`",
        "",
        f"- {len(rows)} sentences ({args.data.as_posix()}): "
        f"{sum(r['label'] == 'ok' for r in rows)} correct, "
        f"{sum(r['label'] != 'ok' for r in rows)} with one planted error",
        f"- DictaBERT-joint `{config.hebrew.dictabert_revision[:7]}`, sentence-level detection",
        "",
        "| Precision | Recall | F1 | False alarms on correct sentences |",
        "| --- | --- | --- | --- |",
        f"| {summary['precision']:.0%} | {summary['recall']:.0%} | {summary['f1']:.2f} | "
        f"{summary['fp']}/{summary['fp'] + summary['tn']} |",
        "",
        "| Planted error | Detected | With the right relation |",
        "| --- | --- | --- |",
    ]
    for relation, r in summary["by_relation"].items():
        lines.append(f"| {relation} | {r['detected']}/{r['n']} | {r['right_relation']}/{r['n']} |")
    lines += ["", "Misses and false alarms:", ""]
    for r in rows:
        wrong = (r["label"] == "ok") == r["flagged"]
        if wrong:
            kind = "false alarm" if r["label"] == "ok" else f"missed {r['label']}"
            detail = "; ".join(r["messages"]) or (r["note"] or "")
            lines.append(f"- {r['id']} ({kind}): {r['sentence']} {detail}")

    if args.clts_run:
        flagged, n_he = [], 0
        with open(args.clts_run / "items.jsonl", encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                if not item["direction"].endswith("-he") or not item["raw_text"].strip():
                    continue
                n_he += 1
                if errors := agreement_errors(analyzer.analyze(item["raw_text"])):
                    flagged.append((item, [e.message() for e in errors]))
        lines += [
            "",
            f"## Flags on real outputs (`{args.clts_run.as_posix()}`, en-he raw outputs)",
            "",
            f"{len(flagged)} of {n_he} Hebrew outputs flagged by the current checker. "
            "Review each: is it a real error?",
            "",
        ]
        for item, messages in flagged:
            lines.append(f"- `{item['sentence']}` `{item['strategy']}`: {item['raw_text']}")
            lines += [f"  - {m}" for m in messages]

    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "rows.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
