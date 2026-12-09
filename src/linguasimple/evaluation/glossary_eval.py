"""Glossary lookup with inflected term forms (the explain-term tool).

    uv run python -m linguasimple.evaluation.glossary_eval --run v1

Data: eval_data/glossary/lookups.jsonl: queries as a user or the model would write them
(prefixes, plural, feminine and construct forms, ו/י spelling variants, English plurals) with
the glossary entry they should find, and look-alike words that should find nothing (דלק "fuel"
is not דלקת "inflammation"). split=dev queries were written with the rules in
hebrew.inflection; split=test queries afterwards. A query is found when the first hit is the
expected entry; a false match is any hit for a query that should find nothing.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from linguasimple.agent.glossary import Glossary
from linguasimple.core.settings import load_config

DATA = Path("eval_data/glossary/lookups.jsonl")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/glossary"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    args = p.parse_args(argv)
    config = load_config()
    glossary = Glossary(config.path(config.paths.glossary))
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]
    rows = []
    for case in cases:
        hits = [e.id for e in glossary.lookup(case["query"])]
        ok = hits[:1] == [case["expected"]] if case["expected"] else not hits
        rows.append({**case, "hits": hits, "correct": ok})

    lines = [
        f"# Glossary lookup with inflected forms `{args.run}`",
        "",
        f"{len(rows)} queries ({args.data.as_posix()}), glossary `{config.paths.glossary}`.",
        "",
        "| Split | Found (first hit) | False matches |",
        "| --- | --- | --- |",
    ]
    for split in sorted({r["split"] for r in rows}):
        pos = [r for r in rows if r["split"] == split and r["expected"]]
        neg = [r for r in rows if r["split"] == split and not r["expected"]]
        found = sum(r["correct"] for r in pos)
        false = sum(not r["correct"] for r in neg)
        lines.append(f"| {split} | {found}/{len(pos)} | {false}/{len(neg)} |")
    lines += ["", "Wrong:", ""]
    lines += [
        f"- {r['split']}: {r['query']} → {r['hits'] or 'nothing'} (expected {r['expected']})"
        for r in rows
        if not r["correct"]
    ] or ["- none"]
    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
