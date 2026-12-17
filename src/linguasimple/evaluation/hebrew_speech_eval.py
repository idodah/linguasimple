"""Hebrew speech evaluation: Gemini TTS with and without DictaBERT nikud and RenikudPlus.

    uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1            # text only
    uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 --audio    # + Gemini
    uv run python -m linguasimple.evaluation.hebrew_speech_eval --run v1 --score-manual

Data: eval_data/hebrew_speech/cases.jsonl, the 10 sentences of the specification, each plain
(unvocalized) and vocalized as given. Every case has a gold vocalization of the expected speech
text (numbers, dates and acronyms as words), target words (homographs, gendered forms,
acronyms) and gold IPA with stress for key words. Sentences 4 and 5 share the plain text; the
speaker's gender (male / female) is the only difference, as it would be in the app's settings.

Configurations (speech_prep.hebrew overrides; all but gemini_raw normalize first):
- gemini_raw:              the text as displayed, no preprocessing
- dicta:                   DictaBERT (dictabert-large-char-menaked) full nikud
- renikud:                 nikud derived from RenikudPlus's phonemes
- dicta_renikud:           Dicta nikud, words RenikudPlus reads differently take its reading
- dicta_renikud_keep_dicta (extra): the same, but conflicts keep Dicta's reading
- dicta_renikud_stress     (extra): dicta_renikud + stress marks (U+05AB) on non-final stress;
  the app's default. Only Gemini is sent the marks: the OpenAI voice gets the text without
  them, so for OpenAI this condition sounds like dicta_renikud

Text metrics (summary.md), computed only from the prepared speech text, so they say what the
text tells the TTS engine, not what the engine does with it:
- pronunciation: words whose nikud gives the gold reading (vowels, b/v k/χ p/f, shin/sin;
  speech_prep.g2p.readings_match). A word without nikud does not count as correct.
- homographs: the same, for the target words only.
- stress: target words whose RenikudPlus stress matches the gold (only configurations that
  run RenikudPlus; Dicta does not predict stress). IPA: exact match of RenikudPlus's IPA.
- content: no word lost or digit added (speech_prep.checks) and no fallback;
  normalized: the speech text without nikud equals the gold without nikud.
- given nikud kept (vocalized variants): every mark written in the input is in the output.
- latency per text (models already loaded; load time reported separately), API cost.

Audio (--audio, needs GEMINI_API_KEY and OPENAI_API_KEY): each case passes the app's
validation (the speech gate), each configuration is synthesized with Gemini, transcribed with
the app's Hebrew ASR (WER/CER; it cannot hear which homograph reading was spoken), timed and
costed. manual/ holds a blinded, shuffled rating sheet: pronunciation, homographs, stress,
content and naturalness are rated by ear, then --score-manual. Nothing here invents scores:
the reports contain only what was measured.
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path
from typing import Any

from linguasimple.core.settings import AppConfig, HebrewSpeechConfig, load_config
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import MorphAnalyzer, load_analyzer
from linguasimple.orchestrator import _have, build_diacritizer
from linguasimple.speech_prep.checks import normalization_issues
from linguasimple.speech_prep.g2p import readings_match, stress_from_end
from linguasimple.speech_prep.nikud import has_nikud, merge_given_nikud, strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer, speech_text

DATA = Path("eval_data/hebrew_speech/cases.jsonl")
_DICTA_RENIKUD = {"diacritization": "full", "backend": "dicta_renikud"}
CONDITIONS: dict[str, dict[str, Any]] = {
    "gemini_raw": {"normalize": False, "diacritization": "off"},
    "dicta": {"diacritization": "full", "backend": "local"},
    "renikud": {"diacritization": "full", "backend": "renikud", "renikud": {"stress_marks": "off"}},
    "dicta_renikud": {
        **_DICTA_RENIKUD,
        "renikud": {"conflict_policy": "renikud", "stress_marks": "off"},
    },
    "dicta_renikud_keep_dicta": {
        **_DICTA_RENIKUD,
        "renikud": {"conflict_policy": "dicta", "stress_marks": "off"},
    },
    "dicta_renikud_stress": {
        **_DICTA_RENIKUD,
        "renikud": {"conflict_policy": "renikud", "stress_marks": "non_final"},
    },
}
REQUIRED = ["gemini_raw", "dicta", "renikud", "dicta_renikud"]
AUDIO_CONDITIONS = [*REQUIRED, "dicta_renikud_stress"]
_NEEDS: dict[str, tuple[str, ...]] = {
    "local": ("torch", "transformers"),
    "renikud": ("onnxruntime", "numpy"),
    "dicta_renikud": ("torch", "transformers", "onnxruntime", "numpy"),
}
_EDGE = ".,;:!?\"'()"

log = logging.getLogger(__name__)


def load_cases(path: Path = DATA) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def gold_alternatives(token: str) -> list[str]:
    """A gold token may list accepted readings, separated by |."""
    return token.split("|")


def gold_plain(case: dict[str, Any]) -> str:
    """The expected speech text without nikud (first alternative of each token)."""
    return " ".join(strip_nikud(gold_alternatives(t)[0]) for t in case["gold"].split())


def condition_settings(base: HebrewSpeechConfig, name: str) -> HebrewSpeechConfig:
    update = dict(CONDITIONS[name])
    renikud = base.renikud.model_copy(update=update.pop("renikud", {}))
    return base.model_copy(update={"max_chars": 100_000, **update, "renikud": renikud})


def build_preparers(
    config: AppConfig, conditions: list[str], analyzer: MorphAnalyzer | None
) -> dict[str, SpeechPreparer]:
    preparers: dict[str, SpeechPreparer] = {}
    for name in conditions:
        settings = condition_settings(config.speech_prep.hebrew, name)
        missing = [m for m in _NEEDS.get(settings.backend, ()) if not _have(m)]
        if settings.diacritization != "off" and missing:
            print(
                f"skipping {name}: {', '.join(missing)} not installed (uv sync --extra morph "
                "--extra g2p)"
            )
            continue
        cfg = config.model_copy(deep=True)
        cfg.speech_prep.hebrew = settings
        # These backends are local; no LLM or prompts are needed.
        diacritizer = build_diacritizer(cfg, None, None)  # type: ignore[arg-type]
        preparers[name] = SpeechPreparer(settings, analyzer, diacritizer)
    return preparers


def warm_up(preparers: dict[str, SpeechPreparer]) -> dict[str, float]:
    """Load every model once (timed), so per-text latency excludes loading."""
    loads = {}
    for name, preparer in preparers.items():
        start = time.perf_counter()
        preparer.prepare_text("שלום לכולם, זה מבחן.", Lang.HE)
        loads[name] = round(time.perf_counter() - start, 2)
    return loads


def clear_caches(preparer: SpeechPreparer) -> None:
    """Drop memoized model outputs so each timed text runs the models (the plain and the
    vocalized variant of a sentence share the plain text the models see)."""
    d = preparer.diacritizer
    for part in (d, getattr(d, "dicta", None), getattr(d, "g2p", None)):
        if hasattr(part, "clear_cache"):
            part.clear_cache()  # type: ignore[union-attr]
    analyze = getattr(preparer.analyzer, "analyze", None)
    if hasattr(analyze, "cache_clear"):
        analyze.cache_clear()  # type: ignore[union-attr]


def _tokens(text: str) -> list[str]:
    return text.split()


def score_text(case: dict[str, Any], spoken: str, ipa: str | None) -> dict[str, Any]:
    """Text metrics of one prepared speech text against the case's gold."""
    gold_tokens = _tokens(case["gold"])
    spoken_tokens = _tokens(spoken)
    plain = [strip_nikud(t).strip(_EDGE) for t in spoken_tokens]
    gold_plain_tokens = [strip_nikud(gold_alternatives(t)[0]).strip(_EDGE) for t in gold_tokens]
    aligned = plain == gold_plain_tokens
    words: dict[str, bool] = {}
    if aligned:
        for token, gold_token, key in zip(spoken_tokens, gold_tokens, plain, strict=True):
            if not any("א" <= c <= "ת" for c in key):
                continue  # Latin words: not vocalized
            word = token.strip(_EDGE)
            ok = any(readings_match(word, g.strip(_EDGE)) for g in gold_alternatives(gold_token))
            words[f"{len(words)}:{key}"] = ok
    targets = {
        t: any(ok for k, ok in words.items() if k.split(":", 1)[1] == t) for t in case["targets"]
    }
    stress: dict[str, bool] = {}
    ipa_exact: dict[str, bool] = {}
    if ipa:
        ipa_tokens = [t.strip(_EDGE) for t in _tokens(ipa)]
        if len(ipa_tokens) == len(plain):
            for word, gold_ipa in case["ipa"].items():
                if word in plain:
                    got = ipa_tokens[plain.index(word)]
                    stress[word] = stress_from_end(got) == stress_from_end(gold_ipa)
                    ipa_exact[word] = got == gold_ipa
    return {
        "aligned": aligned,
        "words": words,
        "targets": targets if aligned else dict.fromkeys(case["targets"], False),
        "stress": stress,
        "ipa_exact": ipa_exact,
        "normalized": " ".join(plain) == " ".join(gold_plain_tokens),
    }


