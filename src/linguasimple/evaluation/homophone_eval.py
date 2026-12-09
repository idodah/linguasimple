"""Hebrew homophones in speech transcripts (hebrew.homophones).

    uv run python -m linguasimple.evaluation.homophone_eval --run v1

1. Sentences: eval_data/homophones/cases.jsonl pairs a correct sentence (`written`) with the
   same sentence as a recognizer might write it (`heard`): a real word that is wrong in context
   (אם for עם, לו for לא, האור for העור) or a non-word (וקדומה, נחון). A case is fixed when the
   corrector turns `heard` into `written` exactly; the `written` sentences are controls, where
   any change is a false correction. The margin is chosen on split=dev, and split=test is scored
   with it once.
2. Real transcripts: the saved FLEURS Hebrew transcripts of three recognizers (results/asr/
   <run>/utterances.jsonl, clean and noisy audio) are corrected, and WER is compared before and
   after with the same scoring as the ASR evaluation.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from linguasimple.core.settings import find_project_root, load_config
from linguasimple.evaluation.asr_metrics import word_errors, words
from linguasimple.hebrew.homophones import HomophoneCorrector
from linguasimple.hebrew.morphology import DictaBertAnalyzer

DATA = Path("eval_data/homophones/cases.jsonl")
ASR_RUN = Path("results/asr/fleurs-n100-merged")
MARGINS = (0.0, 2.0, 4.0, 6.0, 8.0, 10.0)


def propose(corrector: HomophoneCorrector, cases: list[dict[str, Any]]) -> list[dict]:
    """Proposals (any gain) for each case's heard and written sentence, scored once."""
    return [
        {
            **case,
            "heard_proposals": corrector.proposals(case["heard"]),
            "written_proposals": corrector.proposals(case["written"]),
        }
        for case in cases
    ]


def score_cases(proposed: list[dict], margin: float) -> list[dict]:
    rows = []
    for case in proposed:
        fixed, changes = HomophoneCorrector.apply(case["heard"], case["heard_proposals"], margin)
        control, false = HomophoneCorrector.apply(
            case["written"], case["written_proposals"], margin
        )
        rows.append(
            {
                **{k: v for k, v in case.items() if not k.endswith("_proposals")},
                "corrected": fixed,
                "fixed": fixed == case["written"],
                "changes": [c.as_dict() for c in changes],
                "false_changes": [c.as_dict() for c in false],
                "control_output": control,
            }
        )
    return rows


def _rate(n: int, d: int) -> str:
    return f"{n}/{d} ({n / d:.0%})" if d else "-"


def case_table(rows_by_margin: dict[float, list[dict]], split: str) -> list[str]:
    lines = [
        "| Margin | Real words fixed | Non-words fixed | Controls changed |",
        "| --- | --- | --- | --- |",
    ]
    for margin, rows in rows_by_margin.items():
        part = [r for r in rows if r["split"] == split]
        real = [r for r in part if r["kind"] == "real"]
        non = [r for r in part if r["kind"] == "nonword"]
        lines.append(
            f"| {margin:g} | {_rate(sum(r['fixed'] for r in real), len(real))} | "
            f"{_rate(sum(r['fixed'] for r in non), len(non))} | "
            f"{_rate(sum(bool(r['false_changes']) for r in part), len(part))} |"
        )
    return lines


