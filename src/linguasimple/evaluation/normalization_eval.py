"""Hebrew text normalization for speech: numbers, dates, times and abbreviations to words.

    uv run python -m linguasimple.evaluation.normalization_eval --run v1

Data: eval_data/normalization/cases.jsonl: answer sentences with the words a Hebrew speaker
would say (`spoken`), by category: number gender, 1 after its noun, definite counted nouns,
ranges, decimals and fractions, money, ordinals, dates and times, phone numbers, labels,
negatives, large numbers, abbreviations. split=dev cases guided the rules; split=test cases
were written at the same time, before any rule change, and were not used to change them.

A sentence is correct when speech_prep.speech_text gives exactly the gold words (nikud,
punctuation and hyphens ignored), after the app's meaning check (speech_prep.checks: if it
fails, the text is read as written). Conditions: the rules alone, and the rules with DictaBERT's
parse for number gender (the app's default when the `morph` extra is installed).
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.core.types import Lang
from linguasimple.evaluation.asr_metrics import edit_distance
from linguasimple.hebrew.morphology import MorphAnalyzer, load_analyzer
from linguasimple.speech_prep.checks import normalization_issues
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.prepare import normalize_for_speech, speech_text

DATA = Path("eval_data/normalization/cases.jsonl")
_PUNCT = re.compile(r"[.,:;!?()\"'״׳\-־–]")


def comparable(text: str) -> list[str]:
    """Words for comparison: no nikud, punctuation or hyphens."""
    return _PUNCT.sub(" ", strip_nikud(text)).split()


def score(cases: list[dict[str, Any]], analyzer: MorphAnalyzer | None) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        spoken = speech_text(case["display"], Lang.HE, analyzer)
        issues = normalization_issues(case["display"], spoken)
        if issues:  # as in the app: the meaning check failed, so the text is read as written
            spoken = normalize_for_speech(case["display"])
        hyp, ref = comparable(spoken), comparable(case["spoken"])
        rows.append(
            {
                **case,
                "output": spoken,
                "correct": hyp == ref,
                "check_failed": issues,
                "word_errors": edit_distance(ref, hyp),
                "words": len(ref),
            }
        )
    return rows


def _pct(rows: list[dict[str, Any]]) -> str:
    ok = sum(r["correct"] for r in rows)
    return f"{ok}/{len(rows)} ({ok / len(rows):.0%})" if rows else "-"


def _wer(rows: list[dict[str, Any]]) -> str:
    words = sum(r["words"] for r in rows)
    return f"{sum(r['word_errors'] for r in rows) / words:.1%}" if words else "-"


def summary(results: dict[str, list[dict[str, Any]]], run: str, data: Path) -> str:
    conditions = list(results)
    first = results[conditions[0]]
    splits = sorted({r["split"] for r in first})
    lines = [
        f"# Hebrew text normalization `{run}`",
        "",
        f"{len(first)} sentences ({data.as_posix()}). Correct = the exact gold words "
        "(nikud, punctuation and hyphens ignored); WER against the gold words.",
        "",
        "| Condition | " + " | ".join(f"{s} correct | {s} WER" for s in splits) + " |",
        "| --- | " + " | ".join("--- | ---" for _ in splits) + " |",
    ]
    for name, rows in results.items():
        cells = []
        for s in splits:
            part = [r for r in rows if r["split"] == s]
            cells += [_pct(part), _wer(part)]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")

    lines += ["", "## By category (dev + test)", ""]
    lines += ["| Category | " + " | ".join(conditions) + " |"]
    lines += ["| --- | " + " | ".join("---" for _ in conditions) + " |"]
    categories: dict[str, None] = dict.fromkeys(r["category"] for r in first)
    for cat in categories:
        cells = [_pct([r for r in results[c] if r["category"] == cat]) for c in conditions]
        lines.append(f"| {cat} | " + " | ".join(cells) + " |")

    lines += ["", "## Wrong", ""]
    wrong: dict[str, list[str]] = defaultdict(list)
    for name, rows in results.items():
        for r in rows:
            if not r["correct"]:
                wrong[r["id"]].append(name)
    by_id = {r["id"]: r for r in results[conditions[-1]]}
    outputs = {c: {r["id"]: r["output"] for r in results[c]} for c in conditions}
    for case_id, names in wrong.items():
        r = by_id[case_id]
        lines.append(f"- **{case_id}** ({r['split']}; wrong in {', '.join(names)}): {r['display']}")
        lines.append(f"  - gold: {r['spoken']}")
        for c in names:
            lines.append(f"  - {c}: {outputs[c][case_id]}")
    if not wrong:
        lines.append("- none")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/normalization"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--no-dictabert", action="store_true", help="rules only")
    args = p.parse_args(argv)
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]

    results = {"rules": score(cases, None)}
    if not args.no_dictabert:
        config = load_config()
        analyzer = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
        if analyzer is not None:
            results["rules + DictaBERT"] = score(cases, analyzer)

    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for name, rows in results.items():
            for r in rows:
                f.write(json.dumps({"condition": name, **r}, ensure_ascii=False) + "\n")
    text = summary(results, args.run, args.data)
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