def run_case(
    case: dict[str, Any], name: str, preparer: SpeechPreparer, analyzer: MorphAnalyzer | None
) -> dict[str, Any]:
    clear_caches(preparer)
    start = time.perf_counter()
    spoken, report = preparer.prepare_text(
        case["display"], Lang.HE, case["source"], Lang.EN, case.get("speaker_gender")
    )
    seconds = time.perf_counter() - start
    scores = score_text(case, spoken, report.ipa)
    given_kept: bool | None = None
    if has_nikud(case["display"]) and has_nikud(spoken):
        given = (
            speech_text(case["display"], Lang.HE, analyzer, preparer.config.latin_acronyms)
            if preparer.config.normalize
            else case["display"]
        )
        same_letters = strip_nikud(given).split() == strip_nikud(spoken).split()
        given_kept = merge_given_nikud(given, spoken)[1] == 0 if same_letters else None
    return {
        "id": case["id"],
        "sentence": case["sentence"],
        "variant": case["variant"],
        "category": case["category"],
        "condition": name,
        "display": case["display"],
        "speaker_gender": case.get("speaker_gender"),
        "spoken": spoken,
        "ipa": report.ipa,
        "seconds": round(seconds, 4),
        "normalize_s": report.latency_s.get("normalize", 0.0),
        "nikud_s": report.latency_s.get("diacritize", 0.0),
        "diacritization": report.diacritization,
        "backend": report.backend,
        "model": report.model,
        "fallback": report.fallback,
        "failures": report.validation_failures,
        "conflicts": report.pronunciation_conflicts,
        "given_kept": given_kept,
        "content_ok": not report.validation_failures
        and not normalization_issues(case["display"], spoken),
        "api_calls": len(report.calls),
        **scores,
    }


