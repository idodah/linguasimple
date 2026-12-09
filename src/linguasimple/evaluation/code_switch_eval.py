"""Code-switching in speech: does the voice say the other-language words, and the rest intact?

    uv run python -m linguasimple.evaluation.code_switch_eval --run v1 [--he-tts openai] [--ivrit]

Data: eval_data/code_switching/cases.jsonl: Hebrew sentences with English words (ב-WhatsApp,
meeting, Google Maps) and English sentences with Hebrew terms (ביטוח לאומי, תעודת זהות). Each
target word lists its accepted spellings in both scripts, written independently of the
dictionary; listed=false targets are not in configs/hebrew/code_switching.yaml.

Conditions (speech preparation as configured, which TTS gets):
- as_written: the other-language words as written (code_switching off)
- dictionary: listed words rewritten in both directions (speech_prep.code_switch, whatever
  speech_prep.code_switching says); in English answers, unlisted Hebrew words romanized with
  RenikudPlus (--no-romanize-unlisted to skip)

Each speech text is synthesized (Hebrew: --he-tts, default the app's provider with its
fallback; English: the app's English provider) and transcribed by the API ASR without a
language hint (the live voice setting); --ivrit also transcribes the Hebrew clips with the
local ivrit.ai model. Scores, per language and condition:
- targets heard: an accepted spelling of the target appears in the transcript (a Hebrew
  prefix in front is allowed), split into listed and unlisted words
- target CER: the character error rate between the closest accepted spelling and the closest
  transcript span of the same number of words (0 = heard exactly). Partial credit for a voice
  that nearly says the word ("Arnone" for arnona), which "heard" counts as a miss
- other words heard: the sentence's remaining words found in the transcript. A voice that
  switches accent mid-sentence also garbles the words around the switch.
An ASR round trip measures intelligibility to a recognizer, not naturalness: the clips are kept
in audio/ for listening.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from linguasimple.core.types import CLTSRequest, Lang
from linguasimple.evaluation.asr_metrics import edit_distance, normalize
from linguasimple.hebrew.inflection import prefix_splits
from linguasimple.providers.tts import FallbackTTS, RoutedTTS

if TYPE_CHECKING:
    from linguasimple.core.gate import ValidatedOutput
    from linguasimple.orchestrator import Orchestrator

DATA = Path("eval_data/code_switching/cases.jsonl")
CONDITIONS = ("as_written", "dictionary")
_EXT = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav", "audio/x-wav": ".wav"}


def validate(o: Orchestrator, case: dict[str, Any], lang: Lang) -> ValidatedOutput | None:
    """The case's answer through the app's speech gate (a translation of `source`, or of
    itself when the case has no source)."""
    other = Lang.EN if lang is Lang.HE else Lang.HE
    request = CLTSRequest(
        source_text=case.get("source") or case["display"],
        source_lang=other,
        target_lang=lang,
        task="translate",
    )
    return o.pipeline.validate_text(request, case["display"])[1]


def heard(form: str, transcript_words: list[str]) -> bool:
    """`form` (one or more words) in the transcript; its first word may carry a Hebrew prefix."""
    parts = normalize(form).split()
    if not parts:
        return False
    n = len(parts)
    for i in range(len(transcript_words) - n + 1):
        window = transcript_words[i : i + n]
        first = {window[0]} | {stem for _, stem in prefix_splits(window[0])}
        if parts[0] in first and window[1:] == parts[1:]:
            return True
    return False


def other_words(display: str, targets: dict[str, list[str]]) -> list[str]:
    """The sentence's words that are not part of a target (normalized; prefixes ignored)."""
    target_words = {w for forms in targets.values() for f in forms for w in normalize(f).split()}
    return [
        w
        for w in normalize(display).split()
        if not ({w} | {stem for _, stem in prefix_splits(w)}) & target_words
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--data", type=Path, default=DATA)
    p.add_argument("--out", type=Path, default=Path("results/code_switching"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument(
        "--he-tts",
        choices=["app", "primary", "fallback"],
        default="app",
        help="Hebrew voice: the app's (with fallback), or only its primary/fallback",
    )
    p.add_argument("--ivrit", action="store_true", help="also transcribe Hebrew with ivrit.ai")
    p.add_argument(
        "--romanize-unlisted",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="dictionary condition: romanize unlisted Hebrew words with RenikudPlus",
    )
    p.add_argument("--rescore", action="store_true", help="rescore results.jsonl, no API calls")
    args = p.parse_args(argv)
    if args.rescore:
        return rescore(args)

    from linguasimple.orchestrator import Orchestrator, build_code_switch, use_system_tls
    from linguasimple.speech_prep.code_switch import romanize_g2p

    use_system_tls()
    o = Orchestrator.from_environment()
    if o.tts is None or o.asr is None:
        raise SystemExit("needs TTS and ASR API keys")
    preparer = type(o.speech)
    common = (o.speech.config, o.speech.analyzer, o.speech.diacritizer)
    speech_off = preparer(*common, homographs=o.speech.homographs)
    g2p = getattr(o.speech.diacritizer, "g2p", None)
    speech_on = preparer(  # both directions, whatever the app's defaults
        *common,
        homographs=o.speech.homographs,
        code_switch=build_code_switch(o.config),
        romanize=romanize_g2p(g2p) if g2p is not None and args.romanize_unlisted else None,
    )
    tts_he = o.tts.provider_for(Lang.HE) if isinstance(o.tts, RoutedTTS) else o.tts
    if isinstance(tts_he, FallbackTTS) and args.he_tts != "app":
        tts_he = tts_he.primary if args.he_tts == "primary" else tts_he.fallback
    tts_en = o.tts.provider_for(Lang.EN) if isinstance(o.tts, RoutedTTS) else o.tts
    api_asr = getattr(o.asr, "default", o.asr)
    ivrit = getattr(o.asr, "hebrew", None) if args.ivrit else None

    out = args.out / args.run
    (out / "audio").mkdir(parents=True, exist_ok=True)
    cases = [json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x]
    rows: list[dict[str, Any]] = []
    for case in cases:
        lang = Lang(case["language"])
        for condition, preparer in (("as_written", speech_off), ("dictionary", speech_on)):
            validated = validate(o, case, lang)
            if validated is None:
                rows.append(
                    {"id": case["id"], "condition": condition, "error": "failed validation"}
                )
                continue
            speakable = preparer.prepare(validated)
            row: dict[str, Any] = {
                "id": case["id"], "language": lang.value, "condition": condition,
                "speech_text": speakable.speech_text,
                "rewritten": speakable.report.code_switching if speakable.report else [],
            }  # fmt: skip
            try:
                audio = (tts_he if lang is Lang.HE else tts_en).synthesize(speakable)
            except Exception as exc:
                row["error"] = f"TTS: {exc}"
                rows.append(row)
                continue
            path = out / "audio" / f"{case['id']}-{condition}{_EXT.get(audio.mime_type, '.wav')}"
            path.write_bytes(audio.audio)
            row["tts"] = audio.provider + (" (fallback)" if audio.fallback_reason else "")
            transcripts = {"api": api_asr.transcribe(path, None).text}
            if ivrit is not None and lang is Lang.HE:
                transcripts["ivrit"] = ivrit.transcribe(path, Lang.HE).text
            row["asr"] = {}
            for system, text in transcripts.items():
                words = normalize(text).split()
                rest = other_words(case["display"], case["targets"])
                row["asr"][system] = {
                    "transcript": text,
                    "targets": {t: heard_any(forms, words) for t, forms in case["targets"].items()},
                    "target_cer": {
                        t: round(target_cer(forms, words), 3)
                        for t, forms in case["targets"].items()
                    },
                    "listed": case["listed"],
                    "other_heard": sum(heard(w, words) for w in rest),
                    "other_total": len(rest),
                }
            rows.append(row)
            print(f"{case['id']} {condition}: {transcripts}")

    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text(summary(rows, args), encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))
    return 0


def heard_any(forms: list[str], words: list[str]) -> bool:
    return any(heard(f, words) for f in forms)


def target_cer(forms: list[str], words: list[str]) -> float:
    """Lowest character error rate of any accepted form against any transcript span with the
    same number of words (a Hebrew prefix on the span's first word is dropped first)."""
    best = 1.0
    for form in forms:
        parts = normalize(form).split()
        ref = " ".join(parts)
        if not ref:
            continue
        for i in range(len(words) - len(parts) + 1):
            window = words[i : i + len(parts)]
            for _, first in prefix_splits(window[0]):
                hyp = " ".join([first, *window[1:]])
                best = min(best, edit_distance(list(ref), list(hyp)) / len(ref))
    return min(best, 1.0)


def rescore(args: argparse.Namespace) -> int:
    """Recompute the scores of a saved run from its transcripts (after a scoring change)."""
    out = args.out / args.run
    cases = {
        c["id"]: c
        for c in (json.loads(x) for x in args.data.read_text(encoding="utf-8").splitlines() if x)
    }
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows:
        case = cases[row["id"]]
        for a in row.get("asr", {}).values():
            words = normalize(a["transcript"]).split()
            rest = other_words(case["display"], case["targets"])
            targets = case["targets"].items()
            a["targets"] = {t: heard_any(forms, words) for t, forms in targets}
            a["target_cer"] = {t: round(target_cer(forms, words), 3) for t, forms in targets}
            a["other_heard"] = sum(heard(w, words) for w in rest)
            a["other_total"] = len(rest)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text(summary(rows, args), encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))
    return 0


def summary(rows: list[dict[str, Any]], args: argparse.Namespace) -> str:
    agg: dict[tuple[str, str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    providers: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in rows:
        if "error" in r:
            agg[(r["language"], "-", r["condition"])]["errors"] += 1
            continue
        providers[(r["language"], r["condition"])].add(r["tts"])
        for system, a in r["asr"].items():
            g = agg[(r["language"], system, r["condition"])]
            kind = "listed" if a["listed"] else "unlisted"
            g[f"{kind}_n"] += len(a["targets"])
            g[f"{kind}_heard"] += sum(a["targets"].values())
            g[f"{kind}_cer_milli"] += round(1000 * sum(a["target_cer"].values()))
            g["other_n"] += a["other_total"]
            g["other_heard"] += a["other_heard"]
            g["clips"] += 1

    def cer(g: dict[str, int], kind: str) -> str:
        return f"{g[f'{kind}_cer_milli'] / 1000 / g[f'{kind}_n']:.0%}" if g[f"{kind}_n"] else "–"

    def pct(a: int, b: int) -> str:
        return f"{a}/{b} ({a / b:.0%})" if b else "–"

    lines = [
        f"# Code-switching in speech `{args.run}`",
        "",
        f"{args.data.as_posix()}; Hebrew TTS `{args.he_tts}`. ASR round trip: intelligibility to a "
        "recognizer, not naturalness (clips in audio/).",
        "",
        "| Answer | ASR | Condition | TTS | Listed targets heard | target CER | Unlisted heard "
        "| target CER | Other words heard |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for (lang, system, condition), g in sorted(agg.items()):
        if system == "-":
            continue
        lines.append(
            f"| {lang} | {system} | {condition} "
            f"| {', '.join(sorted(providers[(lang, condition)]))} "
            f"| {pct(g['listed_heard'], g['listed_n'])} | {cer(g, 'listed')} "
            f"| {pct(g['unlisted_heard'], g['unlisted_n'])} | {cer(g, 'unlisted')} "
            f"| {pct(g['other_heard'], g['other_n'])} |"
        )
    errors = [r for r in rows if "error" in r]
    if errors:
        lines += ["", f"TTS failures: {len(errors)}"]
    lines += ["", "## Transcripts", "", "| case | condition | spoken | heard (api) |",
              "| --- | --- | --- | --- |"]  # fmt: skip
    for r in rows:
        if "error" not in r:
            lines.append(
                f"| {r['id']} | {r['condition']} | {r['speech_text']} | "
                f"{r['asr']['api']['transcript']} |"
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
