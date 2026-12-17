"""Voice agent TTS routing: Hebrew replies to tts.hebrew_provider, the rest to the session TTS.
Needs the `voice` extra (LiveKit plugins); no network: plugins are only constructed."""

from __future__ import annotations

import asyncio
import base64
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

pytest.importorskip("livekit.agents")

from linguasimple.core.settings import Secrets, load_config
from linguasimple.core.types import Lang
from linguasimple.providers.tts import GeminiTTS
from linguasimple.voice import agent
from linguasimple.voice.gemini_tts import GeminiLiveKitTTS


def _build(
    monkeypatch: pytest.MonkeyPatch, hebrew: str | None, gemini_key: str | None = None
) -> agent.VoiceTTS:
    config = load_config()
    config.tts.hebrew_provider = hebrew  # type: ignore[assignment]
    # gemini_api_key explicit: Secrets would otherwise read a real key from .env.
    secrets = Secrets(
        openai_api_key="o",  # type: ignore[arg-type]
        elevenlabs_api_key="e",  # type: ignore[arg-type]
        gemini_api_key=gemini_key,  # type: ignore[arg-type]
    )
    monkeypatch.setattr(agent, "load_secrets", lambda: secrets)
    return agent.build_tts(config)


def _hebrew_voices(voice: agent.VoiceTTS) -> list[Any]:
    """The Hebrew voice's [primary, fallback] plugins."""
    from livekit.agents import tts as lk_tts  # pyright: ignore[reportMissingImports]

    adapter: Any = voice.routed(Lang.HE)  # Any: CI type-checks without the voice extra
    assert isinstance(adapter, lk_tts.FallbackAdapter)
    return list(adapter._tts_instances)


def test_hebrew_replies_use_gemini_with_openai_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.plugins import elevenlabs, openai  # pyright: ignore[reportMissingImports]

    voice = _build(monkeypatch, "gemini", gemini_key="g")
    gemini, backup = _hebrew_voices(voice)
    assert isinstance(gemini, GeminiLiveKitTTS) and isinstance(backup, openai.TTS)
    assert gemini.model == "gemini-3.8-flash-tts"
    assert isinstance(voice.default.tts, elevenlabs.TTS)  # English and the greeting unchanged
    assert voice.routed(Lang.EN) is None
    voice.set_speed(0.8)
    assert gemini.speed == 0.8


def _mock_gemini(*responses: httpx.Response) -> tuple[GeminiLiveKitTTS, list[httpx.Request]]:
    requests: list[httpx.Request] = []
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return queue.pop(0)

    config = load_config().tts.gemini.model_copy(update={"max_retries": 0})
    client = GeminiTTS("g", config, transport=httpx.MockTransport(handler))
    return GeminiLiveKitTTS(client, config.model), requests


def _audio_json(pcm: bytes) -> dict[str, Any]:
    data = base64.b64encode(pcm).decode()
    part = {"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000", "data": data}}
    return {"candidates": [{"content": {"parts": [part]}}]}


async def _speak(plugin: GeminiLiveKitTTS, text: str) -> bytes:
    pcm = bytearray()
    async with plugin.synthesize(text) as stream:
        async for event in stream:
            pcm += bytes(event.frame.data)
    return bytes(pcm)


def test_livekit_stream_sends_only_the_text_and_returns_its_audio() -> None:
    pcm = b"\x01\x00\x02\x00" * 2400  # 0.1 s at 24 kHz
    plugin, requests = _mock_gemini(
        httpx.Response(200, json=_audio_json(pcm)), httpx.Response(200, json=_audio_json(pcm))
    )
    audio = asyncio.run(_speak(plugin, "הַסַּפָּר קָרָא סֵפֶר."))
    # LiveKit pads the last frame with silence to its frame size.
    assert audio[: len(pcm)] == pcm and not audio[len(pcm) :].strip(b"\x00")
    part = json.loads(requests[0].content)["contents"][0]["parts"][0]
    assert part == {"text": "הַסַּפָּר קָרָא סֵפֶר."}  # nothing else is spoken
    assert requests[0].url.path.endswith("/models/gemini-3.8-flash-tts:generateContent")
    plugin.speed = 0.8  # "read it slower": a pace hint outside the text
    asyncio.run(_speak(plugin, "הַסַּפָּר קָרָא סֵפֶר."))
    part = json.loads(requests[1].content)["contents"][0]["parts"][0]
    assert part["text"] == "הַסַּפָּר קָרָא סֵפֶר."
    assert part["speech_metadata"] == {"style": "slowly and clearly"}


STRESSED = "הַסַפַּר קָרָא סֵ֫פֶר."  # RenikudPlus stress mark (U+05AB) on "sefer"


