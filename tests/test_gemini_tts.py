"""Gemini TTS provider (mocked HTTP), the Hebrew fallback and TTS routing. No network."""

from __future__ import annotations

import base64
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from linguasimple.core.gate import SpeakableText, _mint_validated
from linguasimple.core.settings import GeminiTTSConfig, Secrets, load_config
from linguasimple.core.types import Lang, OutcomeStatus
from linguasimple.orchestrator import build_tts
from linguasimple.providers.tts import (
    AudioResult,
    FallbackTTS,
    GeminiTTS,
    OpenAITTS,
    RoutedTTS,
    TTSError,
    extension_for,
    gemini_style,
    pcm16_to_wav,
)
from linguasimple.speech_prep.g2p import STRESS_NIKUD, strip_stress_marks
from linguasimple.speech_prep.nikud import has_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer

PCM = b"\x01\x00\x02\x00" * 50


def speakable(text: str = "הַסַּפָּר קָרָא סֵפֶר.") -> SpeakableText:
    return SpeechPreparer().prepare(_mint_validated(text, Lang.HE, OutcomeStatus.VERIFIED))


def audio_response(data: bytes = PCM, mime: str = "audio/L16;codec=pcm;rate=24000") -> dict:
    inline = {"mimeType": mime, "data": base64.b64encode(data).decode()}
    return {"candidates": [{"content": {"parts": [{"inlineData": inline}]}}]}


class Server:
    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)

    def body(self, n: int = 0) -> dict[str, Any]:
        return json.loads(self.requests[n].content)


def gemini(server: Server, **config: Any) -> tuple[GeminiTTS, list[float]]:
    sleeps: list[float] = []
    tts = GeminiTTS(
        "key",
        GeminiTTSConfig(**config),
        transport=httpx.MockTransport(server),
        sleep=sleeps.append,
    )
    return tts, sleeps


