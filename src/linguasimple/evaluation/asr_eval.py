"""ASR evaluation: ivrit.ai vs vanilla Whisper vs the OpenAI API, clean and with noise.

Run (laptop: small n; cluster: full run, see cluster/asr_eval.sbatch):
    uv run python -m linguasimple.evaluation.asr_eval --n 100 --systems ivrit,whisper,openai \
        --snr clean,10,5 --own-dir data/own_recordings

Writes results/asr/<run>/utterances.jsonl (one row per utterance x system x noise level),
summary.md and summary.json. Every result is cached, so an interrupted run resumes for free.
"""

from __future__ import annotations

import argparse
import io
import json
import random
import time
import wave
import zlib
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from linguasimple.core.settings import AppConfig, load_config, load_secrets
from linguasimple.core.types import Lang
from linguasimple.evaluation.asr_metrics import (
    ErrorCounts,
    add_noise,
    char_errors,
    numeral_recall,
    word_errors,
)
from linguasimple.evaluation.datasets import FLEURS_REVISION, Utterance, fleurs, own_recordings
from linguasimple.providers.asr import SAMPLE_RATE, FasterWhisperASR, OpenAIASR


@dataclass
class Row:
    run: str
    dataset: str
    language: str
    utterance: str
    tags: list[str]
    system: str
    snr: str
    reference: str
    hypothesis: str
    word_errors: int
    words: int
    char_errors: int
    chars: int
    numbers_missed: int
    numbers: int
    audio_s: float
    latency_s: float
    cached: bool
    confidence: float | None
    detected_language: str | None = None  # local models' own language ID (clean audio only)


def wav_bytes(samples: Any) -> bytes:
    import numpy as np

    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
    return buffer.getvalue()


def build_systems(config: AppConfig, names: list[str]) -> dict[str, Any]:
    import diskcache

    cache = diskcache.Cache(str(config.path(config.paths.cache_dir)))
    systems: dict[str, Any] = {}
    for name in names:
        if name in config.asr.local:
            spec = config.asr.local[name]
            systems[name] = FasterWhisperASR(
                spec.repo, spec.revision, config.asr.device, config.asr.compute_type, cache=cache
            )
        elif name == "openai":
            import openai

            key = load_secrets().openai_api_key
            if key is None:
                raise SystemExit("OPENAI_API_KEY is not set; drop 'openai' from --systems")
            client = openai.OpenAI(api_key=key.get_secret_value(), max_retries=5, timeout=120)
            systems[name] = OpenAIASR(client, config.asr.model, cache)
        else:
            raise SystemExit(f"unknown system {name!r}; known: {[*config.asr.local, 'openai']}")
    return systems


def evaluate(
    utterances: list[Utterance], systems: dict[str, Any], snrs: list[str], run: str
) -> list[Row]:
    from faster_whisper import decode_audio  # pyright: ignore[reportMissingImports]

    rows: list[Row] = []
    for i, utt in enumerate(utterances, 1):
        clean = decode_audio(str(utt.audio), sampling_rate=SAMPLE_RATE)
        for snr in snrs:
            seed = zlib.crc32(f"{utt.id}|{snr}".encode())  # stable across runs
            samples = clean if snr == "clean" else add_noise(clean, float(snr), seed=seed)
            for name, system in systems.items():
                detected = None
                if isinstance(system, FasterWhisperASR):
                    transcript = system.transcribe(samples, utt.language)
                    if snr == "clean":
                        detected = system.detect(samples)[0]
                else:
                    transcript = system.transcribe(wav_bytes(samples), utt.language)
                latency = transcript.latency_s
                w = word_errors(utt.reference, transcript.text)
                c = char_errors(utt.reference, transcript.text)
                n = numeral_recall(utt.reference, transcript.text)
                rows.append(
                    Row(
                        run,
                        utt.dataset,
                        utt.language.value,
                        utt.id,
                        list(utt.tags),
                        name,
                        snr,
                        utt.reference,
                        transcript.text,
                        w.errors,
                        w.total,
                        c.errors,
                        c.total,
                        n.errors,
                        n.total,
                        len(clean) / SAMPLE_RATE,
                        latency,
                        transcript.cached,
                        transcript.confidence,
                        detected,
                    )
                )
        print(f"[{i}/{len(utterances)}] {utt.id}", flush=True)
    return rows


def _bootstrap_ci(rows: list[Row], key: str, total: str, seed: int = 0) -> tuple[float, float]:
    """95% CI for a corpus-level error rate, resampling utterances."""
    if len(rows) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    rates = []
    for _ in range(1000):
        sample = [rng.choice(rows) for _ in rows]
        denom = sum(getattr(r, total) for r in sample)
        rates.append(sum(getattr(r, key) for r in sample) / denom if denom else 0.0)
    rates.sort()
    return rates[24], rates[974]


