"""Wires providers, strategies, validation and TTS. Code, not a model, decides each step."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from linguasimple.agent.explain import ExplainAgent
from linguasimple.agent.glossary import Glossary
from linguasimple.clts.prompts import PromptRegistry
from linguasimple.clts.strategies import StrategyContext
from linguasimple.core.gate import SpeakableText, SpeechGateError, ValidatedOutput
from linguasimple.core.settings import AppConfig, Secrets, load_config, load_secrets
from linguasimple.core.types import CLTSRequest, Lang
from linguasimple.hebrew.morphology import (
    DictaBertAnalyzer,
    MorphAnalyzer,
    agreement_errors,
    load_analyzer,
    simplicity_features,
)
from linguasimple.nlu.llm_nlu import LLMNLU
from linguasimple.providers.asr import (
    ASRProvider,
    FasterWhisperASR,
    OpenAIASR,
    RoutedASR,
    Transcript,
)
from linguasimple.providers.llm import Cache, LLMClient, OpenAILLM
from linguasimple.providers.tts import AudioResult, ElevenLabsTTS, OpenAITTS, TTSProvider
from linguasimple.speech_prep.prepare import prepare_for_speech
from linguasimple.validation.judge import Judge
from linguasimple.validation.pipeline import CLTSPipeline, Outcome, Reviser, Validator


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
        logging.getLogger(__name__).warning(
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


@dataclass
class PipelineResult:
    outcome: Outcome
    speakable: SpeakableText | None = None
    audio: AudioResult | None = None
    tts_error: str | None = None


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
        self.nlu = LLMNLU(llm, self.prompts, config.llm.model(config.nlu.model_role))
        self.explainer = ExplainAgent(
            llm, Glossary(config.path(config.paths.glossary)), config.llm.model("generation")
        )
        ctx = StrategyContext(llm=llm, prompts=self.prompts, model=config.llm.model("generation"))
        judge = Judge(llm, self.prompts, config.llm.model("judge")) if judge_enabled else None
        self.pipeline = CLTSPipeline(
            strategy_ctx=ctx,
            validator=Validator(judge, morph),
            reviser=Reviser(llm, self.prompts, config.llm.model("generation")),
            max_refinements=config.clts.max_refinements,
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

        tts: TTSProvider
        if config.tts.preferred_provider == "elevenlabs" and secrets.elevenlabs_api_key is not None:
            tts = ElevenLabsTTS(
                secrets.elevenlabs_api_key.get_secret_value(), config.tts.elevenlabs, cache
            )
        else:
            tts = OpenAITTS(client, config.tts.openai, cache)
        asr = build_asr(config, OpenAIASR(client, config.asr.model, cache), cache)
        morph = load_analyzer(config.hebrew.morphology, config.hebrew.dictabert_revision)
        return cls(config, llm, tts, asr, morph)

    def preload(self) -> None:
        """Load local models now rather than on the first request that needs them."""
        if isinstance(self.morph, DictaBertAnalyzer):
            self.morph.load()
        if isinstance(self.asr, RoutedASR):
            self.asr.hebrew.load()

    def hebrew_report(self, text: str) -> dict[str, object] | None:
        """Morphology summary of a Hebrew text for the research panel."""
        if self.morph is None:
            return None
        analysis = self.morph.analyze(text)
        return {
            "features": simplicity_features(analysis),
            "entities": [{"text": e.text, "label": e.label} for e in analysis.entities],
            "agreement_errors": [e.message() for e in agreement_errors(analysis)],
        }

    def transcribe(self, audio: Path | bytes, language: Lang | None = None) -> Transcript:
        if self.asr is None:
            raise RuntimeError("no ASR provider configured")
        return self.asr.transcribe(audio, language)

    def simplify(self, request: CLTSRequest) -> Outcome:
        return self.pipeline.run(request)

    def speak(
        self, validated: ValidatedOutput, speed: float = 1.0
    ) -> tuple[SpeakableText, AudioResult]:
        if self.tts is None:
            raise RuntimeError("no TTS provider configured")
        speakable = prepare_for_speech(validated, self.morph)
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
