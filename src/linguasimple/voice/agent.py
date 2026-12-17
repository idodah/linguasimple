"""Real-time voice conversation over LiveKit (optional `voice` extra).

    uv run linguasimple voice console   # talk through this computer's mic and speakers
    uv run linguasimple voice dev       # join rooms on a LiveKit server (Cloud or self-hosted)

The LiveKit agent handles audio transport, voice activity detection, turn-taking and
interruptions. Each user turn goes through conversation.Conversation:
- STT:   the OpenAI API for both languages (asr.live_hebrew: api), or the app's ASR router
         (ivrit.ai locally for Hebrew) with asr.live_hebrew: ivrit
- "LLM": NLU -> simplification -> checks -> judge -> refinement (no free-form chat model)
- TTS:   ElevenLabs (eleven_v3 with the configured voice) or OpenAI, streamed; Hebrew replies
         go to tts.hebrew_provider (Gemini, through the app's own client: voice/gemini_tts.py),
         falling back to tts.hebrew_fallback
Only gate-approved SpeakableText or fixed app messages are spoken (see voice/replies.py).
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import AsyncIterable, AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from livekit import rtc  # pyright: ignore[reportMissingImports]
from livekit.agents import (  # pyright: ignore[reportMissingImports]
    DEFAULT_API_CONNECT_OPTIONS,
    NOT_GIVEN,
    Agent,
    AgentServer,
    AgentSession,
    APIConnectOptions,
    JobContext,
    JobProcess,
    ModelSettings,
    get_job_context,
    llm,
    stt,
    tokenize,
    utils,
)
from livekit.agents import tts as lk_tts  # pyright: ignore[reportMissingImports]
from livekit.agents.language import LanguageCode  # pyright: ignore[reportMissingImports]
from livekit.agents.types import NotGivenOr  # pyright: ignore[reportMissingImports]
from livekit.agents.utils import AudioBuffer  # pyright: ignore[reportMissingImports]

# Plugins must be imported on the main thread (LiveKit registers them at import time), so not
# lazily inside a job: on Windows jobs run in threads.
from livekit.plugins import elevenlabs, openai, silero  # pyright: ignore[reportMissingImports]

from linguasimple.conversation import MAX_SPEED, MIN_SPEED, Conversation, Session
from linguasimple.core.langid import detect_language
from linguasimple.core.settings import AppConfig, Secrets, load_secrets
from linguasimple.core.types import Lang
from linguasimple.orchestrator import Orchestrator, use_system_tls
from linguasimple.providers.asr import ASRProvider, RoutedASR, Transcript
from linguasimple.providers.tts import GeminiTTS
from linguasimple.speech_prep.g2p import strip_stress_marks
from linguasimple.voice.gemini_tts import GeminiLiveKitTTS
from linguasimple.voice.replies import GREETING, voice_reply

log = logging.getLogger(__name__)
CHAT_TOPIC = "lk.chat"


class AppSTT(stt.STT):
    """The app's ASR router as a (non-streaming) LiveKit STT; VAD segments the turns."""

    def __init__(
        self, asr: ASRProvider, postprocess: Callable[[Transcript], Transcript] | None = None
    ) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self._asr = asr
        self._postprocess = postprocess  # Hebrew homophones and numbers (Orchestrator)

    @property
    def model(self) -> str:
        return getattr(self._asr, "name", "app-asr")

    @property
    def provider(self) -> str:
        return "linguasimple"

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions,
    ) -> stt.SpeechEvent:
        wav = rtc.combine_audio_frames(buffer).to_wav_bytes()
        transcript = await asyncio.to_thread(self._asr.transcribe, wav, None)
        if self._postprocess is not None:
            transcript = await asyncio.to_thread(self._postprocess, transcript)
        text = transcript.text.strip()
        lang = transcript.language or detect_language(text) or Lang.EN
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[
                stt.SpeechData(
                    language=LanguageCode(lang.value),
                    text=text,
                    confidence=transcript.confidence or 0.0,
                )
            ],
        )