def _rate(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def summarize(rows: list[dict[str, Any]], conditions: list[str]) -> list[dict[str, Any]]:
    table = []
    for name in conditions:
        for variant in ("plain", "vocalized", "all"):
            group = [r for r in rows if r["condition"] == name and variant in (r["variant"], "all")]
            if not group:
                continue
            words = [v for r in group for v in r["words"].values()]
            table.append(
                {
                    "condition": name,
                    "variant": variant,
                    "cases": len(group),
                    "pronunciation": _rate(words),
                    "words": len(words),
                    "homographs": _rate([v for r in group for v in r["targets"].values()]),
                    "targets": sum(len(r["targets"]) for r in group),
                    "stress": _rate([v for r in group for v in r["stress"].values()]),
                    "ipa_exact": _rate([v for r in group for v in r["ipa_exact"].values()]),
                    "content_ok": _rate([r["content_ok"] for r in group]),
                    "normalized": _rate([r["normalized"] for r in group]),
                    "given_kept": _rate(
                        [r["given_kept"] for r in group if r["given_kept"] is not None]
                    ),
                    "conflicts": sum(len(r["conflicts"]) for r in group),
                    "no_model": sum(r["diacritization"] == "given" for r in group),
                    "mean_ms": 1000 * sum(r["seconds"] for r in group) / len(group),
                    "normalize_ms": 1000 * sum(r["normalize_s"] for r in group) / len(group),
                    "nikud_ms": 1000 * sum(r["nikud_s"] for r in group) / len(group),
                    "api_calls": sum(r["api_calls"] for r in group),
                }
            )
    return table


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x:.0%}"


