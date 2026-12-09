"""NLU evaluation: the LLM router (route_request) vs the keyword baseline on labelled requests.

    uv run python -m linguasimple.evaluation.nlu_eval

Data: eval_data/nlu/requests.jsonl. Each request has context flags (attached text, a previous
answer) and a gold frame; only the fields present in the gold frame are scored. A frame is
correct when all of them match. Writes results/nlu/<run>/rows.jsonl and summary.md.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from linguasimple.core.types import IntentFrame, Lang
from linguasimple.evaluation.stats import mcnemar_exact
from linguasimple.nlu.rules import rule_nlu

DATA = Path("eval_data/nlu/requests.jsonl")
_SPACES = re.compile(r"\s+")


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        return _SPACES.sub(" ", value).strip().strip("\"'“”״?.!").casefold()
    return value


def field_matches(frame: IntentFrame, gold: dict[str, Any]) -> dict[str, bool]:
    predicted = frame.model_dump(mode="json")
    return {key: _clean(predicted.get(key)) == _clean(value) for key, value in gold.items()}


def load_requests(path: Path = DATA) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def score(requests: list[dict[str, Any]], frames: dict[str, list[IntentFrame]]) -> dict[str, Any]:
    """frames: system name -> one frame per request (same order)."""
    out: dict[str, Any] = {"systems": {}, "by_category": {}, "mcnemar": {}}
    correct: dict[str, list[bool]] = {}
    for system, predicted in frames.items():
        intent_ok, frame_ok = [], []
        slots: dict[str, list[bool]] = defaultdict(list)
        for req, frame in zip(requests, predicted, strict=True):
            matches = field_matches(frame, req["gold"])
            intent_ok.append(matches["intent"])
            frame_ok.append(all(matches.values()))
            for key, ok in matches.items():
                if key != "intent":
                    slots[key].append(ok)
        correct[system] = frame_ok
        out["systems"][system] = {
            "intent_accuracy": round(sum(intent_ok) / len(intent_ok), 3),
            "frame_accuracy": round(sum(frame_ok) / len(frame_ok), 3),
            "slots": {k: [sum(v), len(v)] for k, v in sorted(slots.items())},
        }
        categories: dict[str, list[bool]] = defaultdict(list)
        for req, ok in zip(requests, frame_ok, strict=True):
            categories[req["category"]].append(ok)
            categories[f"lang:{req['lang']}"].append(ok)
        out["by_category"][system] = {k: [sum(v), len(v)] for k, v in sorted(categories.items())}
    names = list(frames)
    if len(names) == 2:
        a, b = names
        a_only = sum(x and not y for x, y in zip(correct[a], correct[b], strict=True))
        b_only = sum(y and not x for x, y in zip(correct[a], correct[b], strict=True))
        out["mcnemar"] = {
            "a": a,
            "b": b,
            "a_only": a_only,
            "b_only": b_only,
            "p": round(mcnemar_exact(a_only, b_only), 4),
        }
    return out


def markdown(summary: dict[str, Any], run: str, notes: list[str], errors: list[str]) -> str:
    systems = list(summary["systems"])
    lines = [
        f"# NLU evaluation `{run}`",
        "",
        *notes,
        "",
        "| Metric | " + " | ".join(systems) + " |",
        "| --- |" + " --- |" * len(systems),
    ]
    for metric in ("intent_accuracy", "frame_accuracy"):
        cells = " | ".join(f"{summary['systems'][s][metric]:.0%}" for s in systems)
        lines.append(f"| {metric.replace('_', ' ')} | {cells} |")
    slot_names = sorted({k for s in systems for k in summary["systems"][s]["slots"]})
    for slot in slot_names:
        cells = []
        for s in systems:
            hit, total = summary["systems"][s]["slots"].get(slot, [0, 0])
            cells.append(f"{hit}/{total}")
        lines.append(f"| slot: {slot} | {' | '.join(cells)} |")
    categories = sorted({k for s in systems for k in summary["by_category"][s]})
    for cat in categories:
        cells = []
        for s in systems:
            hit, total = summary["by_category"][s].get(cat, [0, 0])
            cells.append(f"{hit}/{total}")
        lines.append(f"| frames: {cat} | {' | '.join(cells)} |")
    if m := summary["mcnemar"]:
        lines += [
            "",
            f"McNemar (exact) on whole-frame correctness: {m['a']} only right on "
            f"{m['a_only']}, {m['b']} only right on {m['b_only']}, p = {m['p']:.4f}.",
        ]
    if errors:
        lines += ["", "Frames that were wrong:", ""] + [f"- {e}" for e in errors]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/nlu"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    args = p.parse_args(argv)

    from linguasimple.orchestrator import Orchestrator, use_system_tls

    use_system_tls()
    orchestrator = Orchestrator.from_environment()
    requests = load_requests(args.data)
    frames: dict[str, list[IntentFrame]] = {"llm": [], "rules": []}
    rows, errors, latencies = [], [], []
    for req in requests:
        attached, previous = req.get("attached", False), req.get("previous", False)
        prev_lang = Lang(req["previous_language"]) if req.get("previous_language") else None
        llm_frame, call = orchestrator.nlu.understand(req["message"], attached, previous, prev_lang)
        rules_frame = rule_nlu(req["message"], attached, previous)
        frames["llm"].append(llm_frame)
        frames["rules"].append(rules_frame)
        if call is not None and not call.cached:
            latencies.append(call.latency_s)
        row = {"id": req["id"], "message": req["message"], "gold": req["gold"]}
        for name, frame in (("llm", llm_frame), ("rules", rules_frame)):
            matches = field_matches(frame, req["gold"])
            row[name] = {"frame": frame.model_dump(mode="json"), "matches": matches}
            if not all(matches.values()):
                wrong = ", ".join(k for k, ok in matches.items() if not ok)
                errors.append(f"`{name}` {req['id']} ({req['category']}): {wrong}")
        rows.append(row)

    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "rows.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = score(requests, frames)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    model = orchestrator.config.llm.model(orchestrator.config.nlu.model_role).id
    fallbacks = sum(f.method == "rules" for f in frames["llm"])
    latency = f"{sum(latencies) / len(latencies):.2f} s" if latencies else "n/a (cached)"
    notes = [
        f"- {len(requests)} requests ({args.data.as_posix()}), "
        f"{sum(r['lang'] == 'he' for r in requests)} in Hebrew",
        f"- `llm`: route_request with `{model}` (prompt {orchestrator.nlu.prompt_id}), "
        f"{fallbacks} fell back to rules; "
        f"mean latency {latency}. `rules`: the keyword baseline",
        "- Only the fields in each gold frame are scored; strings compared after trimming "
        "whitespace, quotes and final punctuation",
    ]
    text = markdown(summary, args.run, notes, errors)
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
