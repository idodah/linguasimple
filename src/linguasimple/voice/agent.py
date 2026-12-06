"""Real-time voice conversation over LiveKit (optional `voice` extra).

    uv run linguasimple voice console   # talk through this computer's mic and speakers
    uv run linguasimple voice dev       # join rooms on a LiveKit server (Cloud or self-hosted)

The LiveKit agent handles audio transport, voice activity detection, turn-taking and
interruptions. Each user turn goes through the same Mode B code as the web UI:
- STT:   the app's ASR router (ivrit.ai locally for Hebrew, the OpenAI API for English)
- "LLM": NLU -> CLTS strategy -> checks -> judge -> refinement (no free-form chat model)
- TTS:   ElevenLabs (eleven_v3 with the configured voice) or OpenAI, streamed
Only gate-approved SpeakableText or fixed app messages are spoken (see voice/replies.py).
"""

from __future__ import annotations

import asyncio
import logging
import threading
from pathlib import Path
from typing import Any

from livekit import rtc  # pyright: ignore[reportMissingImports]
from livekit.agents import (  # pyright: ignore[reportMissingImports]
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
)
from livekit.agents.language import LanguageCode  # pyright: ignore[reportMissingImports]
from livekit.agents.types import NotGivenOr  # pyright: ignore[reportMissingImports]
from livekit.agents.utils import AudioBuffer  # pyright: ignore[reportMissingImports]

# Plugins must be imported on the main thread (LiveKit registers them at import time), so not
# lazily inside a job: on Windows jobs run in threads.
from livekit.plugins import elevenlabs, openai, silero  # pyright: ignore[reportMissingImports]

from linguasimple.conversation import MAX_SPEED, MIN_SPEED, Conversation, Session
from linguasimple.core.langid import detect_language
from linguasimple.core.settings import AppConfig, load_secrets
from linguasimple.core.types import Lang
from linguasimple.orchestrator import Orchestrator, use_system_tls
from linguasimple.providers.asr import ASRProvider
from linguasimple.voice.replies import GREETING, voice_reply

log = logging.getLogger(__name__)
CHAT_TOPIC = "lk.chat"


class AppSTT(stt.STT):
    """The app's ASR router as a (non-streaming) LiveKit STT; VAD segments the turns."""

    def __init__(self, asr: ASRProvider) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self._asr = asr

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
    def __init__(self, orchestrator: Orchestrator, tts_speed: Any) -> None:
        super().__init__(instructions="Replies come from the LinguaSimple pipeline.")
        self._orchestrator = orchestrator
        self._conversation = Conversation(orchestrator)
        self._state = Session()
        self._set_speed = tts_speed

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
        reply = voice_reply(turn, self._state, message, self._orchestrator.morph)
        if reply.chat:
            await _post_to_chat(reply.chat)
        self._set_speed(self._state.speed)
        return reply.speak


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


def build_tts(config: AppConfig) -> tuple[Any, Any]:
    """The configured TTS as a LiveKit plugin, plus a function that sets its speed."""
    secrets = load_secrets()
    if config.tts.preferred_provider == "elevenlabs" and secrets.elevenlabs_api_key is not None:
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

        return tts, set_speed

    if secrets.openai_api_key is None:
        raise RuntimeError("OPENAI_API_KEY is not set (put it in .env)")
    tts = openai.TTS(
        model=config.tts.openai.model,
        voice=config.tts.openai.voice,
        api_key=secrets.openai_api_key.get_secret_value(),
    )
    return tts, lambda speed: tts.update_options(speed=speed)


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
            orchestrator.preload()  # DictaBERT and ivrit.ai: the slow part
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
    tts, set_speed = build_tts(orchestrator.config)
    session = AgentSession(
        stt=AppSTT(orchestrator.asr),
        vad=ctx.proc.userdata["vad"],
        llm=PipelineOnlyLLM(),
        tts=tts,
    )
    await session.start(agent=LinguaAgent(orchestrator, set_speed), room=ctx.room)


def windows_trust_bundle(folder: Path) -> Path:
    """The Windows trusted roots (plus certifi) as one PEM file.

    LiveKit's room connection runs in its Rust SDK, which reads SSL_CERT_FILE. On Windows the
    trust store is not a file, so LiveKit decides there is none and points SSL_CERT_FILE at
    certifi, which drops certificates only Windows trusts (e.g. a TLS-inspecting proxy or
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

    from linguasimple.core.settings import load_config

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
