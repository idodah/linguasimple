"""Lexical stress of words that differ only in stress (speech_prep.stress).

    uv run python -m linguasimple.evaluation.stress_eval --run v1

Data: eval_data/stress/cases.jsonl: a Hebrew sentence, its English source, one target word and
the gold stress (1 = last syllable, 2 = the one before). kind: hollow (feminine singular of a
hollow verb: בָּאָה "she came" BA-a / "she is coming" ba-A), pos (מָנָה verb / noun), control
(the same letters as another word, or an unlisted pair, which the step must leave to the model).
split=dev cases were written with the rules; split=test cases afterwards.

Conditions: RenikudPlus's stress alone; the step with Hebrew evidence only (part of speech, time
words, a coordinated verb); with the English source too (the app). Then the full speech
preparation with stress_marks = targeted: is U+05AB on the gold syllable of the spoken word?
"""

from __future__ import annotations

import argparse
import json
import time
import unicodedata
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import load_analyzer
from linguasimple.orchestrator import build_diacritizer, use_system_tls
from linguasimple.speech_prep.g2p import STRESS_NIKUD
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer
from linguasimple.speech_prep.stress import _WORD, StressLexicon, mark_stress, model_stress

DATA = Path("eval_data/stress/cases.jsonl")
CONDITIONS = ("RenikudPlus", "Hebrew evidence", "Hebrew + English source (app)")


def marked_stress(word: str) -> int | None:
    """Stress from the end of a vocalized word by its U+05AB, or None if it has none."""
    if STRESS_NIKUD not in word:
        return None
    for stress in (1, 2, 3):
        if mark_stress(word, stress) == unicodedata.normalize("NFC", word):
            return stress
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/stress"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    args = p.parse_args(argv)
    use_system_tls()
    config = load_config()
    settings = config.speech_prep.hebrew
    if settings.backend not in ("renikud", "dicta_renikud"):
        raise SystemExit("needs speech_prep.hebrew.backend renikud or dicta_renikud")
    targeted = settings.model_copy(
        update={"renikud": settings.renikud.model_copy(update={"stress_marks": "targeted"})}
    )
    diacritizer = build_diacritizer(config, None, None)  # type: ignore[arg-type]
    g2p = diacritizer.g2p  # type: ignore[union-attr]
    analyzer = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
    if analyzer is None:
        raise SystemExit("needs hebrew.morphology: dictabert (--extra morph)")
    lexicon = StressLexicon.load(config.path(settings.stress.lexicon))
    preparer = SpeechPreparer(targeted, analyzer, diacritizer, stress=lexicon, g2p=g2p)

    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]
    rows: list[dict[str, Any]] = []
    for case in cases:
        text = case["text"]
        index = next(i for i, m in enumerate(_WORD.finditer(text)) if m.group() == case["word"])
        model = model_stress(g2p, text)
        analysis = analyzer.analyze(text)
        hebrew = lexicon.decide(text, analysis, model)
        app = lexicon.decide(text, analysis, model, case["source"], Lang.EN)
        got = {
            CONDITIONS[0]: (model.get(index), "model"),
            CONDITIONS[1]: (hebrew[index].stress, hebrew[index].evidence)
            if index in hebrew
            else (model.get(index), "model"),
            CONDITIONS[2]: (app[index].stress, app[index].evidence)
            if index in app
            else (model.get(index), "model"),
        }
        spoken, _ = preparer.prepare_text(text, Lang.HE, case["source"], Lang.EN)
        words = [m.group() for m in _WORD.finditer(spoken)]
        spoken_word = next((w for w in words if strip_nikud(w) == case["word"]), "")
        mark = marked_stress(spoken_word)
        rows.append(
            {
                **case,
                "got": {k: v[0] for k, v in got.items()},
                "evidence": {k: v[1] for k, v in got.items()},
                "spoken": spoken,
                "spoken_word": spoken_word,
                "mark": mark,
            }
        )

    def score(rows_: list[dict[str, Any]], cond: str) -> str:
        ok = sum(r["got"][cond] == r["gold"] for r in rows_)
        return f"{ok}/{len(rows_)}"

    lines = [
        f"# Lexical stress of stress pairs `{args.run}`",
        "",
        f"{len(cases)} sentences ({args.data.as_posix()}); one target word each, correct when "
        "the stressed syllable is the gold one.",
        "",
        "| Condition | Dev hollow verbs | Dev מנה | Dev controls | Test hollow verbs "
        "| Test מנה | Test controls |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    groups = [
        [r for r in rows if r["split"] == s and r["kind"] == k]
        for s in ("dev", "test")
        for k in ("hollow", "pos", "control")
    ]
    for cond in CONDITIONS:
        lines.append(f"| {cond} | " + " | ".join(score(g, cond) for g in groups) + " |")
    app = CONDITIONS[2]
    evidence: dict[str, int] = {}
    for r in rows:
        kind = r["evidence"][app].split(":")[0]
        evidence[kind] = evidence.get(kind, 0) + 1
    marked_ok = sum(r["mark"] == r["gold"] for r in rows if r["evidence"][app] != "model")
    decided = sum(r["evidence"][app] != "model" for r in rows)
    stray = sum(r["mark"] is not None for r in rows if r["evidence"][app] == "model")
    lines += [
        "",
        "Evidence used in the app condition: "
        + ", ".join(f"{k} {v}" for k, v in sorted(evidence.items()))
        + ".",
        "",
        f"Speech text with stress_marks = targeted: the mark is on the gold syllable in "
        f"{marked_ok}/{decided} decided words; {stray} undecided words carry a mark.",
        "",
        "## Wrong in the app condition",
        "",
    ]
    wrong = [r for r in rows if r["got"][app] != r["gold"]]
    lines += [
        f"- {r['split']} {r['id']}: {r['word']} gold {r['gold']}, got {r['got'][app]} "
        f"({r['evidence'][app]}): {r['text']}"
        for r in wrong
    ] or ["- none"]
    lines += ["", "## RenikudPlus wrong, fixed by the step", ""]
    fixed = [r for r in rows if r["got"][CONDITIONS[0]] != r["gold"] and r["got"][app] == r["gold"]]
    lines += [f"- {r['id']}: {r['spoken_word']} ({r['evidence'][app]})" for r in fixed] or [
        "- none"
    ]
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
