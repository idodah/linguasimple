"""The hidden definite article after ב/כ/ל in speech (speech_prep.articles).

    uv run python -m linguasimple.evaluation.article_eval --run v1

Data: eval_data/articles/cases.jsonl: an English source, its Hebrew translation, and for each
noun with a ב/כ/ל prefix whether it is spoken with the article (בַּבַּיִת "in the house") or
without it (בְּבַיִת "in a house", and every noun in construct: בְּבֵית הַסֵּפֶר). Many pairs have
the same Hebrew and differ only in the English ("in the house" / "in a house").
split=dev cases were written with the rules; split=test cases afterwards.

A target is correct when the prefix vowel of the spoken word shows the gold reading (patah or
qamats = definite; sheva or hiriq = indefinite); anything else, including malformed nikud such
as בֶּבַּיִת, is wrong. Conditions: the nikud backend alone, the step with Hebrew grammar only (no
source), and with the English source (the app).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import load_analyzer
from linguasimple.orchestrator import build_diacritizer, use_system_tls
from linguasimple.speech_prep.articles import _WORD, model_reading
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer

DATA = Path("eval_data/articles/cases.jsonl")


def reading(spoken: str, target: str) -> str:
    for m in _WORD.finditer(spoken):
        if strip_nikud(m.group()) == target:
            outer = len(target) - len(target.lstrip("וש")) if len(target) > 3 else 0
            r = model_reading(m.group(), outer)
            return {True: "definite", False: "indefinite", None: "unclear"}[r]
    return "missing"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/articles"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    args = p.parse_args(argv)
    use_system_tls()
    config = load_config()
    on = config.speech_prep.hebrew
    off = on.model_copy(update={"hidden_article": False})
    diacritizer = build_diacritizer(config, None, None)  # type: ignore[arg-type]
    analyzer = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
    if analyzer is None:
        raise SystemExit("needs hebrew.morphology: dictabert (--extra morph)")
    conditions = {
        "backend": (SpeechPreparer(off, analyzer, diacritizer), False),
        "grammar (Hebrew only)": (SpeechPreparer(on, analyzer, diacritizer), False),
        "grammar + source (app)": (SpeechPreparer(on, analyzer, diacritizer), True),
    }
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]
    rows: list[dict[str, Any]] = []
    for case in cases:
        for name, (preparer, with_source) in conditions.items():
            source = case["source"] if with_source else ""
            spoken, report = preparer.prepare_text(
                case["display"], Lang.HE, source, Lang.EN if source else None
            )
            for target, gold in case["targets"].items():
                got = reading(spoken, target)
                rows.append(
                    {
                        "id": case["id"], "split": case["split"], "condition": name,
                        "target": target, "gold": gold, "got": got, "correct": got == gold,
                        "spoken": spoken, "articles": report.articles,
                    }
                )  # fmt: skip

    lines = [
        f"# Hidden definite article after ב/כ/ל `{args.run}`",
        "",
        f"{len(cases)} sentences ({args.data.as_posix()}); a target is correct when its prefix "
        "vowel shows the gold reading.",
        "",
        "| Condition | Dev | Test | Malformed or unclear |",
        "| --- | --- | --- | --- |",
    ]
    for name in conditions:
        cells = []
        for split in ("dev", "test"):
            part = [r for r in rows if r["condition"] == name and r["split"] == split]
            ok = sum(r["correct"] for r in part)
            cells.append(f"{ok}/{len(part)} ({ok / len(part):.0%})")
        unclear = sum(r["got"] in ("unclear", "missing") for r in rows if r["condition"] == name)
        lines.append(f"| {name} | {cells[0]} | {cells[1]} | {unclear} |")
    gold_def = [r for r in rows if r["condition"] == "backend"]
    lines += [
        "",
        f"Gold readings: {sum(r['gold'] == 'definite' for r in gold_def)} definite, "
        f"{sum(r['gold'] == 'indefinite' for r in gold_def)} indefinite.",
        "",
        "## Wrong in the app condition",
        "",
    ]
    wrong = [r for r in rows if r["condition"] == "grammar + source (app)" and not r["correct"]]
    lines += [
        f"- {r['split']} {r['id']}: {r['target']} gold {r['gold']}, got {r['got']}: {r['spoken']}"
        for r in wrong
    ] or ["- none"]
    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