def fleurs(
    corrector: HomophoneCorrector, run: Path, margin: float
) -> tuple[list[str], list[dict], list[float]]:
    seen: set[tuple[str, str, str]] = set()
    seconds: list[float] = []
    totals: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    rows = []
    for line in (run / "utterances.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        key = (r["system"], r["snr"], r["utterance"])
        if r.get("language") != "he" or key in seen or not r.get("hypothesis"):
            continue
        seen.add(key)
        t0 = time.perf_counter()
        corrected, changes = corrector.apply(
            r["hypothesis"], corrector.proposals(r["hypothesis"]), margin
        )
        seconds.append(time.perf_counter() - t0)
        before = word_errors(r["reference"], r["hypothesis"])
        after = word_errors(r["reference"], corrected)
        ref_words = set(words(r["reference"]))
        good = sum(1 for c in changes if words(c.written)[0] in ref_words)
        t = totals[(r["system"], r["snr"])]
        t[0] += before.errors
        t[1] += after.errors
        t[2] += before.total
        t[3] += good
        t[4] += len(changes) - good
        if changes:
            rows.append(
                {
                    "system": r["system"], "snr": r["snr"], "utterance": r["utterance"],
                    "reference": r["reference"], "hypothesis": r["hypothesis"],
                    "corrected": corrected, "changes": [c.as_dict() for c in changes],
                    "word_errors_before": before.errors, "word_errors_after": after.errors,
                }
            )  # fmt: skip
    lines = [
        "| System | Audio | WER before | WER after | Changes to a reference word | Other changes |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for (system, snr), (b, a, n, good, bad) in sorted(totals.items()):
        audio = "clean" if snr == "clean" else f"{snr} dB SNR"
        lines.append(f"| {system} | {audio} | {b / n:.2%} | {a / n:.2%} | {good} | {bad} |")
    return lines, rows, seconds


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--asr-run", type=Path, default=ASR_RUN)
    p.add_argument("--out", type=Path, default=Path("results/homophones"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--margin", type=float, help="skip the dev sweep and use this margin")
    args = p.parse_args(argv)
    config = load_config()
    analyzer = DictaBertAnalyzer(config.hebrew.dictabert_revision)
    groups = find_project_root() / "configs" / "hebrew" / "homophones.yaml"
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]
    dev = [c for c in cases if c["split"] == "dev"]

    corrector = HomophoneCorrector.load(analyzer, groups)
    proposed = propose(corrector, cases)
    proposed_dev = [c for c in proposed if c["split"] == "dev"]
    sweep: dict[float, list[dict]] = {}
    if args.margin is None:
        for m in MARGINS:
            sweep[m] = score_cases(proposed_dev, m)
        # The lowest margin with no false correction on dev, then the most cases fixed.
        margin = max(
            MARGINS,
            key=lambda m: (
                -sum(bool(r["false_changes"]) for r in sweep[m]),
                sum(r["fixed"] for r in sweep[m]),
                -m,
            ),
        )
    else:
        margin = args.margin
    rows = score_cases(proposed, margin)

    lines = [f"# Hebrew homophones in transcripts `{args.run}`", ""]
    if sweep:
        lines += [f"## Dev: margin sweep ({len(dev)} cases)", "", *case_table(sweep, "dev"), ""]
    lines += [f"## Margin {margin:g}", ""]
    for split in ("dev", "test"):
        lines += [f"**{split}**", "", *case_table({margin: rows}, split), ""]
    lines += ["Not fixed or falsely changed:", ""]
    for r in rows:
        if not r["fixed"] or r["false_changes"]:
            lines.append(
                f"- {r['split']} {r['id']}: heard {r['heard']} → {r['corrected']}"
                + (f"; control → {r['control_output']}" if r["false_changes"] else "")
            )
    fleurs_lines, fleurs_rows, seconds = fleurs(corrector, args.asr_run, margin)
    seconds.sort()
    lines += [
        "",
        f"## FLEURS transcripts ({args.asr_run.as_posix()}), margin {margin:g}",
        "",
        "A change counts as 'to a reference word' when the new spelling is a word of the "
        "reference sentence.",
        "",
        *fleurs_lines,
        "",
        f"Time per transcript (CPU, {len(seconds)} transcripts): median "
        f"{seconds[len(seconds) // 2]:.2f} s, "
        f"90th percentile {seconds[int(len(seconds) * 0.9)]:.2f} s.",
    ]
    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "fleurs_changes.jsonl", "w", encoding="utf-8") as f:
        for r in fleurs_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
