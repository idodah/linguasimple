"""Wires providers, strategies, validation and TTS. Code, not a model, decides each step."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from linguasimple.agent.explain import ExplainAgent
from linguasimple.agent.glossary import Glossary
from linguasimple.clts.prompts import PromptRegistry
from linguasimple.clts.strategies import StrategyContext
from linguasimple.core.gate import SpeakableText, SpeechGateError, ValidatedOutput
from linguasimple.core.settings import AppConfig, Secrets, load_config, load_secrets
from linguasimple.core.types import CLTSRequest, Lang
from linguasimple.hebrew.homophones import Corrector, build_corrector, correct_transcript
from linguasimple.hebrew.itn import itn_transcript
from linguasimple.hebrew.morphology import DictaBertAnalyzer, MorphAnalyzer, load_analyzer
from linguasimple.nlu.llm_nlu import LLMNLU
from linguasimple.providers.asr import (
    ASRProvider,
    FasterWhisperASR,
    OpenAIASR,
    RoutedASR,
    Transcript,
)
from linguasimple.providers.llm import Cache, LLMClient, OpenAILLM
from linguasimple.providers.tts import (
    AudioResult,
    ElevenLabsTTS,
    FallbackTTS,
    GeminiTTS,
    OpenAITTS,
    RoutedTTS,
    TTSProvider,
)
from linguasimple.speech_prep.code_switch import CodeSwitchLexicon, romanize_g2p
from linguasimple.speech_prep.g2p import RenikudG2P
from linguasimple.speech_prep.homographs import HomographResolver
from linguasimple.speech_prep.nikud import Diacritizer, LLMDiacritizer, LocalDiacritizer
from linguasimple.speech_prep.prepare import SpeechPreparer
from linguasimple.speech_prep.pronunciation import DictaRenikudDiacritizer, RenikudDiacritizer
from linguasimple.speech_prep.stress import StressLexicon
from linguasimple.validation.judge import Judge, TransliterationCheck
from linguasimple.validation.pipeline import CLTSPipeline, Outcome, Reviser, Validator

log = logging.getLogger(__name__)


def use_system_tls() -> None:
    """Use the OS certificate store (needed behind TLS-inspecting proxies or antivirus)."""
    # Windows without Developer Mode cannot symlink; the HF cache copies instead. Not an error.
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    if os.environ.get("LINGUASIMPLE_SYSTEM_TLS", "1") == "1":
        import truststore

        truststore.inject_into_ssl()


def build_asr(config: AppConfig, api: ASRProvider, cache: Cache | None) -> ASRProvider:
    """Hebrew goes to the local ivrit.ai model when configured and installed; else the API."""
    if config.asr.hebrew != "ivrit":
        return api
    try:
        import faster_whisper  # noqa: F401  # pyright: ignore[reportMissingImports]
    except ImportError:
        log.warning(
            "ivrit.ai ASR disabled: install with `uv sync --extra asr`; using the API for Hebrew"
        )
        return api
    spec = config.asr.local[config.asr.hebrew_local]
    hebrew = FasterWhisperASR(
        spec.repo,
        spec.revision,
        config.asr.device,
        config.asr.compute_type,
        config.asr.beam_size,
        cache,
    )
    return RoutedASR(hebrew, api)


def make_tts(
    name: str, config: AppConfig, secrets: Secrets, client: Any, cache: Cache | None
) -> TTSProvider | None:
    """One provider by name. Gemini needs GEMINI_API_KEY (None without it); ElevenLabs needs
    ELEVENLABS_API_KEY (OpenAI without it)."""
    if name == "gemini":
        if secrets.gemini_api_key is None:
            log.warning("Gemini TTS needs GEMINI_API_KEY (in .env); not used")
            return None
        return GeminiTTS(secrets.gemini_api_key.get_secret_value(), config.tts.gemini, cache)
    if name == "elevenlabs" and secrets.elevenlabs_api_key is not None:
        key = secrets.elevenlabs_api_key.get_secret_value()
        return ElevenLabsTTS(key, config.tts.elevenlabs, cache)
    return OpenAITTS(client, config.tts.openai, cache)


def build_tts(config: AppConfig, secrets: Secrets, client: Any, cache: Cache | None) -> TTSProvider:
    """The preferred provider, with Hebrew routed to `tts.hebrew_provider` when set, backed by
    `tts.hebrew_fallback` (used when the Hebrew provider fails or has no API key)."""

    def make(name: str) -> TTSProvider | None:
        return make_tts(name, config, secrets, client, cache)

    default = make(config.tts.preferred_provider) or make("openai")
    assert default is not None
    if config.tts.hebrew_provider is None:
        return default
    hebrew = make(config.tts.hebrew_provider)
    fallback = make(config.tts.hebrew_fallback) if config.tts.hebrew_fallback else None
    if hebrew is None:
        hebrew = fallback or default
        log.warning("Hebrew TTS: %s unavailable; using %s", config.tts.hebrew_provider, hebrew.name)
    elif fallback is not None and fallback.name != hebrew.name:
        hebrew = FallbackTTS(hebrew, fallback)
    if hebrew.name == default.name and not isinstance(hebrew, FallbackTTS):
        return default
    return RoutedTTS(default, {Lang.HE: hebrew})


def _have(*modules: str) -> bool:
    import importlib.util

    return all(importlib.util.find_spec(m) is not None for m in modules)


def build_diacritizer(
    config: AppConfig, llm: LLMClient, prompts: PromptRegistry
) -> Diacritizer | None:
    """The configured Hebrew nikud backend. Missing optional packages degrade it, with a
    warning: dicta_renikud -> local (Dicta only) or renikud; local -> llm; renikud -> llm."""
    settings = config.speech_prep.hebrew
    if settings.diacritization == "off":
        return None
    dicta: Diacritizer | None = None
    if settings.backend in ("local", "dicta_renikud"):
        if _have("torch", "transformers"):
            dicta = LocalDiacritizer(settings.local_model.repo, settings.local_model.revision)
        else:
            log.warning("Dicta nikud needs `uv sync --extra morph`")
    g2p: RenikudG2P | None = None
    if settings.backend in ("renikud", "dicta_renikud"):
        if _have("onnxruntime", "numpy"):
            g2p = RenikudG2P(settings.renikud)
        else:
            log.warning("RenikudPlus needs `uv sync --extra g2p`")
    stress = settings.renikud.stress_marks
    if stress == "targeted":  # written by the stress step, not by the nikud backend
        stress = "off"
    if dicta is not None and g2p is not None:
        policy = settings.renikud.conflict_policy
        return DictaRenikudDiacritizer(dicta, g2p, policy, stress)
    if g2p is not None:
        return RenikudDiacritizer(g2p, stress)
    if dicta is not None:
        return dicta
    if settings.backend != "llm":
        log.warning("speech_prep backend %s unavailable; using the LLM backend", settings.backend)
    return LLMDiacritizer(
        llm,
        prompts.get("speech", settings.prompt_version),
        config.llm.model(settings.model_role),
    )


def build_homographs(config: AppConfig) -> HomographResolver | None:
    """The homograph pronunciation dictionary, if enabled (speech_prep.hebrew.homographs)."""
    settings = config.speech_prep.hebrew.homographs
    if not settings.enabled:
        return None
    return HomographResolver.load(config.path(settings.lexicon))


def build_stress(config: AppConfig, morph: MorphAnalyzer | None) -> StressLexicon | None:
    """The stress-pair list, if enabled and DictaBERT is available."""
    settings = config.speech_prep.hebrew.stress
    if not settings.enabled or morph is None:
        return None
    return StressLexicon.load(config.path(settings.lexicon))


def homograph_nikud(
    homographs: HomographResolver, morph: MorphAnalyzer | None
) -> Callable[[str, str, Lang], str]:
    """Plain Hebrew -> the same text with nikud on dictionary homographs, chosen from the
    source (for the judge: הספר ספר -> הַסַּפָּר סָפַר when the English says "barber counted")."""

    def vocalize(text: str, source: str, source_lang: Lang) -> str:
        return homographs.resolve(text, "", source, source_lang, analyzer=morph)[0]

    return vocalize


def build_code_switch(config: AppConfig) -> CodeSwitchLexicon | None:
    """The code-switching pronunciation dictionary, if enabled."""
    settings = config.speech_prep.code_switching
    return CodeSwitchLexicon.load(config.path(settings.lexicon)) if settings.enabled else None


@dataclass
class PipelineResult:
    outcome: Outcome
    speakable: SpeakableText | None = None
    audio: AudioResult | None = None
    tts_error: str | None = None


def build_homophones(config: AppConfig, morph: MorphAnalyzer | None) -> Corrector | None:
    """Homophone respelling for Hebrew transcripts, when enabled and DictaBERT is available."""
    if config.asr.hebrew_homophones == "off" or not isinstance(morph, DictaBertAnalyzer):
        return None
    path = config.path("configs/hebrew/homophones.yaml")
    return build_corrector(morph, path, config.asr.homophone_margin)


class Orchestrator:
    def __init__(
        self,
        config: AppConfig,
        llm: LLMClient,
        tts: TTSProvider | None,
        asr: ASRProvider | None = None,
        morph: MorphAnalyzer | None = None,
        judge_enabled: bool = True,
    ) -> None:
        self.config = config
        self.prompts = PromptRegistry(config.path(config.paths.prompts_dir))
        self._llm = llm
        self.tts = tts
        self.asr = asr
        self.morph = morph
        self.homophones = build_homophones(config, morph)
        self.nlu = LLMNLU(
            llm, self.prompts, config.llm.model(config.nlu.model_role), config.nlu.prompt_version
        )
        self.explainer = ExplainAgent(
            llm, Glossary(config.path(config.paths.glossary)), config.llm.model("generation")
        )
        ctx = StrategyContext(llm=llm, prompts=self.prompts, model=config.llm.model("generation"))
        judge = Judge(llm, self.prompts, config.llm.model("judge")) if judge_enabled else None
        homographs = build_homographs(config)
        self.pipeline = CLTSPipeline(
            strategy_ctx=ctx,
            validator=Validator(
                judge,
                morph,
                TransliterationCheck(llm, self.prompts, config.llm.model("judge"))
                if judge_enabled
                else None,
                vocalize=homograph_nikud(homographs, morph) if homographs else None,
                hints=homographs.lexicon.translation_hints if homographs else None,
            ),
            reviser=Reviser(llm, self.prompts, config.llm.model("generation")),
            max_refinements=config.clts.max_refinements,
        )
        diacritizer = build_diacritizer(config, llm, self.prompts)
        g2p = getattr(diacritizer, "g2p", None)  # RenikudPlus backends: romanizes Hebrew words
        switching = config.speech_prep.code_switching
        romanize = switching.romanize_unlisted and g2p is not None
        languages = {Lang.HE} if switching.hebrew_answers == "transliterate" else set()
        if switching.english_answers == "romanize":
            languages.add(Lang.EN)
        self.speech = SpeechPreparer(
            config.speech_prep.hebrew,
            morph,
            diacritizer,
            homographs=homographs,
            code_switch=build_code_switch(config),
            romanize=romanize_g2p(g2p) if romanize else None,
            code_switch_languages=frozenset(languages),
            stress=build_stress(config, morph),
            g2p=g2p,
        )

    @classmethod
    def from_environment(
        cls, config: AppConfig | None = None, secrets: Secrets | None = None
    ) -> Orchestrator:
        use_system_tls()
        import diskcache
        import openai

        config = config or load_config()
        secrets = secrets or load_secrets()
        if secrets.openai_api_key is None:
            raise RuntimeError("OPENAI_API_KEY is not set (put it in .env)")
        cache: Cache | None = None
        if config.llm.cache_enabled:
            cache = diskcache.Cache(str(config.path(config.paths.cache_dir)))
        client = openai.OpenAI(
            api_key=secrets.openai_api_key.get_secret_value(),
            timeout=config.llm.timeout_s,
            max_retries=config.llm.max_retries,
        )
        llm = OpenAILLM(client, cache=cache, pricing=config.llm.pricing)

        tts = build_tts(config, secrets, client, cache)
        asr = build_asr(config, OpenAIASR(client, config.asr.model, cache), cache)
        morph = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
        return cls(config, llm, tts, asr, morph)

    def preload(self) -> None:
        """Load local models now rather than on the first request that needs them."""
        if isinstance(self.morph, DictaBertAnalyzer):
            self.morph.load()
        if isinstance(self.asr, RoutedASR):
            self.asr.hebrew.load()
        diacritizer = self.speech.diacritizer
        if isinstance(diacritizer, DictaRenikudDiacritizer):
            if isinstance(diacritizer.dicta, LocalDiacritizer):
                diacritizer.dicta.load()
            diacritizer.g2p.load()
        elif isinstance(diacritizer, RenikudDiacritizer):
            diacritizer.g2p.load()
        elif isinstance(diacritizer, LocalDiacritizer):
            diacritizer.load()

    def transcribe(self, audio: Path | bytes, language: Lang | None = None) -> Transcript:
        if self.asr is None:
            raise RuntimeError("no ASR provider configured")
        return self.postprocess_transcript(self.asr.transcribe(audio, language))

    def postprocess_transcript(self, transcript: Transcript) -> Transcript:
        """Hebrew transcripts: homophones respelled, then number words written as numbers."""
        transcript = correct_transcript(transcript, self.homophones)
        if self.config.asr.hebrew_itn:
            transcript = itn_transcript(transcript)
        return transcript

    def simplify(self, request: CLTSRequest) -> Outcome:
        return self.pipeline.run(request)

    def speak(
        self, validated: ValidatedOutput, speed: float = 1.0
    ) -> tuple[SpeakableText, AudioResult]:
        if self.tts is None:
            raise RuntimeError("no TTS provider configured")
        speakable = self.speech.prepare(validated)  # the last step before synthesis
        return speakable, self.tts.synthesize(speakable, speed=speed)

    def run(self, request: CLTSRequest, speak: bool = True, speed: float = 1.0) -> PipelineResult:
        outcome = self.simplify(request)
        result = PipelineResult(outcome=outcome)
        if not speak:
            return result
        if outcome.validated is None:
            result.tts_error = "Speech blocked: the output failed a critical check."
            return result
        try:
            result.speakable, result.audio = self.speak(outcome.validated, speed)
        except SpeechGateError:
            raise
        except Exception as exc:  # TTS failure must not hide the validated text
            result.tts_error = f"TTS failed: {exc}"
        return result
