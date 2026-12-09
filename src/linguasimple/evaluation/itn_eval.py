"""Inverse text normalization of Hebrew transcripts (hebrew.itn).

    uv run python -m linguasimple.evaluation.itn_eval --run v1                # text + FLEURS
    uv run python -m linguasimple.evaluation.itn_eval --run v1 --audio        # + TTS -> ASR

Data: eval_data/itn/cases.jsonl: a sentence as a recognizer may write it (numbers as words) and its
written form. kind: time, date, year, money, percent, digits (phone numbers, codes), decimal,
cardinal, and keep (numbers that edited Hebrew writes as words). split=dev cases were written with
the rules; split=test cases afterwards, without changing them.

1. Text: the spoken form through each condition, exactly equal to the written form:
   - as transcribed (nothing done)
   - every number as digits (the rules without Hebrew style: 0-10 converted too)
   - Hebrew style (the app)
2. --audio: each spoken form is spoken by the app's Hebrew voice (Gemini) and transcribed by the
   API ASR and ivrit.ai, as recognized and after ITN. Scored on the numbers only (the rest of a
   transcript has its own errors): a case is right when the transcript has exactly the gold's
   numbers (digits, ":", ".", "%"; prefixes, hyphens and separators ignored), so a keep case is
   right when it has none.
3. FLEURS (saved transcripts, results/asr/fleurs-n100-merged, clean audio): how many of the
   references' numbers the transcripts write the same way, and how many numbers they write that
   the reference does not, before and after ITN.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

from linguasimple.core.types import CLTSRequest, Lang
from linguasimple.hebrew.itn import inverse_normalize

DATA = Path("eval_data/itn/cases.jsonl")
FLEURS = Path("results/asr/fleurs-n100-merged/utterances.jsonl")
CONDITIONS = {
    "as transcribed": lambda t: t,
    "every number as digits": lambda t: inverse_normalize(t, style="digits"),
    "Hebrew style (app)": inverse_normalize,
}
_NUMERIC = re.compile(r"\d[\d,.:\-%]*\d%?|\d%?")


def numbers(text: str) -> Counter[str]:
    """The numbers of a text, by their digits (05-2713 -> 052713; 1,000 -> 1000; 20% kept)."""
    out: Counter[str] = Counter()
    for m in _NUMERIC.finditer(text):
        out[m.group().replace(",", "").replace("-", "").rstrip(".:")] += 1
    return out


def _same(a: str, b: str) -> bool:
    return " ".join(a.split()).rstrip(".!?") == " ".join(b.split()).rstrip(".!?")


def text_part(cases: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    rows = []
    for case in cases:
        for name, fn in CONDITIONS.items():
            got = fn(case["spoken"])
            rows.append({**case, "condition": name, "got": got,
                         "correct": _same(got, case["written"])})  # fmt: skip
    lines = [
        "## Text",
        "",
        "Sentences written exactly as the gold (dev / test; convert = cases with a number to "
        "write as digits, keep = numbers that stay words).",
        "",
        "| Condition | Dev convert | Dev keep | Test convert | Test keep |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name in CONDITIONS:
        cells = []
        for split in ("dev", "test"):
            for keep in (False, True):
                part = [r for r in rows if r["condition"] == name and r["split"] == split
                        and (r["kind"] == "keep") == keep]  # fmt: skip
                cells.append(f"{sum(r['correct'] for r in part)}/{len(part)}")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    wrong = [r for r in rows if r["condition"] == "Hebrew style (app)" and not r["correct"]]
    lines += ["", "Wrong in the app condition:", ""]
    lines += [f"- {r['id']} ({r['kind']}): {r['spoken']} → {r['got']} (gold: {r['written']})"
              for r in wrong] or ["- none"]  # fmt: skip
    return lines, rows


def fleurs_part(path: Path) -> list[str]:
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    rows = [r for r in rows if r["language"] == "he" and r["snr"] == "clean"]
    lines = [
        "## FLEURS transcripts (clean audio)",
        "",
        f"{len({r['utterance'] for r in rows})} sentences; the references have "
        f"{sum(sum(numbers(r['reference']).values()) for r in rows) // 3} numbers in digits. "
        "Same = a reference number the transcript writes with the same digits; extra = a "
        "number in digits the reference does not have (often written as words there).",
        "",
        "| System | Same, as recognized | Same, after ITN | Extra, as recognized | "
        "Extra, after ITN | Transcripts changed |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for system in sorted({r["system"] for r in rows}):
        part = [r for r in rows if r["system"] == system]
        total = same0 = same1 = extra0 = extra1 = changed = 0
        for r in part:
            ref = numbers(r["reference"])
            after = inverse_normalize(r["hypothesis"])
            changed += after != r["hypothesis"]
            h0, h1 = numbers(r["hypothesis"]), numbers(after)
            total += sum(ref.values())
            same0 += sum((ref & h0).values())
            same1 += sum((ref & h1).values())
            extra0 += sum((h0 - ref).values())
            extra1 += sum((h1 - ref).values())
        lines.append(f"| {system} | {same0}/{total} | {same1}/{total} | {extra0} | {extra1} | "
                     f"{changed}/{len(part)} |")  # fmt: skip
    examples = []
    for r in rows:
        after = inverse_normalize(r["hypothesis"])
        if after != r["hypothesis"] and len(examples) < 12:
            ref_nums = " ".join(numbers(r["reference"])) or "none"
            new = sorted((numbers(after) - numbers(r["hypothesis"])).elements())
            examples.append(f"- {r['system']}: wrote {', '.join(new) or '–'}; "
                            f"reference numbers: {ref_nums}")  # fmt: skip
    return [*lines, "", "Changes (first 12):", "", *examples]


def validate(o: Any, case: dict[str, Any], lang: Lang) -> Any:
    """The case's answer through the app's speech gate, as a translation of itself."""
    other = Lang.EN if lang is Lang.HE else Lang.HE
    request = CLTSRequest(
        source_text=case["display"], source_lang=other, target_lang=lang, task="translate"
    )
    return o.pipeline.validate_text(request, case["display"])[1]


def audio_part(cases: list[dict[str, Any]], out: Path, voice: str = "primary") -> list[str]:
    from linguasimple.orchestrator import Orchestrator, use_system_tls
    from linguasimple.providers.tts import FallbackTTS, RoutedTTS, extension_for

    use_system_tls()
    o = Orchestrator.from_environment()
    if o.tts is None or o.asr is None:
        raise SystemExit("needs TTS and ASR")
    tts = o.tts.provider_for(Lang.HE) if isinstance(o.tts, RoutedTTS) else o.tts
    if isinstance(tts, FallbackTTS):
        tts = tts.primary if voice == "primary" else tts.fallback
    systems = {"api": getattr(o.asr, "default", o.asr)}
    if (ivrit := getattr(o.asr, "hebrew", None)) is not None:
        systems["ivrit"] = ivrit
    (out / "audio").mkdir(parents=True, exist_ok=True)
    rows = []
    for case in cases:
        validated = validate(o, {"display": case["spoken"]}, Lang.HE)
        if validated is None:
            rows.append({**case, "error": "failed validation"})
            continue
        speakable = o.speech.prepare(validated)
        try:
            audio = tts.synthesize(speakable)
        except Exception as exc:
            rows.append({**case, "error": f"TTS: {exc}"})
            print(f"{case['id']}: TTS failed: {exc}")
            continue
        path = out / "audio" / f"{case['id']}{extension_for(audio.mime_type)}"
        path.write_bytes(audio.audio)
        row: dict[str, Any] = {**case, "tts": audio.provider, "asr": {}}
        gold = numbers(case["written"])
        for name, asr in systems.items():
            heard = asr.transcribe(path, Lang.HE).text
            after = inverse_normalize(heard)
            row["asr"][name] = {
                "heard": heard, "itn": after,
                "right_before": numbers(heard) == gold, "right_after": numbers(after) == gold,
            }  # fmt: skip
        rows.append(row)
        print(case["id"], {k: v["itn"] for k, v in row["asr"].items()})
    with open(out / "audio.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    done = [r for r in rows if "asr" in r]
    lines = [
        "## Audio round trip",
        "",
        f"{len(done)} of {len(cases)} sentences spoken by {done[0]['tts'] if done else '–'} and "
        "transcribed. Right = the transcript has exactly the gold's numbers (keep: none).",
        "",
        "| ASR | Split | Convert, as recognized | Convert, after ITN | Keep, as recognized "
        "| Keep, after ITN |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name in systems:
        for split in ("dev", "test"):
            cells = []
            for keep in (False, True):
                part = [r for r in done if r["split"] == split and (r["kind"] == "keep") == keep]
                for when in ("right_before", "right_after"):
                    cells.append(f"{sum(r['asr'][name][when] for r in part)}/{len(part)}")
            lines.append(f"| {name} | {split} | {cells[0]} | {cells[1]} | {cells[2]} | "
                         f"{cells[3]} |")  # fmt: skip
    lines += ["", "Wrong after ITN:", ""]
    for r in done:
        for name, a in r["asr"].items():
            if not a["right_after"]:
                lines.append(f"- {r['id']} {name}: heard \"{a['heard']}\" → \"{a['itn']}\" "
                             f"(gold: {r['written']})")  # fmt: skip
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/itn"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument("--audio", action="store_true", help="also TTS -> ASR (API calls)")
    p.add_argument("--he-tts", choices=["primary", "fallback"], default="primary",
                   help="Hebrew voice: Gemini (primary) or the OpenAI fallback")  # fmt: skip
    args = p.parse_args(argv)
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]
    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    text_lines, rows = text_part(cases)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    lines = [f"# Inverse text normalization of Hebrew transcripts `{args.run}`", "",
             *text_lines, "", *fleurs_part(FLEURS)]  # fmt: skip
    if args.audio:
        lines += ["", *audio_part(cases, out, args.he_tts)]
    text = "\n".join(lines) + "\n"
    (out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