def test_only_the_gemini_voice_is_sent_stress_marks(monkeypatch: pytest.MonkeyPatch) -> None:
    from linguasimple.speech_prep.g2p import strip_stress_marks

    voice = _build(monkeypatch, "gemini", gemini_key="g")
    assert voice.stress_marks(Lang.HE) and not voice.stress_marks(Lang.EN)
    _, backup = _hebrew_voices(voice)

    async def fallback_input() -> str:
        stream = backup.synthesize(STRESSED)  # the fallback adapter's call, one sentence
        text = stream.input_text
        await stream.aclose()
        return text

    assert asyncio.run(fallback_input()) == strip_stress_marks(STRESSED)
    assert not _build(monkeypatch, "openai").stress_marks(Lang.HE)

    async def stripped() -> list[str]:
        async def text():
            yield STRESSED

        return [c async for c in agent.without_stress_marks(text())]

    assert asyncio.run(stripped()) == [strip_stress_marks(STRESSED)]


def test_livekit_gemini_keeps_stress_marks() -> None:
    pcm = b"\x01\x00" * 2400
    plugin, requests = _mock_gemini(httpx.Response(200, json=_audio_json(pcm)))
    asyncio.run(_speak(plugin, STRESSED))
    assert json.loads(requests[0].content)["contents"][0]["parts"][0]["text"] == STRESSED


def test_livekit_stream_failure_is_final_so_the_fallback_takes_over() -> None:
    from livekit.agents import APIConnectionError  # pyright: ignore[reportMissingImports]

    plugin, _ = _mock_gemini(httpx.Response(400, json={"error": {"message": "bad"}}))
    with pytest.raises(APIConnectionError) as error:
        asyncio.run(_speak(plugin, "שָׁלוֹם"))
    assert not error.value.retryable


def test_without_gemini_key_hebrew_uses_the_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.plugins import openai  # pyright: ignore[reportMissingImports]

    voice = _build(monkeypatch, "gemini", gemini_key=None)
    assert isinstance(voice.routed(Lang.HE), openai.TTS)


def test_hebrew_replies_use_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    from livekit.plugins import elevenlabs, openai  # pyright: ignore[reportMissingImports]

    voice = _build(monkeypatch, "openai")
    assert isinstance(voice.default.tts, elevenlabs.TTS)
    assert isinstance(voice.routed(Lang.HE), openai.TTS)
    assert voice.routed(Lang.EN) is None and voice.routed(None) is None  # session TTS


def test_speed_and_language_reach_every_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    voice = _build(monkeypatch, "openai")
    calls: list[tuple[str, object]] = []
    for name, v in [("default", voice.default), ("he", voice.by_language[Lang.HE])]:
        v.set_speed = lambda s, n=name: calls.append((n, s))
        v.set_language = lambda lang, n=name: calls.append((n, lang))
    voice.set_speed(0.8)
    voice.set_language(Lang.HE)
    assert calls == [("default", 0.8), ("he", 0.8), ("default", Lang.HE), ("he", Lang.HE)]


def test_no_hebrew_provider_means_one_voice(monkeypatch: pytest.MonkeyPatch) -> None:
    voice = _build(monkeypatch, None)
    assert voice.by_language == {} and voice.routed(Lang.HE) is None


class _FakeOrchestrator:
    def __init__(self, live_hebrew: str, asr: Any) -> None:
        self.config = load_config()
        self.config.asr.live_hebrew = live_hebrew
        self.asr = asr


def test_live_agent_sends_hebrew_speech_to_the_api() -> None:
    """ivrit.ai on a laptop CPU took ~1 min per turn, so turns queued and went unanswered."""
    from linguasimple.providers.asr import RoutedASR

    api = object()
    orchestrator = _FakeOrchestrator("api", RoutedASR(SimpleNamespace(name="he"), api))  # type: ignore[arg-type]
    agent.live_asr(orchestrator)  # type: ignore[arg-type]
    assert orchestrator.asr is api


def test_live_agent_keeps_ivrit_when_configured() -> None:
    from linguasimple.providers.asr import RoutedASR

    routed = RoutedASR(SimpleNamespace(name="he"), object())  # type: ignore[arg-type]
    orchestrator = _FakeOrchestrator("ivrit", routed)
    agent.live_asr(orchestrator)  # type: ignore[arg-type]
    assert orchestrator.asr is routed


async def _transcript(display: str | None, chunks: list[str]) -> list[str]:
    async def text():
        for chunk in chunks:
            yield chunk

    return [c async for c in agent.display_transcript(display, text())]


def test_transcript_shows_the_result_as_written_not_the_speech_text() -> None:
    spoken = ["הַבַּרְבַּר סַפַּר ", "כַּמָּה עַמּוּדִים."]
    assert asyncio.run(_transcript("הספר ספר כמה עמודים.", spoken)) == ["הספר ספר כמה עמודים."]
    assert asyncio.run(_transcript(None, spoken)) == spoken  # fixed messages: as spoken
