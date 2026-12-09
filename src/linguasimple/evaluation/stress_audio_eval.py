"""Does the Hebrew voice follow a stress mark? Audio for the stress pairs (speech_prep.stress).

    uv run python -m linguasimple.evaluation.stress_audio_eval --run v1-gemini --provider gemini
    uv run python -m linguasimple.evaluation.stress_audio_eval --run v1-gemini --score-manual

Each sentence of eval_data/stress/cases.jsonl (hollow verbs and מנה, --split test by default) is
vocalized as in the app and spoken three ways:

- none:       the app's nikud, no stress mark (what the voice does by itself)
- mark_gold:  U+05AB on the gold syllable of the target word (stress_marks: targeted)
- mark_other: U+05AB on the other syllable

ASR cannot hear stress, so the clips go into a blinded sheet (manual/listen.html, ratings.csv):
for each clip, which syllable of the target word is stressed (first / last / unclear). If the voice
follows the mark, mark_gold is right and mark_other is wrong; if it ignores it, all three sound
alike. Every clip is also transcribed, to see whether a mark makes the words harder to hear.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import random
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from linguasimple.core.settings import load_config
from linguasimple.core.types import CLTSRequest, Lang
from linguasimple.evaluation.asr_metrics import word_errors
from linguasimple.evaluation.tts_prep_eval import build_tts_providers
from linguasimple.orchestrator import Orchestrator, use_system_tls
from linguasimple.providers.tts import extension_for
from linguasimple.speech_prep.g2p import STRESS_NIKUD
from linguasimple.speech_prep.nikud import Diacritization, DiacritizationRequest, strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer
from linguasimple.speech_prep.stress import _WORD, mark_stress

DATA = Path("eval_data/stress/cases.jsonl")
CONDITIONS = ("none", "mark_gold", "mark_other")
RATING_FIELDS = ["clip", "sentence", "word", "stressed_syllable", "notes"]
_SYLLABLE = {"first": 2, "last": 1}  # two-syllable targets: first = penultimate


class _Fixed:
    """A 'diacritizer' that returns a prepared vocalization (letters checked by the preparer)."""

    name = "fixed"

    def __init__(self, text: str) -> None:
        self.text = text

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        return Diacritization(text=self.text, backend="fixed", model="fixed", mode="full")


def variants(speech: str, word: str, gold: int) -> dict[str, str]:
    """The app's speech text with the target word unmarked, marked on gold, marked on other."""
    speech = speech.replace(STRESS_NIKUD, "")
    match = next(m for m in _WORD.finditer(speech) if strip_nikud(m.group()) == word)

    def put(stress: int | None) -> str:
        marked = match.group() if stress is None else mark_stress(match.group(), stress)
        return unicodedata.normalize(
            "NFC", speech[: match.start()] + marked + speech[match.end() :]
        )

    return {"none": put(None), "mark_gold": put(gold), "mark_other": put(3 - gold)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/stress_audio"))
    p.add_argument("--run", default="v1-gemini")
    p.add_argument("--provider", default="gemini", help="gemini | openai")
    p.add_argument("--split", default="test", help="dev | test | all")
    p.add_argument("--score-manual", action="store_true", help="score manual/ratings.csv")
    p.add_argument("--sheet-only", action="store_true", help="listening sheet from results.jsonl")
    args = p.parse_args(argv)
    out = args.out / args.run
    if args.sheet_only:  # from a run with failed clips: only sentences with all three
        rows = [
            json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        clips = Counter(r["id"] for r in rows if "file" in r)
        complete = sorted(i for i, n in clips.items() if n == len(CONDITIONS))
        write_sheet(out, [r for r in rows if r["id"] in complete and "file" in r])
        print(f"{len(complete)} sentences with all {len(CONDITIONS)} versions")
        return 0
    if args.score_manual:
        text = score_manual(out)
        print(text)
        return 0
    use_system_tls()
    config = load_config()
    config.tts.gemini.max_backoff_s = 120  # batch run: wait out per-minute limits
    orchestrator = Orchestrator.from_environment(config)
    providers = build_tts_providers(config, [args.provider])
    if args.provider not in providers:
        raise SystemExit(f"TTS provider {args.provider} unavailable")
    tts = providers[args.provider]
    settings = config.speech_prep.hebrew
    fixed_settings = settings.model_copy(
        update={"diacritization": "full", "hidden_article": False, "normalize": False}
    )
    cases = [
        c
        for x in args.data.read_text(encoding="utf-8").splitlines()
        if x and (c := json.loads(x))["kind"] in ("hollow", "pos")
        and args.split in ("all", c["split"])
    ]  # fmt: skip
    audio_dir = out / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for case in cases:
        request = CLTSRequest(
            source_text=case["source"], source_lang=Lang.EN, target_lang=Lang.HE, task="translate"
        )
        _, validated = orchestrator.pipeline.validate_text(request, case["text"])
        if validated is None:
            print(f"{case['id']}: failed validation; skipped")
            continue
        app = orchestrator.speech.prepare(validated)
        for name, speech in variants(app.speech_text, case["word"], case["gold"]).items():
            preparer = SpeechPreparer(fixed_settings, None, _Fixed(speech))
            speakable = preparer.prepare(validated)
            row: dict[str, Any] = {
                "id": case["id"], "word": case["word"], "gold": case["gold"], "condition": name,
                "provider": args.provider, "display": case["text"],
                "speech_text": speakable.speech_text,
            }  # fmt: skip
            if speakable.speech_text != speech:
                row["error"] = "speech text changed by preparation"
                rows.append(row)
                continue
            try:
                audio = tts.synthesize(speakable)
                path = audio_dir / f"{case['id']}__{name}{extension_for(audio.mime_type)}"
                path.write_bytes(audio.audio)
                heard = orchestrator.transcribe(path, Lang.HE).text
            except Exception as exc:  # one failed clip must not stop the run
                row["error"] = str(exc)
                rows.append(row)
                print(f"{case['id']} {name}: {exc}")
                continue
            wer = word_errors(case["text"], heard)
            rows.append(row | {"file": path.name, "transcript": heard,
                               "wer": [wer.errors, wer.total]})  # fmt: skip
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    lines = [
        f"# Stress marks in audio `{args.run}` ({args.provider})",
        "",
        f"{len(cases)} sentences ({args.split}), each spoken three ways. WER of the transcript "
        "against the sentence (ASR does not hear stress; see manual/ for the listening sheet).",
        "",
        "| Condition | Clips | WER |",
        "| --- | --- | --- |",
    ]
    for name in CONDITIONS:
        done = [r for r in rows if r["condition"] == name and "wer" in r]
        errors, total = sum(r["wer"][0] for r in done), sum(r["wer"][1] for r in done)
        lines.append(
            f"| {name} | {len(done)} | {errors / total:.1%} |" if total else f"| {name} | 0 | – |"
        )
    failed = [r for r in rows if "error" in r]
    if failed:
        lines += ["", f"{len(failed)} clips failed: " + "; ".join(
            f"{r['id']} {r['condition']}: {r['error'][:80]}" for r in failed)]  # fmt: skip
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    if not failed:
        write_sheet(out, rows)
    return 0


def write_sheet(out: Path, rows: list[dict[str, Any]], seed: int = 0) -> None:
    manual = out / "manual"
    if (manual / "ratings.csv").exists():
        print(f"{manual / 'ratings.csv'} exists; not overwritten")
        return
    clips = [r for r in rows if "file" in r]
    random.Random(seed).shuffle(clips)
    (manual / "clips").mkdir(parents=True, exist_ok=True)
    page = []
    with (
        (manual / "ratings.csv").open("w", encoding="utf-8-sig", newline="") as rf,
        (manual / "key.csv").open("w", encoding="utf-8", newline="") as kf,
    ):
        ratings = csv.DictWriter(rf, RATING_FIELDS)
        ratings.writeheader()
        key = csv.writer(kf)
        key.writerow(["clip", "id", "condition", "gold", "file"])
        for n, r in enumerate(clips, 1):
            clip = f"s{n:03d}"
            source = out / "audio" / r["file"]
            clip_file = f"{clip}{source.suffix}"
            (manual / "clips" / clip_file).write_bytes(source.read_bytes())
            ratings.writerow({"clip": clip, "sentence": r["display"], "word": r["word"]})
            key.writerow([clip, r["id"], r["condition"], r["gold"], r["file"]])
            page.append(
                f"<tr><td>{clip}</td><td dir='rtl'>{html.escape(r['display'])}</td>"
                f"<td dir='rtl'><b>{html.escape(r['word'])}</b></td>"
                f"<td><audio controls preload='none' src='clips/{clip_file}'></audio></td></tr>"
            )
    (manual / "listen.html").write_text(
        "<!DOCTYPE html><meta charset='utf-8'><title>Hebrew stress listening</title>"
        "<style>body{font-family:sans-serif}td{padding:4px 8px;border-bottom:1px solid #ddd}"
        "</style><h1>Which syllable is stressed?</h1><p>For each clip, write in ratings.csv, "
        "column stressed_syllable, whether the bold word is stressed on its <b>first</b> or "
        "<b>last</b> syllable (בָּאָה: BA-a = first, ba-A = last), or <b>unclear</b>. Judge the "
        "sound, not what the sentence means. Clips are shuffled; the condition is hidden.</p>"
        "<table><tr><th>clip</th><th>sentence</th><th>word</th><th>audio</th></tr>"
        + "".join(page)
        + "</table>",
        encoding="utf-8",
    )
    print(f"listening sheet: {manual / 'listen.html'}")


def score_manual(out: Path) -> str:
    manual = out / "manual"
    with (manual / "key.csv").open(encoding="utf-8") as f:
        key = {row["clip"]: row for row in csv.DictReader(f)}
    with (manual / "ratings.csv").open(encoding="utf-8-sig") as f:
        rated = [r for r in csv.DictReader(f) if (r.get("stressed_syllable") or "").strip()]
    lines = [
        "# Stress marks in audio (manual ratings)",
        "",
        "| Condition | Rated | Heard the gold stress | Heard the marked stress | Unclear |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name in CONDITIONS:
        group = [(r, key[r["clip"]]) for r in rated if key[r["clip"]]["condition"] == name]
        heard = [_SYLLABLE.get(r["stressed_syllable"].strip().lower()) for r, _ in group]
        gold = [int(k["gold"]) for _, k in group]
        marked = {
            "none": [None] * len(group),
            "mark_gold": gold,
            "mark_other": [3 - g for g in gold],
        }[name]
        n = len(group) or 1
        ok = sum(h == g for h, g in zip(heard, gold, strict=True))
        follows = sum(h == m for h, m in zip(heard, marked, strict=True) if m is not None)
        unclear = sum(h is None for h in heard)
        lines.append(
            f"| {name} | {len(group)} | {ok}/{len(group)} ({ok / n:.0%}) | "
            + ("–" if name == "none" else f"{follows}/{len(group)} ({follows / n:.0%})")
            + f" | {unclear} |"
        )
    text = "\n".join(lines) + "\n"
    (out / "manual_summary.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    raise SystemExit(main())