def test_sends_only_the_speech_text_and_returns_wav() -> None:
    server = Server(httpx.Response(200, json=audio_response()))
    # A model without style support (3.1 preview): the style must not be sent at all.
    tts, _ = gemini(
        server,
        style="calm, friendly",
        style_supported=False,
        model="gemini-3.1-flash-tts-preview",
    )
    result = tts.synthesize(speakable())
    request = server.requests[0]
    assert request.url.path.endswith("/models/gemini-3.1-flash-tts-preview:generateContent")
    assert request.headers["x-goog-api-key"] == "key"
    body = server.body()
    assert body["contents"] == [{"role": "user", "parts": [{"text": "הַסַּפָּר קָרָא סֵפֶר."}]}]
    config = body["generationConfig"]
    assert config["responseModalities"] == ["AUDIO"]
    assert config["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Kore"
    assert "languageCode" not in config["speechConfig"]
    assert "calm" not in json.dumps(body, ensure_ascii=False)  # no instruction can be spoken
    assert result.audio[:4] == b"RIFF" and result.mime_type == "audio/wav"
    assert result.audio == pcm16_to_wav(PCM, 24_000) and result.provider == "gemini"


def test_style_goes_to_speech_metadata_when_supported() -> None:
    server = Server(httpx.Response(200, json=audio_response()))
    tts, _ = gemini(server, style="calm", style_supported=True, model="gemini-3.8-flash-tts")
    tts.synthesize(speakable(), speed=0.8)
    part = server.body()["contents"][0]["parts"][0]
    assert part["text"] == "הַסַּפָּר קָרָא סֵפֶר."
    assert part["speech_metadata"] == {"style": "calm, slowly and clearly"}


def test_wav_responses_pass_through_and_rate_is_parsed() -> None:
    wav = pcm16_to_wav(PCM, 16_000)
    server = Server(
        httpx.Response(200, json=audio_response(wav, "audio/wav")),
        httpx.Response(200, json=audio_response(PCM, "audio/L16;rate=16000")),
    )
    tts, _ = gemini(server)
    assert tts.synthesize(speakable("א")).audio == wav
    assert tts.synthesize(speakable("ב")).audio == wav


def test_rate_limits_are_retried_with_backoff() -> None:
    server = Server(
        httpx.Response(429, headers={"retry-after": "3"}, text="quota"),
        httpx.Response(503, text="busy"),
        httpx.Response(200, json=audio_response()),
    )
    tts, sleeps = gemini(server, backoff_s=1.0)
    assert tts.synthesize(speakable()).audio[:4] == b"RIFF"
    assert sleeps == [3.0, 2.0] and len(server.requests) == 3


def test_errors_raise_after_retries_and_bad_requests_are_not_retried() -> None:
    tts, sleeps = gemini(Server(*[httpx.Response(500, text="x")] * 3), max_retries=2)
    with pytest.raises(TTSError, match="500"):
        tts.synthesize(speakable())
    assert len(sleeps) == 2
    tts, sleeps = gemini(Server(httpx.Response(400, text="bad model")))
    with pytest.raises(TTSError, match="400"):
        tts.synthesize(speakable())
    assert sleeps == []


def _quota_error(quota: str, delay: str) -> httpx.Response:
    details = [
        {
            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
            "violations": [{"quotaId": quota}],
        },
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
    ]
    error = {
        "code": 429,
        "message": "You exceeded your current quota.\n* details",
        "details": details,
    }
    return httpx.Response(429, json={"error": error})


def test_daily_quota_fails_at_once_with_the_quota_named() -> None:
    server = Server(_quota_error("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "44295s"))
    tts, sleeps = gemini(server)
    with pytest.raises(TTSError, match="PerDay") as info:
        tts.synthesize(speakable())
    assert sleeps == [] and len(server.requests) == 1 and "\n" not in str(info.value)


def test_retry_delay_from_the_body_is_honored_up_to_the_limit() -> None:
    minute = "GenerateRequestsPerMinutePerProjectPerModel"
    server = Server(_quota_error(minute, "7s"), httpx.Response(200, json=audio_response()))
    tts, sleeps = gemini(server)
    assert tts.synthesize(speakable()).audio[:4] == b"RIFF" and sleeps == [7.0]
    tts, sleeps = gemini(Server(_quota_error(minute, "90s")), max_backoff_s=30)
    with pytest.raises(TTSError, match="PerMinute"):
        tts.synthesize(speakable())  # longer than max_backoff_s: fail now, let the app fall back
    assert sleeps == []


def test_timeouts_are_retried() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json=audio_response())

    transport = httpx.MockTransport(handler)
    tts = GeminiTTS("k", GeminiTTSConfig(), transport=transport, sleep=lambda s: None)
    assert tts.synthesize(speakable()).audio[:4] == b"RIFF" and len(calls) == 2


def test_no_audio_is_an_error() -> None:
    blocked = {"candidates": [{"finishReason": "OTHER", "content": {"parts": [{"text": "hi"}]}}]}
    tts, _ = gemini(Server(httpx.Response(200, json=blocked)))
    with pytest.raises(TTSError, match="OTHER"):
        tts.synthesize(speakable())


def test_speed_is_one_request_without_style_support() -> None:
    class Memo(dict):
        def set(self, key: str, value: bytes) -> None:
            self[key] = value

    server = Server(httpx.Response(200, json=audio_response()))
    config = GeminiTTSConfig(style_supported=False)
    tts = GeminiTTS("k", config, Memo(), httpx.MockTransport(server))  # type: ignore[arg-type]
    tts.synthesize(speakable(), speed=1.0)
    assert tts.synthesize(speakable(), speed=0.8).cached  # same request, served from cache


def test_default_is_38_and_slower_asks_for_a_slower_pace() -> None:
    config = GeminiTTSConfig()
    assert config.model == "gemini-3.8-flash-tts" and config.style_supported
    assert gemini_style(config) is None  # nothing sent at normal speed
    assert gemini_style(config, speed=0.8) == "slowly and clearly"
    assert gemini_style(GeminiTTSConfig(style="calm"), 0.8) == "calm, slowly and clearly"
    assert gemini_style(GeminiTTSConfig(style="calm", style_supported=False), 0.8) is None


def test_app_config_uses_38_with_style_support() -> None:
    gemini_config = load_config().tts.gemini
    assert gemini_config.model == "gemini-3.8-flash-tts" and gemini_config.style_supported


class Failing:
    name = "gemini"

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        raise TTSError("Gemini TTS error 429: quota")


class Working:
    name = "openai"

    def __init__(self) -> None:
        self.spoken: list[str] = []

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        self.spoken.append(speakable.speech_text)
        return AudioResult(b"mp3", "audio/mpeg", "openai", "coral", 0.1, cached=False)


def test_fallback_speaks_the_same_text_and_says_why() -> None:
    fallback = Working()
    result = FallbackTTS(Failing(), fallback).synthesize(speakable())
    assert fallback.spoken == ["הַסַּפָּר קָרָא סֵפֶר."]
    assert result.provider == "openai" and "429" in (result.fallback_reason or "")


def _route(secrets: Secrets) -> Any:
    config = load_config()
    return build_tts(config, secrets, client=object(), cache=None)


def test_hebrew_routes_to_gemini_with_openai_fallback() -> None:
    tts = _route(Secrets(openai_api_key="o", gemini_api_key="g"))  # type: ignore[arg-type]
    assert isinstance(tts, RoutedTTS)
    hebrew = tts.provider_for(Lang.HE)
    assert isinstance(hebrew, FallbackTTS)
    assert isinstance(hebrew.primary, GeminiTTS) and isinstance(hebrew.fallback, OpenAITTS)
    assert not isinstance(tts.provider_for(Lang.EN), GeminiTTS | FallbackTTS)  # English unchanged


def test_without_gemini_key_hebrew_uses_the_fallback() -> None:
    # Explicit None: Secrets would otherwise read a real GEMINI_API_KEY from .env.
    tts = _route(Secrets(openai_api_key="o", gemini_api_key=None))  # type: ignore[arg-type]
    hebrew = tts.provider_for(Lang.HE) if isinstance(tts, RoutedTTS) else tts
    assert isinstance(hebrew, OpenAITTS)


def test_extension_for() -> None:
    assert extension_for("audio/wav") == ".wav" and extension_for("audio/mpeg") == ".mp3"


STRESSED = "הַסַפַּר קָרָא סֵ֫פֶר."  # RenikudPlus stress mark (U+05AB) on "sefer"


class FakeOpenAI:
    """The OpenAI client's audio.speech.create, recording the text it is sent."""

    def __init__(self) -> None:
        self.inputs: list[str] = []
        self.audio = SimpleNamespace(speech=SimpleNamespace(create=self.create))

    def create(self, **kwargs: Any) -> Any:
        self.inputs.append(kwargs["input"])
        return SimpleNamespace(read=lambda: b"mp3")


def test_only_gemini_is_sent_stress_marks() -> None:
    text = speakable(STRESSED)
    assert STRESS_NIKUD in text.speech_text
    server = Server(httpx.Response(200, json=audio_response()))
    tts, _ = gemini(server)
    tts.synthesize(text)
    assert server.body()["contents"][0]["parts"][0]["text"] == text.speech_text
    client = FakeOpenAI()
    OpenAITTS(client, load_config().tts.openai).synthesize(text)
    # The same text and vowels, without the stress marks that raised the OpenAI voice's WER.
    assert client.inputs == [strip_stress_marks(text.speech_text)]
    assert STRESS_NIKUD not in client.inputs[0] and has_nikud(client.inputs[0])


def test_gemini_stress_marks_can_be_turned_off() -> None:
    server = Server(httpx.Response(200, json=audio_response()))
    tts, _ = gemini(server, stress_marks=False)
    tts.synthesize(speakable(STRESSED))
    assert server.body()["contents"][0]["parts"][0]["text"] == strip_stress_marks(STRESSED)
