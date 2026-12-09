"""Configuration: secrets from the environment / .env, everything else from configs/app.yaml."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_project_root(start: Path | None = None) -> Path:
    """Nearest ancestor containing configs/app.yaml (or LINGUASIMPLE_ROOT if set)."""
    if env_root := os.environ.get("LINGUASIMPLE_ROOT"):
        return Path(env_root)
    here = (start or Path.cwd()).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "configs" / "app.yaml").is_file():
            return candidate
    # Fall back to the source checkout layout: <root>/src/linguasimple/core/settings.py
    return Path(__file__).resolve().parents[3]


class Secrets(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: SecretStr | None = None
    elevenlabs_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None  # GEMINI_API_KEY: Gemini TTS for Hebrew


class ModelSpec(BaseModel):
    id: str
    params: dict[str, Any] = Field(default_factory=dict)


class ModelPrice(BaseModel):
    input: float  # USD per 1M input tokens
    output: float  # USD per 1M output tokens


class LLMConfig(BaseModel):
    models: dict[str, ModelSpec]
    timeout_s: float = 120
    max_retries: int = 3
    cache_enabled: bool = True
    pricing: dict[str, ModelPrice] = Field(default_factory=dict)

    def model(self, role: str) -> ModelSpec:
        return self.models[role]


class CLTSConfig(BaseModel):
    default_strategy: str = "direct"
    max_refinements: int = 2


class ElevenLabsConfig(BaseModel):
    model_id: str
    output_format: str = "mp3_44100_128"
    voice_id: str  # one multilingual voice for Hebrew and English
    # Send language_code (he/en) with each request. ElevenLabs ignores codes a model does not
    # support, so this is safe to leave on.
    send_language_code: bool = True
    usd_per_1k_chars: float | None = None  # for cost estimates in evaluation (billed per char)


class OpenAITTSConfig(BaseModel):
    model: str
    voice: str  # one voice for Hebrew and English
    usd_per_minute: float | None = None  # for cost estimates (billed per audio token)


class GeminiTTSConfig(BaseModel):
    """Gemini API speech generation (generateContent with an AUDIO response)."""

    model: str = "gemini-3.8-flash-tts"
    voice: str = "Kore"  # prebuilt voice name
    # Delivery style, sent only in the structured `speech_metadata` field, never in the text
    # (the docs warn that instructions in the text may be read aloud). None = not sent.
    style: str | None = None
    # Whether the model accepts `speech_metadata` on a part (documented for the 3.8 models,
    # 3.1 preview rejects it). When false, `style` is ignored and a warning is logged, and
    # there is no pace control.
    style_supported: bool = True
    language_code: str | None = None  # speechConfig.languageCode; he-IL is not in the list
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout_s: float = 60
    max_retries: int = 3  # on 429 / 5xx / timeouts, exponential backoff (Retry-After honored)
    backoff_s: float = 1.0
    # Longest wait for one retry; a longer server-requested delay (RetryInfo) fails at once,
    # so the app falls back instead of hanging. The evaluation raises it.
    max_backoff_s: float = 30.0
    sample_rate: int = 24_000  # of raw L16 PCM responses (wrapped into WAV)
    # Cost estimate: audio output tokens (25 per second) at this price per 1M tokens.
    usd_per_1m_audio_tokens: float | None = None
    audio_tokens_per_second: float = 25


class TTSConfig(BaseModel):
    preferred_provider: str = "elevenlabs"
    # Provider for Hebrew speech (None = preferred_provider). See configs/app.yaml for why.
    hebrew_provider: Literal["elevenlabs", "openai", "gemini"] | None = None
    # Used when the Hebrew provider fails (API error, timeout, rate limit) or has no key.
    # None = no fallback: the error is reported and the text is still shown.
    hebrew_fallback: Literal["elevenlabs", "openai"] | None = None
    elevenlabs: ElevenLabsConfig
    openai: OpenAITTSConfig
    gemini: GeminiTTSConfig = Field(default_factory=GeminiTTSConfig)


class PathsConfig(BaseModel):
    cache_dir: str = ".cache"
    prompts_dir: str = "configs/prompts"
    glossary: str = "configs/glossary.json"


class LocalASRModel(BaseModel):
    repo: str
    revision: str


class ASRConfig(BaseModel):
    model: str = "gpt-transcribe"
    hebrew: str = "api"  # ivrit | api
    hebrew_local: str = "ivrit"  # key in `local` used for Hebrew
    live_hebrew: str = "api"  # ivrit | api: Hebrew in the real-time voice agent
    device: str = "auto"
    compute_type: str = "auto"
    beam_size: int = 1
    local: dict[str, LocalASRModel] = Field(default_factory=dict)
    # Hebrew transcripts: respell homophones (אם/עם, לא/לו, וקדומה -> וכדומה) from context with
    # DictaBERT (hebrew.homophones); needs the `morph` extra, else off.
    hebrew_homophones: Literal["off", "correct"] = "correct"
    homophone_margin: float = 6.0  # log-probability gain needed to change a word
    # Hebrew transcripts: number words written as numbers ("בשבע וחצי" -> "ב-7:30"; hebrew.itn)
    hebrew_itn: bool = True


class NLUConfig(BaseModel):
    model_role: str = "mini"
    prompt_version: str = "1"  # configs/prompts/nlu*.yaml


class HebrewConfig(BaseModel):
    morphology: str = "dictabert"  # dictabert | off
    dictabert_revision: str = "7b1256fc0846e22d1af431eae299e2dcecee2778"


class PinnedModel(BaseModel):
    repo: str
    revision: str


class RenikudConfig(BaseModel):
    """notmax123/RenikudPlus: Hebrew G2P (letters -> IPA with stress), ONNX."""

    repo: str = "notmax123/RenikudPlus"  # Apache-2.0
    revision: str = "679c56ca449d41873fb8ff7711ddf7563d28198f"  # pinned: reviewed wrapper code
    model_file: str = "model_int8.onnx"  # or model.onnx (fp32, 1.2 GB; card: 86.2 vs 85.9)
    wrapper_file: str = "renikud_onnx.py"
    # Gender conditioning: who speaks (first person: אני רוצה / רוצָה) and who is addressed
    # (את / אתה). unknown lets the model decide from context.
    speaker_gender: Literal["unknown", "male", "female"] = "unknown"
    listener_gender: Literal["unknown", "male", "female"] = "unknown"
    # dicta_renikud: when Dicta's reading of a word differs from RenikudPlus's.
    #   dicta:   keep Dicta's nikud (the conflict is reported)
    #   renikud: use the nikud derived from RenikudPlus for that word
    conflict_policy: Literal["dicta", "renikud"] = "renikud"
    # Stress mark (U+05AB, ole) in the speech text: off | targeted (only the words the stress
    # step decided, speech_prep.stress) | non_final (every word RenikudPlus stresses before the
    # last syllable, Hebrew's default) | all.
    stress_marks: Literal["off", "targeted", "non_final", "all"] = "off"


class HomographConfig(BaseModel):
    """Pronunciation dictionary for homographs (speech_prep.homographs), applied after nikud."""

    enabled: bool = True
    lexicon: str = "configs/hebrew/homographs.yaml"


class StressConfig(BaseModel):
    """Words that differ only in stress (speech_prep.stress): decided from part of speech, the
    English source and time words; needs DictaBERT. Reported, and marked with stress_marks."""

    enabled: bool = True
    lexicon: str = "configs/hebrew/stress.yaml"


class HebrewSpeechConfig(BaseModel):
    """Hebrew TTS preprocessing, applied to the validated text just before synthesis."""

    diacritization: Literal["off", "selective", "full"] = "selective"
    # llm = OpenAI model; local = Dicta; renikud = RenikudPlus (nikud derived from its
    # phonemes); dicta_renikud = Dicta nikud checked and stress-marked by RenikudPlus
    backend: Literal["llm", "local", "renikud", "dicta_renikud"] = "llm"
    source_aware: bool = True  # llm backend: also send the source (e.g. English) text
    normalize: bool = True  # numbers, dates, units, acronyms as words (off = baseline)
    model_role: str = "mini"  # key under llm.models for the llm backend
    prompt_version: str = "v1"
    local_model: PinnedModel = PinnedModel(
        repo="dicta-il/dictabert-large-char-menaked",
        revision="4dfc20b94565d7868e1c8c00bf039d38c071a062",
    )
    renikud: RenikudConfig = Field(default_factory=RenikudConfig)
    homographs: HomographConfig = Field(default_factory=HomographConfig)
    # The article hidden after ב/כ/ל (בְּבַיִת "a house" / בַּבַּיִת "the house") from grammar and
    # the English source (speech_prep.articles); needs DictaBERT.
    hidden_article: bool = True
    stress: StressConfig = Field(default_factory=StressConfig)
    max_chars: int = 1500  # longer texts are spoken without nikud (latency)
    latin_acronyms: Literal["spell", "keep"] = "spell"


class CodeSwitchConfig(BaseModel):
    """Words of the other language in an answer (speech_prep.code_switch)."""

    enabled: bool = True
    lexicon: str = "configs/hebrew/code_switching.yaml"
    # Hebrew answers, listed English words: as written, or vocalized Hebrew transliteration
    hebrew_answers: Literal["keep", "transliterate"] = "keep"
    # English answers, listed Hebrew terms: as written, or romanized
    english_answers: Literal["keep", "romanize"] = "romanize"
    # English answers: also romanize unlisted Hebrew words with RenikudPlus (g2p backend)
    romanize_unlisted: bool = False


class SpeechPrepConfig(BaseModel):
    hebrew: HebrewSpeechConfig = Field(default_factory=HebrewSpeechConfig)
    code_switching: CodeSwitchConfig = Field(default_factory=CodeSwitchConfig)


UITab = Literal["ask", "translate_simplify", "live_voice", "research"]


class UIConfig(BaseModel):
    # Which web app tabs to show (the order on screen is fixed). Hidden tabs keep their code.
    tabs: list[UITab] = Field(
        default_factory=lambda: ["ask", "translate_simplify", "live_voice", "research"],
        min_length=1,
    )


class AppConfig(BaseModel):
    llm: LLMConfig
    clts: CLTSConfig = Field(default_factory=CLTSConfig)
    asr: ASRConfig = Field(default_factory=ASRConfig)
    nlu: NLUConfig = Field(default_factory=NLUConfig)
    hebrew: HebrewConfig = Field(default_factory=HebrewConfig)
    speech_prep: SpeechPrepConfig = Field(default_factory=SpeechPrepConfig)
    tts: TTSConfig
    paths: PathsConfig = Field(default_factory=PathsConfig)
    ui: UIConfig = Field(default_factory=UIConfig)
    root: Path = Field(default_factory=Path.cwd, exclude=True)

    def path(self, relative: str) -> Path:
        return (self.root / relative).resolve()


def load_config(path: Path | None = None) -> AppConfig:
    root = find_project_root()
    config_path = path or Path(os.environ.get("LINGUASIMPLE_CONFIG", root / "configs" / "app.yaml"))
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return AppConfig.model_validate({**data, "root": root})


@lru_cache(maxsize=1)
def load_secrets() -> Secrets:
    return Secrets(_env_file=find_project_root() / ".env")  # type: ignore[call-arg]