def write_report(
    out: Path, rows: list[dict[str, Any]], table: list[dict[str, Any]], loads: dict[str, float]
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    lines = [
        "# Hebrew speech evaluation (text)",
        "",
        f"{len({r['id'] for r in rows})} cases from `{DATA.as_posix()}` (10 sentences, plain and "
        "vocalized). Measured on this machine (CPU), models loaded before timing. Text metrics "
        "describe the speech text sent to TTS, not the audio. See the module docstring for "
        "definitions. – = not applicable (e.g. no RenikudPlus run, no vocalized input).",
        "",
        "| condition | variant | pronunciation (words) | homographs/targets | stress | IPA exact | "
        "content kept | normalized | given nikud kept | conflicts | no model run | ms/text "
        "(normalize + nikud) | API calls |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in table:
        lines.append(
            f"| {t['condition']} | {t['variant']} | {_pct(t['pronunciation'])} ({t['words']}) | "
            f"{_pct(t['homographs'])} ({t['targets']}) | {_pct(t['stress'])} | "
            f"{_pct(t['ipa_exact'])} | {_pct(t['content_ok'])} | {_pct(t['normalized'])} | "
            f"{_pct(t['given_kept'])} | {t['conflicts']} | {t['no_model']} | "
            f"{t['mean_ms']:.0f} ({t['normalize_ms']:.0f} + {t['nikud_ms']:.0f}) | "
            f"{t['api_calls']} |"
        )
    lines += [
        "",
        "Notes: pronunciation counts only words aligned with the gold; gemini_raw is not "
        "normalized, so sentences 6-8 (digits, acronyms) do not align and are not counted, and "
        "a word without nikud counts as wrong (the TTS engine must guess it; only listening "
        "shows what it does). IPA exact compares RenikudPlus's own reading, before explicit "
        "nikud is merged back, so it can differ from the speech text. "
        "Gold vocalizations and IPA were written for this suite and should be checked by a "
        "native speaker; 10 sentences are too few for significance.",
    ]
    lines += ["", "Model load (first text, includes download check): "]
    lines += [f"- {name}: {s:.1f} s" for name, s in loads.items()]
    lines += ["", "## Speech text per case", "", "| case | condition | speech text | wrong words |"]
    lines.append("|---|---|---|---|")
    for r in rows:
        wrong = ", ".join(k.split(":", 1)[1] for k, ok in r["words"].items() if not ok) or "–"
        if not r["aligned"]:
            wrong = "(not aligned with gold)"
        lines.append(f"| {r['id']} | {r['condition']} | {r['spoken']} | {wrong} |")
    conflicts = [(r, c) for r in rows for c in r["conflicts"]]
    if conflicts:
        lines += ["", "## Dicta / RenikudPlus conflicts", ""]
        lines += [
            "| case | condition | word | Dicta | RenikudPlus (IPA) | used |",
            "|---|---|---|---|---|---|",
        ]
        for r, c in conflicts:
            lines.append(
                f"| {r['id']} | {r['condition']} | {c['word']} | {c['dicta']} | "
                f"{c['renikud']} ({c['ipa']}) | {c['chosen']} |"
            )
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def audio_cases(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cases in the shape tts_prep_eval.run_audio expects."""
    out = []
    for case in cases:
        gold = {
            strip_nikud(gold_alternatives(t)[0]).strip(_EDGE): gold_alternatives(t)[0]
            for t in case["gold"].split()
        }
        targets = {t: str(gold.get(t) or t).strip(_EDGE) for t in case["targets"]}
        out.append({**case, "speech_plain": gold_plain(case), "targets": targets})
    return out


def main(argv: list[str] | None = None) -> int:
    from linguasimple.evaluation import tts_prep_eval as tts_eval
    from linguasimple.orchestrator import use_system_tls

    parser = argparse.ArgumentParser(description="Hebrew speech evaluation (Gemini TTS)")
    parser.add_argument("--run", default="v1", help="results/hebrew_speech/<run>")
    parser.add_argument("--conditions", default=",".join(CONDITIONS))
    parser.add_argument("--audio", action="store_true", help="also synthesize and transcribe")
    parser.add_argument("--audio-conditions", default=",".join(AUDIO_CONDITIONS))
    parser.add_argument("--providers", default="gemini", help="e.g. gemini,openai")
    parser.add_argument("--fresh", action="store_true", help="synthesize again, no TTS cache")
    parser.add_argument("--score-manual", action="store_true", help="score manual/ratings.csv")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    use_system_tls()

    conditions = [c for c in args.conditions.split(",") if c]
    audio_conditions = [c for c in args.audio_conditions.split(",") if c]
    unknown = set(conditions + audio_conditions) - set(CONDITIONS)
    if unknown:
        parser.error(f"unknown conditions: {', '.join(sorted(unknown))}")
    config = load_config()
    out = config.path("results") / "hebrew_speech" / args.run
    if args.score_manual:
        tts_eval.score_manual(out)
        print((out / "manual_summary.md").read_text(encoding="utf-8"))
        return 0

    analyzer = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
    needed = list(dict.fromkeys(conditions + audio_conditions))
    preparers = build_preparers(config, needed, analyzer)
    loads = warm_up(preparers)
    cases = load_cases()
    rows = [
        run_case(case, name, preparers[name], analyzer)
        for case in cases
        for name in conditions
        if name in preparers
    ]
    write_report(out, rows, summarize(rows, conditions), loads)
    print((out / "summary.md").read_text(encoding="utf-8").split("## Speech text")[0])

    if args.audio:
        from linguasimple.orchestrator import Orchestrator

        # Batch run: waiting out a per-minute rate limit is fine here (the app fails faster).
        config.tts.gemini.max_backoff_s = 120
        orchestrator = Orchestrator.from_environment(config)
        providers = tts_eval.build_tts_providers(
            config, args.providers.split(","), use_cache=not args.fresh
        )
        if not providers:
            print("no TTS provider available (set GEMINI_API_KEY in .env)")
            return 1
        chosen = {n: preparers[n] for n in audio_conditions if n in preparers}
        audio_rows = tts_eval.run_audio(orchestrator, audio_cases(cases), chosen, providers, out)
        tts_eval.write_audio_report(out, audio_rows, tts_eval.summarize_audio(audio_rows))
        print((out / "audio.md").read_text(encoding="utf-8"))
        failed = [r for r in audio_rows if "error" in r]
        if failed:
            # The rating sheet is never overwritten once written, so it waits for a complete
            # run. Synthesized clips are cached: rerunning only requests the missing ones.
            print(
                f"{len(failed)} clips failed (first: {failed[0]['error'][:200]}); rating sheet "
                "not written. Rerun the same command to fill in the missing clips."
            )
        else:
            tts_eval.write_manual_sheet(out, audio_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
