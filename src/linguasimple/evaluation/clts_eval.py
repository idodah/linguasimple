"""CLTS evaluation: the five CLTS strategies, en->he and he->en, on FLEURS sentences.

Every source runs through the full app pipeline (strategy -> checks -> judge -> refinement), so
one run measures both the raw strategy output (attempt 0) and what the app finally delivers.

    uv run python -m linguasimple.evaluation.clts_eval --n 50 --rate-n 20
    uv run python -m linguasimple.evaluation.clts_eval --analyze-ratings results/clts/<run>

Writes results/clts/<run>/: items.jsonl (one row per sentence x direction x strategy),
summary.md / summary.json, and a blind rating sheet (rating_sheet.csv + rating_key.json).
All LLM responses are cached, so a rerun or an interrupted run costs nothing extra.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from linguasimple.core.types import DIRECTIONS, CLTSRequest, Lang, Severity, StrategyName
from linguasimple.evaluation.datasets import FLEURS_REVISION, ParallelSentence, fleurs_parallel
from linguasimple.evaluation.stats import bootstrap_mean_ci, holm, mean, paired_mean
from linguasimple.evaluation.text_metrics import (
    chrf,
    flesch_kincaid_grade,
    sentence_count,
    spearman,
    word_list,
)
from linguasimple.hebrew.morphology import MorphAnalyzer, simplicity_features

BASELINE = StrategyName.DIRECT.value
JUDGE_DIMENSIONS = ("meaning_preservation", "simplicity", "fluency")


@dataclass
class Item:
    run: str
    direction: str
    sentence: str
    strategy: str
    source: str
    reference: str  # the human translation of the source (not simplified)
    raw_text: str = ""
    intermediates: dict[str, str] = field(default_factory=dict)
    raw_issues: list[str] = field(default_factory=list)  # "severity:check"
    raw_judge: dict[str, Any] | None = None
    final_text: str = ""
    final_judge: dict[str, Any] | None = None
    status: str = "error"
    attempts: int = 0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    error: str | None = None
    raw_metrics: dict[str, float] = field(default_factory=dict)
    final_metrics: dict[str, float] = field(default_factory=dict)


def text_metrics(
    text: str, lang: Lang, reference: str, morph: MorphAnalyzer | None
) -> dict[str, float]:
    words = word_list(text)
    out = {
        "chrf": round(chrf(text, reference), 2),
        "length_ratio": round(len(words) / max(1, len(word_list(reference))), 3),
        "words_per_sentence": round(len(words) / sentence_count(text), 2),
    }
    if lang is Lang.EN:
        out["fk_grade"] = round(flesch_kincaid_grade(text), 2)
    elif morph is not None and text.strip():
        features = simplicity_features(morph.analyze(text))
        out["words_per_sentence"] = features["words_per_sentence"]
        out["dependency_depth"] = features["mean_dependency_depth"]
    return out


def reference_metrics(items: list[Item], morph: MorphAnalyzer | None) -> dict[str, Any]:
    """The unsimplified human translation, measured like an output: the baseline that shows
    how much simpler the outputs are."""
    out: dict[str, Any] = {}
    for direction in sorted({it.direction for it in items}):
        target = DIRECTIONS[direction][1]
        refs = {it.sentence: it.reference for it in items if it.direction == direction}
        rows = [text_metrics(r, target, r, morph) for r in refs.values()]
        out[direction] = {k: round(mean([r[k] for r in rows]), 3) for k in rows[0]}
    return out


def run_item(orchestrator: Any, item: Item, level: int | None = None) -> Item:
    source_lang, target_lang = DIRECTIONS[item.direction]
    request = CLTSRequest(
        source_text=item.source,
        source_lang=source_lang,
        target_lang=target_lang,
        strategy=StrategyName(item.strategy),
        level=level,  # type: ignore[arg-type]
    )
    try:
        outcome = orchestrator.simplify(request)
    except Exception as exc:  # one failed item must not end the run
        item.error = f"{type(exc).__name__}: {exc}"
        return item
    initial, best = outcome.attempts[0], outcome.best
    calls = outcome.all_calls
    item.raw_text = initial.text
    item.intermediates = outcome.result.intermediates
    item.raw_issues = [f"{i.severity.value}:{i.check}" for i in initial.report.issues]
    item.raw_judge = initial.report.judge.model_dump() if initial.report.judge else None
    item.final_text = best.text
    item.final_judge = best.report.judge.model_dump() if best.report.judge else None
    item.status = outcome.status.value
    item.attempts = len(outcome.attempts)
    item.llm_calls = len(calls)
    item.input_tokens = sum(c.input_tokens for c in calls)
    item.output_tokens = sum(c.output_tokens for c in calls)
    item.latency_s = round(sum(c.latency_s for c in calls), 3)
    return item


def _judge(item: Item, dim: str, final: bool = False) -> float | None:
    verdict = item.final_judge if final else item.raw_judge
    return None if verdict is None else float(verdict[dim])


def _has_issue(item: Item, check: str, severity: Severity | None = None) -> bool:
    for issue in item.raw_issues:
        sev, name = issue.split(":", 1)
        if name == check and (severity is None or sev == severity.value):
            return True
    return False


def summarize(items: list[Item]) -> dict[str, Any]:
    by_group: dict[tuple[str, str], list[Item]] = defaultdict(list)
    for it in items:
        by_group[(it.direction, it.strategy)].append(it)
    rows = []
    for (direction, strategy), group in sorted(by_group.items()):
        ok = [it for it in group if it.error is None]
        row: dict[str, Any] = {
            "direction": direction,
            "strategy": strategy,
            "n": len(group),
            "errors": len(group) - len(ok),
        }
        for dim in JUDGE_DIMENSIONS:
            scores = [s for it in ok if (s := _judge(it, dim)) is not None]
            row[f"raw_{dim}"] = round(mean(scores), 3) if scores else None
            row[f"raw_{dim}_ci95"] = [round(x, 3) for x in bootstrap_mean_ci(scores)]
        final_scores = [s for it in ok if (s := _judge(it, "meaning_preservation", True))]
        row["final_meaning_preservation"] = round(mean(final_scores), 3) if final_scores else None
        for metric in (
            "chrf",
            "length_ratio",
            "words_per_sentence",
            "fk_grade",
            "dependency_depth",
        ):
            values = [it.raw_metrics[metric] for it in ok if metric in it.raw_metrics]
            row[metric] = round(mean(values), 3) if values else None
        row["number_issue_rate"] = round(mean([_has_issue(it, "numbers") for it in ok]), 3)
        row["wrong_language_rate"] = round(
            mean([_has_issue(it, "target_language") for it in ok]), 3
        )
        row["agreement_issue_rate"] = round(
            mean([_has_issue(it, "hebrew.agreement") for it in ok]), 3
        )
        row["revised_rate"] = round(mean([it.attempts > 1 for it in ok]), 3)
        row["final_failed_rate"] = round(mean([it.status == "failed" for it in ok]), 3)
        row["calls_per_item"] = round(mean([it.llm_calls for it in ok]), 2)
        row["tokens_per_item"] = round(mean([it.input_tokens + it.output_tokens for it in ok]))
        row["latency_s_per_item"] = round(mean([it.latency_s for it in ok]), 2)
        rows.append(row)
    return {"strategies": rows, "comparisons": compare(items)}


def _paired(
    items: list[Item], direction: str, strategy: str, value: Any
) -> tuple[list[float], list[float]]:
    by_key: dict[tuple[str, str], Item] = {
        (it.strategy, it.sentence): it
        for it in items
        if it.direction == direction and it.error is None
    }
    a, b = [], []
    for (s, sentence), it in sorted(by_key.items()):
        base = by_key.get((BASELINE, sentence))
        if s != strategy or base is None:
            continue
        x, y = value(it), value(base)
        if x is not None and y is not None:
            a.append(x)
            b.append(y)
    return a, b


def compare(items: list[Item]) -> list[dict[str, Any]]:
    """Each strategy vs direct, paired by sentence; Holm-corrected over the 4 strategies."""
    metrics: dict[str, Any] = {
        **{dim: (lambda d: lambda it: _judge(it, d))(dim) for dim in JUDGE_DIMENSIONS},
        "chrf": lambda it: it.raw_metrics.get("chrf"),
        "words_per_sentence": lambda it: it.raw_metrics.get("words_per_sentence"),
    }
    out = []
    directions = sorted({it.direction for it in items})
    others = [s.value for s in StrategyName if s.value != BASELINE]
    for direction in directions:
        for metric, value in metrics.items():
            rows = []
            for strategy in others:
                a, b = _paired(items, direction, strategy, value)
                if a:
                    comparison = paired_mean(a, b)
                    rows.append(
                        {
                            "direction": direction,
                            "metric": metric,
                            "strategy": strategy,
                            **comparison.as_dict(),
                        }
                    )
            for row, p_holm in zip(rows, holm([r["p"] for r in rows]), strict=True):
                row["p_holm"] = round(p_holm, 4)
            out += rows
    return out


def _fmt(value: Any, spec: str = ".2f") -> str:
    return "—" if value is None else format(value, spec)


def markdown(summary: dict[str, Any], run: str, notes: list[str]) -> str:
    lines = [f"# CLTS evaluation `{run}`", "", *notes, ""]
    for direction in sorted({r["direction"] for r in summary["strategies"]}):
        target = DIRECTIONS[direction][1]
        complexity = "FK grade" if target is Lang.EN else "Dep. depth"
        key = "fk_grade" if target is Lang.EN else "dependency_depth"
        lines += [
            f"## {direction}",
            "",
            "Raw strategy output (before refinement):",
            "",
            f"| Strategy | n | Meaning | Simplicity | Fluency | chrF | Length ratio | "
            f"Words/sent. | {complexity} | Number issues | Wrong lang. | Calls | Tokens |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        rows = [r for r in summary["strategies"] if r["direction"] == direction]
        if ref := summary.get("reference", {}).get(direction):
            lines.append(
                f"| *human translation (not simplified)* | — | — | — | — | — | "
                f"{_fmt(ref['length_ratio'])} | {_fmt(ref['words_per_sentence'], '.1f')} | "
                f"{_fmt(ref.get(key))} | — | — | — | — |"
            )
        for r in rows:
            judge = " | ".join(_fmt(r[f"raw_{d}"]) for d in JUDGE_DIMENSIONS)
            lines.append(
                f"| {r['strategy']} | {r['n'] - r['errors']} | {judge} | "
                f"{_fmt(r['chrf'], '.1f')} | "
                f"{_fmt(r['length_ratio'])} | {_fmt(r['words_per_sentence'], '.1f')} | "
                f"{_fmt(r[key])} | {r['number_issue_rate']:.0%} | {r['wrong_language_rate']:.0%} | "
                f"{r['calls_per_item']:.1f} | {r['tokens_per_item']} |"
            )
        lines += [
            "",
            "After validation and refinement (what the app delivers):",
            "",
            "| Strategy | Revised | Meaning after | Speech blocked | Agreement warnings |",
            "| --- | --- | --- | --- | --- |",
        ]
        for r in rows:
            lines.append(
                f"| {r['strategy']} | {r['revised_rate']:.0%} | "
                f"{_fmt(r['final_meaning_preservation'])} | {r['final_failed_rate']:.0%} | "
                f"{r['agreement_issue_rate']:.0%} |"
            )
        comparisons = [c for c in summary["comparisons"] if c["direction"] == direction]
        if comparisons:
            lines += [
                "",
                "Paired difference vs `direct` (same sentences):",
                "",
                "| Metric | Strategy | Diff | 95% CI | p (Holm) |",
                "| --- | --- | --- | --- | --- |",
            ]
            for c in comparisons:
                lines.append(
                    f"| {c['metric']} | {c['strategy']} | {c['diff']:+.2f} | "
                    f"{c['ci95'][0]:+.2f} to {c['ci95'][1]:+.2f} | {c['p_holm']:.3f} |"
                )
        lines.append("")
    lines += [
        "Meaning / Simplicity / Fluency: LLM judge, 1–5 (same model family as the generator, so "
        "read with the human ratings). chrF: character F-score against the human translation "
        "(meaning proxy; it also drops with simplification). Length ratio: output words / "
        "reference translation words. Number issues / Wrong lang.: deterministic checks. "
        "Revised: needed at least one refinement. Speech blocked: a critical issue remained.",
    ]
    return "\n".join(lines) + "\n"


# --- Blind human rating ----------------------------------------------------------------------

RATING_COLUMNS = [
    "item",
    "direction",
    "source",
    "output",
    "meaning",
    "simplicity",
    "fluency",
    "comment",
]


def write_rating_sheet(items: list[Item], folder: Path, per_direction: int, seed: int) -> int:
    """All five strategies' raw outputs for `per_direction` sentences per direction, shuffled,
    strategy hidden. The key is kept in a separate file. Never overwrites a started sheet."""
    sheet = folder / "rating_sheet.csv"
    if per_direction <= 0:
        return 0
    if sheet.exists():
        print(f"{sheet} exists; not overwritten (it may hold ratings)")
        return 0
    rng = random.Random(seed)
    chosen = []
    for direction in sorted({it.direction for it in items}):
        sentences = sorted({it.sentence for it in items if it.direction == direction})
        picked = set(rng.sample(sentences, min(per_direction, len(sentences))))
        chosen += [
            it
            for it in items
            if it.direction == direction and it.sentence in picked and it.error is None
        ]
    rng.shuffle(chosen)
    key = {}
    with open(sheet, "w", encoding="utf-8-sig", newline="") as f:  # BOM: Excel reads Hebrew
        writer = csv.writer(f)
        writer.writerow(RATING_COLUMNS)
        for n, it in enumerate(chosen, 1):
            item_id = f"R{n:03d}"
            key[item_id] = {
                "direction": it.direction,
                "sentence": it.sentence,
                "strategy": it.strategy,
            }
            writer.writerow([item_id, it.direction, it.source, it.raw_text, "", "", "", ""])
    (folder / "rating_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    return len(chosen)


def analyze_ratings(folder: Path) -> str:
    key = json.loads((folder / "rating_key.json").read_text(encoding="utf-8"))
    items = {(it.direction, it.sentence, it.strategy): it for it in load_items(folder)}
    ratings: list[dict[str, Any]] = []
    with open(folder / "rating_sheet.csv", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            scores = {d: row.get(d, "").strip() for d in ("meaning", "simplicity", "fluency")}
            if not all(s.isdigit() and 1 <= int(s) <= 5 for s in scores.values()):
                continue
            k = key[row["item"]]
            ratings.append(
                {
                    **k,
                    **{d: int(s) for d, s in scores.items()},
                    "item": items.get((k["direction"], k["sentence"], k["strategy"])),
                }
            )
    lines = [
        f"# Human ratings `{folder.name}`",
        "",
        f"{len(ratings)} of {len(key)} items rated.",
        "",
    ]
    if not ratings:
        return "\n".join(lines) + "\n"
    human_dims = {
        "meaning": "meaning_preservation",
        "simplicity": "simplicity",
        "fluency": "fluency",
    }
    for direction in sorted({r["direction"] for r in ratings}):
        rs = [r for r in ratings if r["direction"] == direction]
        lines += [
            f"## {direction}",
            "",
            "| Strategy | n | Meaning | Simplicity | Fluency |",
            "| --- | --- | --- | --- | --- |",
        ]
        for strategy in [s.value for s in StrategyName]:
            group = [r for r in rs if r["strategy"] == strategy]
            if group:
                cells = " | ".join(f"{mean([r[d] for r in group]):.2f}" for d in human_dims)
                lines.append(f"| {strategy} | {len(group)} | {cells} |")
        lines += [
            "",
            "| Metric | Strategy | Diff vs direct | 95% CI | p (Holm) |",
            "| --- | --- | --- | --- | --- |",
        ]
        by = {(r["strategy"], r["sentence"]): r for r in rs}
        for dim in human_dims:
            rows = []
            for strategy in [s.value for s in StrategyName if s.value != BASELINE]:
                pairs = [
                    (r[dim], by[(BASELINE, sentence)][dim])
                    for (s, sentence), r in by.items()
                    if s == strategy and (BASELINE, sentence) in by
                ]
                if len(pairs) >= 2:
                    c = paired_mean([a for a, _ in pairs], [b for _, b in pairs])
                    rows.append((strategy, c))
            for (strategy, c), p in zip(rows, holm([c.p for _, c in rows]), strict=True):
                lines.append(
                    f"| {dim} | {strategy} | {c.diff:+.2f} | {c.ci95[0]:+.2f} to "
                    f"{c.ci95[1]:+.2f} | {p:.3f} |"
                )
        lines.append("")
    lines += [
        "## Does the LLM judge agree with the human?",
        "",
        "| Dimension | Spearman ρ (judge vs human) | n |",
        "| --- | --- | --- |",
    ]
    for human, judge_dim in human_dims.items():
        pairs = [
            (r[human], v)
            for r in ratings
            if r["item"] is not None and (v := _judge(r["item"], judge_dim)) is not None
        ]
        rho = spearman([a for a, _ in pairs], [b for _, b in pairs])
        lines.append(f"| {human} | {rho:.2f} | {len(pairs)} |")
    return "\n".join(lines) + "\n"


# --- Running ---------------------------------------------------------------------------------


def load_items(folder: Path) -> list[Item]:
    with open(folder / "items.jsonl", encoding="utf-8") as f:
        return [Item(**json.loads(line)) for line in f if line.strip()]


def build_items(
    sentences: list[ParallelSentence], directions: list[str], strategies: list[str], run: str
) -> list[Item]:
    items = []
    for direction in directions:
        source_lang, target_lang = DIRECTIONS[direction]
        for s in sentences:
            for strategy in strategies:
                items.append(
                    Item(run, direction, s.id, strategy, s.text(source_lang), s.text(target_lang))
                )
    return items


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--n", type=int, default=50, help="FLEURS sentences (used in both directions)")
    p.add_argument("--directions", default="en-he,he-en")
    p.add_argument("--strategies", default=",".join(s.value for s in StrategyName))
    p.add_argument("--level", type=int, choices=[1, 2, 3], help="simplification level")
    p.add_argument("--rate-n", type=int, default=20, help="sentences per direction to rate")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--seed", type=int, default=13)
    p.add_argument("--out", type=Path, default=Path("results/clts"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--analyze-ratings", type=Path, help="score a filled rating sheet and exit")
    args = p.parse_args(argv)

    from linguasimple.orchestrator import Orchestrator, use_system_tls

    use_system_tls()
    if args.analyze_ratings:
        text = analyze_ratings(args.analyze_ratings)
        (args.analyze_ratings / "ratings.md").write_text(text, encoding="utf-8")
        print(text)
        return 0

    orchestrator = Orchestrator.from_environment()
    sentences = fleurs_parallel(args.n, args.seed)
    items = build_items(sentences, args.directions.split(","), args.strategies.split(","), args.run)
    print(f"{len(sentences)} sentences -> {len(items)} pipeline runs", flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for _ in pool.map(lambda it: run_item(orchestrator, it, args.level), items):
            done += 1
            if done % 25 == 0 or done == len(items):
                print(f"[{done}/{len(items)}]", flush=True)
    for it in items:  # morphology runs here, single-threaded
        if it.error is None:
            target = DIRECTIONS[it.direction][1]
            it.raw_metrics = text_metrics(it.raw_text, target, it.reference, orchestrator.morph)
            it.final_metrics = text_metrics(it.final_text, target, it.reference, orchestrator.morph)

    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "items.jsonl", "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(asdict(it), ensure_ascii=False) + "\n")
    summary = summarize(items)
    summary["reference"] = reference_metrics(items, orchestrator.morph)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    config = orchestrator.config
    level = f"level {args.level}" if args.level else "no level (the instructions as written)"
    notes = [
        f"- Sources: {len(sentences)} FLEURS test sentences (≥ 18 English words; seed "
        f"{args.seed}; revision `{FLEURS_REVISION[:7]}`), the same sentences in both directions; "
        "the human translation is the reference",
        f"- Generator and judge: `{config.llm.model('generation').id}` / "
        f"`{config.llm.model('judge').id}`; prompts clts@v1; {level}; "
        f"max {config.clts.max_refinements} refinements",
        f"- Errors (API or parsing): {sum(it.error is not None for it in items)}",
    ]
    text = markdown(summary, args.run, notes)
    (out / "summary.md").write_text(text, encoding="utf-8")
    rated = write_rating_sheet(items, out, args.rate_n, args.seed)
    print(text)
    if rated:
        print(f"Rating sheet: {out / 'rating_sheet.csv'} ({rated} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