def summarize(rows: list[Row]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str, str], list[Row]] = defaultdict(list)
    for r in rows:
        groups[(r.dataset, r.language, r.snr, r.system)].append(r)
    out = []
    for (dataset, language, snr, system), rs in sorted(groups.items()):
        wer = sum((ErrorCounts(r.word_errors, r.words) for r in rs), ErrorCounts(0, 0))
        cer = sum((ErrorCounts(r.char_errors, r.chars) for r in rs), ErrorCounts(0, 0))
        nums = sum((ErrorCounts(r.numbers_missed, r.numbers) for r in rs), ErrorCounts(0, 0))
        timed = [r for r in rs if not r.cached]
        rtf = sum(r.latency_s for r in timed) / sum(r.audio_s for r in timed) if timed else None
        lo, hi = _bootstrap_ci(rs, "word_errors", "words")
        lid = [r for r in rs if r.detected_language]
        lid_acc = sum(r.detected_language == r.language for r in lid) / len(lid) if lid else None
        out.append(
            {
                "dataset": dataset,
                "language": language,
                "snr": snr,
                "system": system,
                "n": len(rs),
                "wer": round(wer.rate, 4),
                "wer_ci95": [round(lo, 4), round(hi, 4)],
                "cer": round(cer.rate, 4),
                "numeral_recall": round(1 - nums.rate, 4) if nums.total else None,
                "numbers": nums.total,
                "real_time_factor": round(rtf, 3) if rtf is not None else None,
                "language_id_accuracy": round(lid_acc, 3) if lid_acc is not None else None,
            }
        )
    return out


def markdown(summary: list[dict[str, Any]], run: str, notes: list[str]) -> str:
    lines = [f"# ASR evaluation `{run}`", "", *notes, ""]
    lines += [
        "| Dataset | Lang | Noise (SNR dB) | System | n | WER | WER 95% CI | CER | Numeral recall "
        "| RTF | Language ID |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in summary:
        num = "—" if s["numeral_recall"] is None else f"{s['numeral_recall']:.0%} ({s['numbers']})"
        rtf = "—" if s["real_time_factor"] is None else f"{s['real_time_factor']:.2f}"
        lid = s["language_id_accuracy"]
        lid = "—" if lid is None else f"{lid:.0%}"
        lines.append(
            f"| {s['dataset']} | {s['language']} | {s['snr']} | {s['system']} | {s['n']} | "
            f"{s['wer']:.1%} | {s['wer_ci95'][0]:.1%}–{s['wer_ci95'][1]:.1%} | {s['cer']:.1%} | "
            f"{num} | {rtf} | {lid} |"
        )
    lines += [
        "",
        "WER/CER after normalization (no punctuation or nikud; Hebrew digits read as words; "
        "number-word gender ignored). RTF = processing time / audio time (lower is faster); "
        "cached results are excluded from RTF. Language ID = how often the local model's own "
        "language detection names the spoken language (clean audio; transcription itself "
        "always gets the true language as a hint).",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    from linguasimple.orchestrator import use_system_tls

    use_system_tls()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--n", type=int, default=100, help="FLEURS utterances per language")
    p.add_argument("--languages", default="he,en")
    p.add_argument("--systems", default="ivrit,whisper,openai")
    p.add_argument("--snr", default="clean,10,5", help="noise levels: clean and/or SNR in dB")
    p.add_argument("--own-dir", type=Path, help="folder with your recordings + references.tsv")
    p.add_argument("--seed", type=int, default=13)
    p.add_argument("--out", type=Path, default=Path("results/asr"))
    p.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    p.add_argument(
        "--prefetch-only",
        action="store_true",
        help="download the audio and local models, then exit (run on a node with internet)",
    )
    args = p.parse_args(argv)

    config = load_config()
    cache_dir = config.path(config.paths.cache_dir) / "eval"
    utterances: list[Utterance] = []
    for code in args.languages.split(","):
        if args.n > 0:
            utterances += fleurs(Lang(code), args.n, cache_dir, args.seed)
    if args.own_dir:
        utterances += own_recordings(args.own_dir)
    if args.prefetch_only:
        from huggingface_hub import snapshot_download

        for name in args.systems.split(","):
            if name in config.asr.local:
                spec = config.asr.local[name]
                print("model ready:", snapshot_download(spec.repo, revision=spec.revision))
        print(f"audio ready: {len(utterances)} utterances in {cache_dir}")
        return 0
    systems = build_systems(config, args.systems.split(","))
    snrs = args.snr.split(",")
    print(f"{len(utterances)} utterances x {len(systems)} systems x {len(snrs)} noise levels")

    rows = evaluate(utterances, systems, snrs, args.run)
    out = args.out / args.run
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "utterances.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")
    summary = summarize(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    notes = [
        f"- FLEURS test, {args.n} sentences per language (seed {args.seed}, revision "
        f"`{FLEURS_REVISION[:7]}`), own recordings: {'yes' if args.own_dir else 'no'}",
        f"- Systems: {', '.join(getattr(s, 'name', k) for k, s in systems.items())}",
        "- Noise: white noise mixed at the given SNR, fixed seed per utterance",
    ]
    (out / "summary.md").write_text(markdown(summary, args.run, notes), encoding="utf-8")
    print((out / "summary.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
