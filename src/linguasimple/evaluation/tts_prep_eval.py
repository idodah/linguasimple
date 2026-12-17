"""Hebrew TTS preprocessing evaluation: how each preparation reads homographs, stress, numbers,
acronyms, names and mixed Hebrew-English, with or without audio.

    uv run python -m linguasimple.evaluation.tts_prep_eval --run v1               # text only
    uv run python -m linguasimple.evaluation.tts_prep_eval --run v1 --audio       # + TTS, ASR
    uv run python -m linguasimple.evaluation.tts_prep_eval --run v1 --score-manual

Conditions (each gets the same display text and English source; the config decides what is used):
- unprocessed:            the display text as written (no speech preprocessing; the baseline)
- normalized:             numbers, dates, units and acronyms as words; no nikud
- selective / full:       LLM nikud from the Hebrew alone
- local:                  dicta-il/dictabert-large-char-menaked, full nikud (needs --extra morph)
- source_aware_selective / source_aware_full: LLM nikud that also sees the English source

Text metrics (results/tts_prep/<run>/summary.md):
- reading accuracy:  target words (homographs, names, stress pairs) whose vowels match the gold
                     reading (speech_prep.nikud.vowel_signature; a target without nikud is wrong)
- normalization:     speech text without nikud == the expected spoken words
- letters kept:      outputs that passed the preservation check (no fallback)
- nikud coverage, fallbacks, latency, LLM calls, tokens and estimated cost per answer

Audio (--audio; audio.md): each case's Hebrew first passes the app's validation (the speech
gate: only validated text is spoken), then every audio condition x TTS provider is synthesized,
transcribed with the app's Hebrew ASR and scored: WER/CER against the expected spoken words,
target words heard, TTS latency, audio length and estimated TTS cost. ASR cannot tell two
readings of the same letters apart, so WER measures normalization and intelligibility, not
homograph readings. Those need a listener:

Manual rating (manual/): ratings.csv lists the clips in a shuffled, blinded order (file names do
not reveal the condition or provider); listen.html plays them with what to listen for. Fill in
ratings.csv, then --score-manual joins it with key.csv and writes manual_summary.md.

Data: eval_data/tts_prep/cases.jsonl. LLM and TTS calls are cached, so reruns are free.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from linguasimple.core.settings import AppConfig, HebrewSpeechConfig, ModelPrice
from linguasimple.core.types import CLTSRequest, Lang
from linguasimple.evaluation.asr_metrics import ErrorCounts, char_errors, word_errors
from linguasimple.orchestrator import Orchestrator, build_diacritizer
from linguasimple.providers.tts import TTSProvider, extension_for
from linguasimple.speech_prep.nikud import (
    LocalDiacritizer,
    nikud_coverage,
    strip_nikud,
    vowel_signature,
)
from linguasimple.speech_prep.prepare import SpeechPreparer

DATA = Path("eval_data/tts_prep/cases.jsonl")
# What each condition changes in speech_prep.hebrew (configs/app.yaml).
CONDITIONS: dict[str, dict[str, Any]] = {
    "unprocessed": {"normalize": False, "diacritization": "off"},
    "normalized": {"diacritization": "off"},
    "selective": {"diacritization": "selective", "source_aware": False},
    "full": {"diacritization": "full", "source_aware": False},
    "local": {"diacritization": "full", "backend": "local"},
    "source_aware_selective": {"diacritization": "selective", "source_aware": True},
    "source_aware_full": {"diacritization": "full", "source_aware": True},
}
AUDIO_CONDITIONS = ["unprocessed", "normalized", "source_aware_selective", "source_aware_full"]
_PUNCT = ".,;:!?\"'()"


def load_cases(path: Path = DATA) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def target_hits(spoken: str, targets: dict[str, str]) -> dict[str, bool]:
    """For each target word: is it in `spoken` with the gold reading?"""
    words = {}
    for token in spoken.split():
        token = token.strip(_PUNCT)
        words.setdefault(strip_nikud(token), token)
    return {
        plain: plain in words and vowel_signature(words[plain]) == vowel_signature(gold)
        for plain, gold in targets.items()
    }


def condition_settings(base: HebrewSpeechConfig, name: str) -> HebrewSpeechConfig:
    update = {"backend": "llm", "max_chars": 100_000, **CONDITIONS[name]}
    return base.model_copy(update=update)


def build_preparers(orchestrator: Orchestrator, conditions: list[str]) -> dict[str, SpeechPreparer]:
    preparers: dict[str, SpeechPreparer] = {}
    for name in conditions:
        settings = condition_settings(orchestrator.config.speech_prep.hebrew, name)
        config = orchestrator.config.model_copy(deep=True)
        config.speech_prep.hebrew = settings
        diacritizer = build_diacritizer(config, orchestrator._llm, orchestrator.prompts)
        if settings.backend == "local" and not isinstance(diacritizer, LocalDiacritizer):
            print("skipping local: torch/transformers not installed (uv sync --extra morph)")
            continue
        preparers[name] = SpeechPreparer(settings, orchestrator.morph, diacritizer)
    return preparers


def run_case(case: dict[str, Any], name: str, preparer: SpeechPreparer) -> dict[str, Any]:
    start = time.perf_counter()
    spoken, report = preparer.prepare_text(case["display"], Lang.HE, case["source"], Lang.EN)
    row: dict[str, Any] = {
        "id": case["id"],
        "category": case["category"],
        "condition": name,
        "display": case["display"],
        "spoken": spoken,
        "seconds": round(time.perf_counter() - start, 3),
        "coverage": round(nikud_coverage(spoken), 3),
        "chars": len(spoken),
        "fallback": report.fallback,
        "failures": report.validation_failures,
        "calls": [c.model_dump() for c in report.calls],
    }
    if targets := case.get("targets"):
        row["target_hits"] = target_hits(spoken, targets)
    if expected := case.get("speech_plain"):
        row["normalization_ok"] = strip_nikud(spoken) == strip_nikud(expected)
    return row


def llm_cost(calls: list[dict[str, Any]], pricing: dict[str, ModelPrice]) -> float | None:
    """USD at list price, cached or not (what the calls cost when first made)."""
    total = 0.0
    for call in calls:
        price = pricing.get(call["model"])
        if price is None:
            return None
        total += (call["input_tokens"] * price.input + call["output_tokens"] * price.output) / 1e6
    return total


def summarize(
    rows: list[dict[str, Any]],
    conditions: list[str],
    pricing: dict[str, ModelPrice] | None = None,
    usd_per_1k_chars: float | None = None,
) -> list[dict[str, Any]]:
    table = []
    for name in conditions:
        group = [r for r in rows if r["condition"] == name]
        if not group:
            continue
        hits = [h for r in group for h in r.get("target_hits", {}).values()]
        norm = [r["normalization_ok"] for r in group if "normalization_ok" in r]
        calls = [c for r in group for c in r["calls"]]
        chars = sum(r.get("chars", len(r.get("spoken", ""))) for r in group) / len(group)
        llm_usd = llm_cost(calls, pricing or {})
        table.append(
            {
                "condition": name,
                "reading_accuracy": sum(hits) / len(hits) if hits else None,
                "targets": len(hits),
                "normalization": sum(norm) / len(norm) if norm else None,
                "letters_kept": sum(not r["failures"] for r in group) / len(group),
                "fallbacks": sum(r["fallback"] is not None for r in group),
                "coverage": sum(r["coverage"] for r in group) / len(group),
                "mean_seconds": sum(r["seconds"] for r in group) / len(group),
                "llm_calls": len(calls),
                "cached_calls": sum(c["cached"] for c in calls),
                "tokens": sum(c["input_tokens"] + c["output_tokens"] for c in calls),
                "mean_chars": chars,
                "llm_usd_per_answer": None if llm_usd is None else llm_usd / len(group),
                "tts_usd_per_answer": None
                if usd_per_1k_chars is None
                else chars * usd_per_1k_chars / 1000,
            }
        )
    return table


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x:.0%}"


def _usd(x: float | None) -> str:
    return "–" if x is None else f"${x:.5f}"


def write_report(out: Path, rows: list[dict[str, Any]], table: list[dict[str, Any]]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    lines = [
        "# Hebrew TTS preprocessing (text)",
        "",
        f"{len({r['id'] for r in rows})} cases from `{DATA.as_posix()}`. Reading accuracy: target "
        "words (homographs, stress pairs, names) with the gold vowels; a target without nikud "
        "counts as wrong. Latency includes LLM cache hits (0 s) on reruns. Cost per answer: "
        "list prices from configs/app.yaml (LLM tokens; ElevenLabs characters, nikud included).",
        "",
        "| condition | reading accuracy | normalization | letters kept | fallbacks | nikud "
        "coverage | mean s | LLM calls (cached) | tokens | chars | LLM $/answer | "
        "ElevenLabs $/answer |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in table:
        lines.append(
            f"| {t['condition']} | {_pct(t['reading_accuracy'])} ({t['targets']}) | "
            f"{_pct(t['normalization'])} | {_pct(t['letters_kept'])} | {t['fallbacks']} | "
            f"{t['coverage']:.0%} | {t['mean_seconds']:.2f} | {t['llm_calls']} "
            f"({t['cached_calls']}) | {t['tokens']} | {t['mean_chars']:.0f} | "
            f"{_usd(t['llm_usd_per_answer'])} | {_usd(t['tts_usd_per_answer'])} |"
        )
    lines += ["", "## Target words", "", "| case | condition | spoken | wrong |"]
    lines.append("|---|---|---|---|")
    processed = [r for r in rows if r["condition"] != "unprocessed"]
    for r in processed:
        if "target_hits" in r:
            wrong = ", ".join(w for w, ok in r["target_hits"].items() if not ok) or "–"
            lines.append(f"| {r['id']} | {r['condition']} | {r['spoken']} | {wrong} |")
    lines += ["", "## Normalization misses", ""]
    misses = [r for r in processed if r.get("normalization_ok") is False]
    lines += [f"- {r['id']} ({r['condition']}): {strip_nikud(r['spoken'])}" for r in misses]
    lines += [] if misses else ["–"]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- Audio -----------------------------------------------------------------------------------


def build_tts_providers(
    config: AppConfig, names: list[str], use_cache: bool = True
) -> dict[str, TTSProvider]:
    """use_cache=False synthesizes every clip again (a new sample of the voice)."""
    import diskcache
    import openai

    from linguasimple.core.settings import load_secrets
    from linguasimple.providers.tts import ElevenLabsTTS, GeminiTTS, OpenAITTS

    secrets = load_secrets()
    cache = diskcache.Cache(str(config.path(config.paths.cache_dir))) if use_cache else None
    providers: dict[str, TTSProvider] = {}
    if "gemini" in names:
        if secrets.gemini_api_key is None:
            print("skipping gemini: GEMINI_API_KEY is not set")
        else:
            key = secrets.gemini_api_key.get_secret_value()
            providers["gemini"] = GeminiTTS(key, config.tts.gemini, cache)
    if "elevenlabs" in names:
        if secrets.elevenlabs_api_key is None:
            print("skipping elevenlabs: ELEVENLABS_API_KEY is not set")
        else:
            key = secrets.elevenlabs_api_key.get_secret_value()
            providers["elevenlabs"] = ElevenLabsTTS(key, config.tts.elevenlabs, cache)
    if "openai" in names and secrets.openai_api_key is not None:
        client = openai.OpenAI(api_key=secrets.openai_api_key.get_secret_value())
        providers["openai"] = OpenAITTS(client, config.tts.openai, cache)
    return providers


def audio_seconds(path: Path) -> float | None:
    try:
        import av  # pyright: ignore[reportMissingImports]
    except ImportError:
        return None
    try:
        with av.open(str(path)) as container:
            return float(container.duration) / 1e6 if container.duration else None
    except Exception:  # not decodable: length unknown
        return None


def tts_cost(config: AppConfig, provider: str, chars: int, seconds: float | None) -> float | None:
    if provider == "elevenlabs" and config.tts.elevenlabs.usd_per_1k_chars is not None:
        return chars * config.tts.elevenlabs.usd_per_1k_chars / 1000
    if provider == "openai" and config.tts.openai.usd_per_minute is not None and seconds:
        return seconds / 60 * config.tts.openai.usd_per_minute
    gemini = config.tts.gemini
    if provider == "gemini" and gemini.usd_per_1m_audio_tokens is not None and seconds:
        return seconds * gemini.audio_tokens_per_second * gemini.usd_per_1m_audio_tokens / 1e6
    return None


def listen_for(case: dict[str, Any]) -> str:
    if targets := case.get("targets"):
        return "; ".join(targets.values())
    if note := case.get("manual_only"):
        return note
    return case.get("speech_plain", "")


def run_audio(
    orchestrator: Orchestrator,
    cases: list[dict[str, Any]],
    preparers: dict[str, SpeechPreparer],
    providers: dict[str, TTSProvider],
    out: Path,
    transcribe: Callable[[Path], str] | None = None,
) -> list[dict[str, Any]]:
    """Validate each case (speech gate), synthesize every condition x provider, transcribe."""
    transcribe = transcribe or (lambda p: orchestrator.transcribe(p, Lang.HE).text)
    audio_dir = out / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for case in cases:
        request = CLTSRequest(
            source_text=case["source"], source_lang=Lang.EN, target_lang=Lang.HE, task="translate"
        )
        report, validated = orchestrator.pipeline.validate_text(request, case["display"])
        if validated is None:
            reasons = [i.message for i in report.issues]
            print(f"{case['id']}: not spoken, failed validation: {reasons}")
            rows.append({"id": case["id"], "skipped": "failed validation", "issues": reasons})
            continue
        reference = case.get("speech_plain") or case["display"]
        for name, preparer in preparers.items():
            speakable = preparer.prepare(validated, speaker_gender=case.get("speaker_gender"))
            for provider_name, provider in providers.items():
                row: dict[str, Any] = {
                    "id": case["id"],
                    "category": case["category"],
                    "condition": name,
                    "provider": provider_name,
                    "display": speakable.display_text,
                    "speech_text": speakable.speech_text,
                    "chars": len(speakable.speech_text),
                    "listen_for": listen_for(case),
                }
                try:
                    audio = provider.synthesize(speakable)
                    if audio.fallback_reason:
                        raise RuntimeError(f"fallback used: {audio.fallback_reason}")
                    suffix = extension_for(audio.mime_type)
                    path = audio_dir / f"{case['id']}__{name}__{provider_name}{suffix}"
                    path.write_bytes(audio.audio)
                    seconds = audio_seconds(path)
                    heard = transcribe(path)
                except Exception as exc:  # one failed clip must not stop the run
                    row["error"] = str(exc)
                    rows.append(row)
                    continue
                wer, cer = word_errors(reference, heard), char_errors(reference, heard)
                heard_words = {strip_nikud(w.strip(_PUNCT)) for w in heard.split()}
                row |= {
                    "file": path.name,
                    "transcript": heard,
                    "wer": [wer.errors, wer.total],
                    "cer": [cer.errors, cer.total],
                    "targets_heard": {t: t in heard_words for t in case.get("targets", {})},
                    "tts_latency_s": round(audio.latency_s, 3),
                    "tts_cached": audio.cached,
                    "audio_s": seconds,
                    "tts_usd": tts_cost(orchestrator.config, provider_name, row["chars"], seconds),
                }
                rows.append(row)
    return rows


def summarize_audio(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        if "condition" in r:
            groups.setdefault((r["condition"], r["provider"]), []).append(r)
    table = []
    for (condition, provider), group in groups.items():
        ok = [r for r in group if "error" not in r]
        wer = sum((ErrorCounts(*r["wer"]) for r in ok), ErrorCounts(0, 0))
        cer = sum((ErrorCounts(*r["cer"]) for r in ok), ErrorCounts(0, 0))
        heard = [h for r in ok for h in r["targets_heard"].values()]
        fresh = [r["tts_latency_s"] for r in ok if not r["tts_cached"]]
        seconds = [r["audio_s"] for r in ok if r["audio_s"]]
        costs = [r["tts_usd"] for r in ok]
        table.append(
            {
                "condition": condition,
                "provider": provider,
                "clips": len(ok),
                "errors": len(group) - len(ok),
                "wer": wer.rate,
                "cer": cer.rate,
                "targets_heard": sum(heard) / len(heard) if heard else None,
                "tts_latency_s": sum(fresh) / len(fresh) if fresh else None,
                "audio_s": sum(seconds) / len(seconds) if seconds else None,
                "usd_per_clip": None if None in costs or not costs else sum(costs) / len(costs),
            }
        )
    return table


def write_audio_report(out: Path, rows: list[dict[str, Any]], table: list[dict[str, Any]]) -> None:
    with (out / "audio.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    skipped = [r for r in rows if "skipped" in r]
    lines = [
        "# Hebrew TTS preprocessing (audio)",
        "",
        "Each clip transcribed with the app's Hebrew ASR. WER/CER against the expected spoken "
        "words (numbers in either form count). ASR cannot hear which reading of a homograph "
        "was spoken (same letters), so homograph accuracy comes from manual ratings "
        "(manual/). TTS latency: uncached requests only. Cost: estimates from configs/app.yaml.",
        "",
        "| condition | provider | clips | WER | CER | target words heard | TTS s | audio s | "
        "$/clip | errors |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in table:
        latency = "–" if t["tts_latency_s"] is None else f"{t['tts_latency_s']:.2f}"
        length = "–" if t["audio_s"] is None else f"{t['audio_s']:.1f}"
        lines.append(
            f"| {t['condition']} | {t['provider']} | {t['clips']} | {t['wer']:.1%} | "
            f"{t['cer']:.1%} | {_pct(t['targets_heard'])} | {latency} | {length} | "
            f"{_usd(t['usd_per_clip'])} | {t['errors']} |"
        )
    if skipped:
        lines += ["", "Not spoken (failed validation): " + ", ".join(r["id"] for r in skipped)]
    (out / "audio.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- Manual rating ---------------------------------------------------------------------------

RATING_FIELDS = [
    "clip",
    "display",
    "listen_for",
    "targets_total",
    "targets_correct",  # target words read with the reading in listen_for
    "mispronounced_words",  # any word read wrongly (count)
    "stress_errors",  # words stressed on the wrong syllable (count)
    "content_ok",  # y/n: exactly the text, nothing added, dropped or read aloud (marks, notes)
    "naturalness",  # 1 (robotic, hard to follow) .. 5 (natural Israeli speech)
    "notes",
]


def write_manual_sheet(out: Path, rows: list[dict[str, Any]], seed: int = 0) -> Path | None:
    """Blinded rating sheet: shuffled clips under neutral names. Never overwrites ratings."""
    manual = out / "manual"
    if (manual / "ratings.csv").exists():
        print(f"{manual / 'ratings.csv'} exists; not overwritten")
        return None
    clips = [r for r in rows if "file" in r]
    random.Random(seed).shuffle(clips)
    (manual / "clips").mkdir(parents=True, exist_ok=True)
    with (
        (manual / "ratings.csv").open("w", encoding="utf-8-sig", newline="") as rf,
        (manual / "key.csv").open("w", encoding="utf-8", newline="") as kf,
    ):
        ratings = csv.DictWriter(rf, RATING_FIELDS)
        key = csv.writer(kf)
        ratings.writeheader()
        key.writerow(["clip", "id", "condition", "provider", "file"])
        page = []
        for n, r in enumerate(clips, 1):
            clip = f"c{n:03d}"
            source = out / "audio" / r["file"]
            clip_file = f"{clip}{source.suffix}"
            (manual / "clips" / clip_file).write_bytes(source.read_bytes())
            ratings.writerow(
                {
                    "clip": clip,
                    "display": r["display"],
                    "listen_for": r["listen_for"],
                    "targets_total": len(r["targets_heard"]) or "",
                }
            )
            key.writerow([clip, r["id"], r["condition"], r["provider"], r["file"]])
            page.append(
                f"<tr><td>{clip}</td><td dir='rtl'>{html.escape(r['display'])}</td>"
                f"<td dir='rtl'>{html.escape(r['listen_for'])}</td>"
                f"<td><audio controls preload='none' src='clips/{clip_file}'></audio></td></tr>"
            )
    (manual / "listen.html").write_text(
        "<!DOCTYPE html><meta charset='utf-8'><title>Hebrew TTS rating</title>"
        "<style>body{font-family:sans-serif}td{padding:4px 8px;border-bottom:1px solid #ddd}"
        "</style><h1>Hebrew TTS rating</h1><p>Rate each clip in ratings.csv: target words read "
        "as in 'listen for', words read wrongly, naturalness 1-5. Clips are shuffled; the "
        "condition and provider are hidden.</p><table><tr><th>clip</th><th>text</th>"
        "<th>listen for</th><th>audio</th></tr>" + "".join(page) + "</table>",
        encoding="utf-8",
    )
    return manual


def score_manual(out: Path) -> list[dict[str, Any]]:
    manual = out / "manual"
    with (manual / "key.csv").open(encoding="utf-8") as f:
        key = {row["clip"]: row for row in csv.DictReader(f)}
    with (manual / "ratings.csv").open(encoding="utf-8-sig") as f:
        ratings = [r for r in csv.DictReader(f) if (r.get("naturalness") or "").strip()]
    groups: dict[tuple[str, str], list[dict[str, str]]] = {}
    for r in ratings:
        k = key[r["clip"]]
        groups.setdefault((k["condition"], k["provider"]), []).append(r)
    table = []
    for (condition, provider), group in sorted(groups.items()):
        total = sum(int(r["targets_total"] or 0) for r in group)
        correct = sum(int(r["targets_correct"] or 0) for r in group)
        stress = [int(v) for r in group if (v := (r.get("stress_errors") or "").strip())]
        content = [v.lower().startswith("y") for r in group if (v := (r.get("content_ok") or ""))]
        table.append(
            {
                "condition": condition,
                "provider": provider,
                "rated": len(group),
                "target_accuracy": correct / total if total else None,
                "mispronounced_per_clip": sum(int(r["mispronounced_words"] or 0) for r in group)
                / len(group),
                "stress_errors_per_clip": sum(stress) / len(stress) if stress else None,
                "content_ok": sum(content) / len(content) if content else None,
                "naturalness": sum(float(r["naturalness"]) for r in group) / len(group),
            }
        )
    lines = [
        "# Hebrew TTS preprocessing (manual ratings)",
        "",
        "| condition | provider | clips rated | target words read correctly | mispronounced "
        "words per clip | stress errors per clip | content preserved | naturalness (1-5) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {t['condition']} | {t['provider']} | {t['rated']} | {_pct(t['target_accuracy'])} | "
        f"{t['mispronounced_per_clip']:.2f} | "
        f"{'–' if t['stress_errors_per_clip'] is None else f'{t["stress_errors_per_clip"]:.2f}'}"
        f" | {_pct(t['content_ok'])} | {t['naturalness']:.2f} |"
        for t in table
    ]
    (out / "manual_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hebrew TTS preprocessing evaluation")
    parser.add_argument("--run", default="v1", help="results/tts_prep/<run>")
    parser.add_argument("--conditions", default=",".join(CONDITIONS))
    parser.add_argument("--audio", action="store_true", help="also synthesize and transcribe")
    parser.add_argument("--audio-conditions", default=",".join(AUDIO_CONDITIONS))
    parser.add_argument("--providers", default="elevenlabs,openai")
    parser.add_argument("--score-manual", action="store_true", help="score manual/ratings.csv")
    args = parser.parse_args(argv)

    conditions = [c for c in args.conditions.split(",") if c]
    audio_conditions = [c for c in args.audio_conditions.split(",") if c]
    unknown = set(conditions + audio_conditions) - set(CONDITIONS)
    if unknown:
        parser.error(f"unknown conditions: {', '.join(sorted(unknown))}")
    orchestrator = Orchestrator.from_environment()
    config = orchestrator.config
    out = config.path("results") / "tts_prep" / args.run
    if args.score_manual:
        score_manual(out)
        print((out / "manual_summary.md").read_text(encoding="utf-8"))
        return 0

    preparers = build_preparers(orchestrator, list(dict.fromkeys(conditions + audio_conditions)))
    cases = load_cases()
    rows = [
        run_case(case, name, preparers[name])
        for case in cases
        for name in conditions
        if name in preparers
    ]
    table = summarize(rows, conditions, config.llm.pricing, config.tts.elevenlabs.usd_per_1k_chars)
    write_report(out, rows, table)
    print((out / "summary.md").read_text(encoding="utf-8"))

    if args.audio:
        providers = build_tts_providers(config, args.providers.split(","))
        chosen = {n: preparers[n] for n in audio_conditions if n in preparers}
        audio_rows = run_audio(orchestrator, cases, chosen, providers, out)
        write_audio_report(out, audio_rows, summarize_audio(audio_rows))
        write_manual_sheet(out, audio_rows)
        print((out / "audio.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