class PipelineOnlyLLM(llm.LLM):
    """AgentSession only replies when an LLM is set. Replies come from LinguaAgent.llm_node
    (the app pipeline), so this one must never be asked to chat."""

    @property
    def model(self) -> str:
        return "linguasimple-pipeline"

    def chat(self, **kwargs: Any) -> llm.LLMStream:
        raise RuntimeError("LinguaAgent.llm_node replaces the chat model")


class LinguaAgent(Agent):
    def __init__(self, orchestrator: Orchestrator, voice: VoiceTTS) -> None:
        super().__init__(instructions="Replies come from the LinguaSimple pipeline.")
        self._orchestrator = orchestrator
        self._conversation = Conversation(orchestrator)
        self._state = Session()
        self._voice = voice
        self._language: Lang | None = None  # language of the reply being spoken
        self._display: str | None = None  # its transcript, when it differs from the speech

    async def on_enter(self) -> None:
        self.session.say(GREETING)

    # None means "no reply"; LiveKit accepts it, but its signature lists str and None separately.
    async def llm_node(  # pyright: ignore[reportIncompatibleMethodOverride]
        self, chat_ctx: llm.ChatContext, tools: list[Any], model_settings: ModelSettings
    ) -> str | None:
        message = _last_user_text(chat_ctx)
        if not message:
            return None
        turn = await asyncio.to_thread(self._conversation.handle, self._state, message, None, False)
        # Speech preparation may call the nikud model: keep it off the audio event loop.
        reply = await asyncio.to_thread(
            voice_reply, turn, self._state, message, self._orchestrator.speech
        )
        if reply.chat:
            await _post_to_chat(reply.chat)
        self._voice.set_speed(self._state.speed)
        self._language = reply.language
        self._display = reply.display
        if reply.language is not None:
            self._voice.set_language(reply.language)
        return reply.speak

    async def transcription_node(  # pyright: ignore[reportIncompatibleMethodOverride]
        self, text: AsyncIterable[Any], model_settings: ModelSettings
    ) -> AsyncIterator[Any]:
        """The transcript shows a result as written (display_text), not the nikud and
        spelled-out numbers the voice reads; fixed messages are shown as spoken."""
        async for chunk in display_transcript(self._display, text):
            yield chunk

    async def tts_node(  # pyright: ignore[reportIncompatibleMethodOverride]
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterator[rtc.AudioFrame]:
        """Hebrew replies go to tts.hebrew_provider (Gemini, with an OpenAI fallback); the rest,
        and fixed messages such as the greeting, to the session TTS."""
        plugin = self._voice.routed(self._language)
        if not self._voice.stress_marks(self._language):
            text = without_stress_marks(text)
        if plugin is None:
            frames = Agent.default.tts_node(self, text, model_settings)
        else:
            frames = synthesize_with(plugin, text, self.session.conn_options.tts_conn_options)
        async for frame in frames:
            yield frame


async def without_stress_marks(text: AsyncIterable[str]) -> AsyncIterator[str]:
    """`text` without stress marks, for a voice that is not sent them."""
    async for chunk in text:
        yield strip_stress_marks(chunk)


async def display_transcript(display: str | None, text: AsyncIterable[Any]) -> AsyncIterator[Any]:
    """`text` (the spoken chunks) unchanged, or, with `display`, that text instead."""
    if display is None:
        async for chunk in text:
            yield chunk
        return
    yield display
    async for _ in text:  # consume the spoken chunks so the pipeline is not held up
        pass


def _last_user_text(chat_ctx: llm.ChatContext) -> str | None:
    for item in reversed(chat_ctx.items):
        if isinstance(item, llm.ChatMessage) and item.role == "user":
            return (item.text_content or "").strip() or None
    return None


async def _post_to_chat(text: str) -> None:
    try:
        room = get_job_context().room
        await room.local_participant.send_text(text, topic=CHAT_TOPIC)
    except Exception:  # console mode has no room participants to show it to
        log.info("chat: %s", text)


@dataclass
class _Voice:
    tts: Any  # a LiveKit TTS plugin
    set_speed: Callable[[float], None]
    set_language: Callable[[Lang], None]
    # Sent the stress marks of speech preparation: only Gemini (its client applies
    # tts.gemini.stress_marks; its OpenAI fallback removes them itself).
    stress_marks: bool = False


class _OpenAIVoice(openai.TTS):
    """LiveKit's OpenAI TTS, without stress marks: as the Gemini fallback it gets the same
    text as Gemini, one sentence at a time (the adapter does not stream)."""

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> Any:
        return super().synthesize(strip_stress_marks(text), conn_options=conn_options)


def _voice(provider: str, config: AppConfig, secrets: Secrets) -> _Voice:
    """One provider as a LiveKit plugin (ElevenLabs needs its key; otherwise OpenAI)."""
    if provider == "elevenlabs" and secrets.elevenlabs_api_key is not None:
        settings = config.tts.elevenlabs
        tts = elevenlabs.TTS(
            voice_id=settings.voice_id,
            model=settings.model_id,
            api_key=secrets.elevenlabs_api_key.get_secret_value(),
        )

        def set_speed(speed: float) -> None:
            clamped = max(MIN_SPEED, min(MAX_SPEED, speed))
            voice = elevenlabs.VoiceSettings(stability=0.5, similarity_boost=0.75, speed=clamped)
            tts.update_options(voice_settings=voice)

        def set_language(language: Lang) -> None:
            if settings.send_language_code:  # sent as language_code; ignored if unsupported
                tts.update_options(language=language.value)

        return _Voice(tts, set_speed, set_language)

    if secrets.openai_api_key is None:
        raise RuntimeError("OPENAI_API_KEY is not set (put it in .env)")
    tts = _OpenAIVoice(
        model=config.tts.openai.model,
        voice=config.tts.openai.voice,
        api_key=secrets.openai_api_key.get_secret_value(),
        # Same hint as the app's OpenAI TTS: follow the nikud of the prepared speech text.
        instructions="Read the text at a natural pace. Pronounce words that carry nikud "
        "(vowel points) as marked.",
    )
    # OpenAI TTS has no language parameter; it reads the language from the text.
    return _Voice(tts, lambda speed: tts.update_options(speed=speed), lambda language: None)


class VoiceTTS:
    """The session's TTS plus, with tts.hebrew_provider, a separate voice for Hebrew replies
    (as in the app: providers.tts.RoutedTTS)."""

    def __init__(self, default: _Voice, by_language: dict[Lang, _Voice]) -> None:
        self.default = default
        self.by_language = by_language

    @property
    def voices(self) -> list[_Voice]:
        return [self.default, *self.by_language.values()]

    def routed(self, language: Lang | None) -> Any | None:
        """The plugin for `language` when it is not the session default, else None."""
        voice = self.by_language.get(language) if language is not None else None
        return voice.tts if voice is not None else None

    def stress_marks(self, language: Lang | None) -> bool:
        """Whether the voice for `language` is sent stress marks."""
        voice = self.by_language.get(language) if language is not None else None
        return (voice or self.default).stress_marks

    def set_speed(self, speed: float) -> None:
        for voice in self.voices:
            voice.set_speed(speed)

    def set_language(self, language: Lang) -> None:
        for voice in self.voices:
            voice.set_language(language)


def _gemini_voice(config: AppConfig, secrets: Secrets) -> _Voice | None:
    """Gemini TTS for LiveKit, on the app's own client (voice/gemini_tts.py), or None without
    GEMINI_API_KEY. Same model, voice, style and pace as the orchestrator's TTS."""
    if secrets.gemini_api_key is None:
        return None
    settings = config.tts.gemini
    client = GeminiTTS(secrets.gemini_api_key.get_secret_value(), settings)
    tts = GeminiLiveKitTTS(client, settings.model, settings.sample_rate)

    def set_speed(speed: float) -> None:
        tts.speed = speed  # becomes the pace hint in speech_metadata (see gemini_style)

    return _Voice(tts, set_speed, lambda language: None, stress_marks=True)


def _with_fallback(primary: _Voice, fallback: _Voice) -> _Voice:
    """`primary`, switching to `fallback` when it fails (LiveKit's FallbackAdapter)."""

    def set_speed(speed: float) -> None:
        primary.set_speed(speed)
        fallback.set_speed(speed)

    def set_language(language: Lang) -> None:
        primary.set_language(language)
        fallback.set_language(language)

    adapter = lk_tts.FallbackAdapter([primary.tts, fallback.tts], max_retry_per_tts=1)
    return _Voice(adapter, set_speed, set_language, stress_marks=primary.stress_marks)


def build_tts(config: AppConfig) -> VoiceTTS:
    """As in the app (orchestrator.build_tts): Hebrew on tts.hebrew_provider, backed by
    tts.hebrew_fallback; everything else on the preferred provider."""
    secrets = load_secrets()
    default = _voice(config.tts.preferred_provider, config, secrets)
    hebrew = config.tts.hebrew_provider
    fallback = config.tts.hebrew_fallback
    if hebrew == "gemini":
        gemini = _gemini_voice(config, secrets)
        if gemini is not None:
            backup = _voice(fallback, config, secrets) if fallback else None
            voice = _with_fallback(gemini, backup) if backup is not None else gemini
            return VoiceTTS(default, {Lang.HE: voice})
        hebrew = fallback or "openai"
        log.warning("live voice: GEMINI_API_KEY is not set; Hebrew replies use %s", hebrew)
    if hebrew is None or hebrew == config.tts.preferred_provider:
        return VoiceTTS(default, {})
    return VoiceTTS(default, {Lang.HE: _voice(hebrew, config, secrets)})


async def synthesize_with(
    tts_plugin: Any, text: AsyncIterable[str], conn_options: APIConnectOptions
) -> AsyncIterator[rtc.AudioFrame]:
    """Speak `text` with a plugin other than the session's (what Agent.default.tts_node does
    with the session TTS). LiveKit resamples frames whose rate differs from the output."""
    if not tts_plugin.capabilities.streaming:
        tts_plugin = lk_tts.StreamAdapter(
            tts=tts_plugin, sentence_tokenizer=tokenize.blingfire.SentenceTokenizer()
        )
    async with tts_plugin.stream(conn_options=conn_options) as stream:

        async def forward() -> None:
            async for chunk in text:
                stream.push_text(chunk)
            stream.end_input()

        task = asyncio.create_task(forward())
        try:
            async for event in stream:
                yield event.frame
        finally:
            await utils.aio.cancel_and_wait(task)


def live_asr(orchestrator: Orchestrator) -> None:
    """With asr.live_hebrew = api, the agent transcribes Hebrew with the API model too.

    A turn must be transcribed in a few seconds. ivrit.ai on a laptop CPU took close to a
    minute per short turn, and since its model runs one call at a time, turns queued up and
    were answered minutes late. The API is as accurate on Hebrew (see configs/app.yaml)."""
    asr = orchestrator.asr
    if orchestrator.config.asr.live_hebrew == "api" and isinstance(asr, RoutedASR):
        orchestrator.asr = asr.default
        log.info("live voice: Hebrew speech goes to the API model (asr.live_hebrew: api)")


_shared: Orchestrator | None = None
_shared_lock = threading.Lock()


def shared_orchestrator() -> Orchestrator:
    """One orchestrator per OS process. LiveKit may start several job runners in one process
    (threads on Windows); each calls prewarm, and DictaBERT + ivrit.ai (~2.5 GB) must load once."""
    global _shared
    with _shared_lock:
        if _shared is None:
            use_system_tls()
            orchestrator = Orchestrator.from_environment()
            live_asr(orchestrator)
            orchestrator.preload()  # DictaBERT (and ivrit.ai, if used): the slow part
            _shared = orchestrator
        return _shared


def prewarm(proc: JobProcess) -> None:
    """Load models before the first call arrives (once per process, see shared_orchestrator)."""
    proc.userdata["orchestrator"] = shared_orchestrator()
    proc.userdata["vad"] = silero.VAD.load()


# Model loading takes longer than LiveKit's default 10 s; one warm process is enough locally.
server = AgentServer(setup_fnc=prewarm, initialize_process_timeout=300, num_idle_processes=1)


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    orchestrator: Orchestrator = ctx.proc.userdata["orchestrator"]
    if orchestrator.asr is None:
        raise RuntimeError("no ASR provider configured")
    voice = build_tts(orchestrator.config)
    session = AgentSession(
        stt=AppSTT(orchestrator.asr, orchestrator.postprocess_transcript),
        vad=ctx.proc.userdata["vad"],
        llm=PipelineOnlyLLM(),
        tts=voice.default.tts,
    )
    await session.start(agent=LinguaAgent(orchestrator, voice), room=ctx.room)


def windows_trust_bundle(folder: Path) -> Path:
    """The Windows trusted roots (plus certifi) as one PEM file.

    LiveKit's room connection runs in its Rust SDK, which reads SSL_CERT_FILE. On Windows the
    trust store is not a file, so LiveKit decides there is none and points SSL_CERT_FILE at
    certifi, which drops certificates only Windows trusts (such as a TLS-inspecting proxy or
    antivirus) and fails with "invalid peer certificate: UnknownIssuer"."""
    import ssl

    import certifi

    pems = [Path(certifi.where()).read_text(encoding="ascii")]
    for store in ("ROOT", "CA"):
        for der, encoding, _trust in ssl.enum_certificates(store):  # type: ignore[attr-defined]
            if encoding == "x509_asn":
                pems.append(ssl.DER_cert_to_PEM_cert(der))
    folder.mkdir(parents=True, exist_ok=True)
    bundle = folder / "windows-trust.pem"
    bundle.write_text("\n".join(pems), encoding="ascii")
    return bundle


def run(argv: list[str]) -> int:
    """`linguasimple voice <command>`: hands the command line to LiveKit's runner."""
    import os
    import sys

    from dotenv import dotenv_values
    from livekit.agents import cli  # pyright: ignore[reportMissingImports]
    from livekit.agents import worker as lk_worker  # pyright: ignore[reportMissingImports]

    from linguasimple.core.settings import load_config

    # The worker pings LiveKit every second and reconnects when a pong takes over 2 s. On a
    # laptop (TLS-inspecting network, models loading on the CPU) that fires every minute or two
    # while idle; 10 s still detects a dead connection quickly.
    lk_worker.WORKER_PONG_TIMEOUT = max(lk_worker.WORKER_PONG_TIMEOUT, 10.0)

    # LiveKit reads its server URL and credentials from the environment; take them from .env
    # like the other keys (an already-set environment variable wins).
    config = load_config()
    for name, value in dotenv_values(config.root / ".env").items():
        if name.upper().startswith("LIVEKIT_") and value and name.upper() not in os.environ:
            os.environ[name.upper()] = value
    if sys.platform == "win32" and not os.environ.get("SSL_CERT_FILE"):
        tls_dir = config.path(config.paths.cache_dir) / "tls"
        os.environ["SSL_CERT_FILE"] = str(windows_trust_bundle(tls_dir))  # inherited by jobs
    use_system_tls()
    sys.argv = ["linguasimple voice", *argv]
    cli.run_app(server)
    return 0
