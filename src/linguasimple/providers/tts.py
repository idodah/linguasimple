"""Text-to-speech providers. Every provider accepts only SpeakableText (see core.gate)."""

from __future__ import annotations

import base64
import contextlib
import dataclasses
import hashlib
import io
import logging
import re
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from linguasimple.core.gate import SpeakableText, require_speakable
from linguasimple.core.settings import ElevenLabsConfig, GeminiTTSConfig, OpenAITTSConfig
from linguasimple.core.types import Lang
from linguasimple.providers.llm import Cache
from linguasimple.speech_prep.g2p import strip_stress_marks
from linguasimple.speech_prep.nikud import has_nikud

log = logging.getLogger(__name__)


class TTSError(RuntimeError):
    pass


@dataclass(frozen=True)
class AudioResult:
    audio: bytes
    mime_type: str
    provider: str
    voice: str
    latency_s: float
    cached: bool
    fallback_reason: str | None = None  # set when a fallback provider produced the audio


class TTSProvider(Protocol):
    name: str

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult: ...


def _cache_key(*parts: object) -> str:
    return "tts:" + hashlib.sha256("\x1f".join(map(str, parts)).encode("utf-8")).hexdigest()


def extension_for(mime_type: str) -> str:
    """File extension for an audio MIME type (.mp3 or .wav)."""
    return ".wav" if "wav" in mime_type else ".mp3"


class _CachedProvider:
    name = "base"
    mime_type = "audio/mpeg"

    def __init__(self, cache: Cache | None) -> None:
        self._cache = cache

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        speakable = require_speakable(speakable)
        voice = self._voice()
        text = self.spoken_text(speakable.speech_text)
        key = _cache_key(
            self.name,
            self._model_id(),
            voice,
            round(speed, 2),
            speakable.language.value,
            text,
        )
        if self._cache is not None and (hit := self._cache.get(key)) is not None:
            return AudioResult(hit, self.mime_type, self.name, voice, 0.0, cached=True)
        start = time.perf_counter()
        audio = self._request(speakable, text, voice, speed)
        latency = time.perf_counter() - start
        log.info(
            "tts: provider=%s model=%s lang=%s chars=%d latency=%.2fs",
            self.name,
            self._model_id(),
            speakable.language.value,
            len(text),
            latency,
        )
        if self._cache is not None:
            self._cache.set(key, audio)
        return AudioResult(audio, self.mime_type, self.name, voice, latency, cached=False)

    def _voice(self) -> str:
        raise NotImplementedError

    def _model_id(self) -> str:
        raise NotImplementedError

    def spoken_text(self, text: str) -> str:
        """The text this voice is sent. Stress marks (U+05AB) are removed: only a voice that
        reads them keeps them (GeminiTTS, with tts.gemini.stress_marks)."""
        return strip_stress_marks(text)

    def _request(self, speakable: SpeakableText, text: str, voice: str, speed: float) -> bytes:
        raise NotImplementedError


class ElevenLabsTTS(_CachedProvider):
    name = "elevenlabs"
    BASE_URL = "https://api.elevenlabs.io/v1"

    def __init__(
        self,
        api_key: str,
        config: ElevenLabsConfig,
        cache: Cache | None = None,
        timeout_s: float = 60,
    ) -> None:
        super().__init__(cache)
        self._config = config
        self._http = httpx.Client(
            base_url=self.BASE_URL, headers={"xi-api-key": api_key}, timeout=timeout_s
        )

    def _voice(self) -> str:
        return self._config.voice_id

    def _model_id(self) -> str:
        return self._config.model_id

    def _request(self, speakable: SpeakableText, text: str, voice: str, speed: float) -> bytes:
        body: dict[str, Any] = {
            "text": text,
            "model_id": self._config.model_id,
            # ElevenLabs accepts speeds in roughly [0.7, 1.2].
            "voice_settings": {"speed": max(0.7, min(1.2, speed))},
        }
        if self._config.send_language_code:
            # ISO 639-1; eleven_v3 lists Hebrew. Models without language enforcement ignore it.
            body["language_code"] = speakable.language.value
        response = self._http.post(
            f"/text-to-speech/{voice}",
            params={"output_format": self._config.output_format},
            json=body,
        )
        if response.status_code != 200:
            raise TTSError(f"ElevenLabs error {response.status_code}: {response.text[:300]}")
        return response.content


class RoutedTTS:
    """Per-language provider choice; languages not listed go to the default provider."""

    def __init__(self, default: TTSProvider, by_language: dict[Lang, TTSProvider]) -> None:
        self.default = default
        self.by_language = by_language
        self.name = default.name

    def provider_for(self, language: Lang) -> TTSProvider:
        return self.by_language.get(language, self.default)

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        speakable = require_speakable(speakable)
        return self.provider_for(speakable.language).synthesize(speakable, speed=speed)


class OpenAITTS(_CachedProvider):
    name = "openai"

    def __init__(self, client: Any, config: OpenAITTSConfig, cache: Cache | None = None) -> None:
        super().__init__(cache)
        self._client = client
        self._config = config

    def _voice(self) -> str:
        return self._config.voice

    def _model_id(self) -> str:
        return self._config.model

    def _request(self, speakable: SpeakableText, text: str, voice: str, speed: float) -> bytes:
        pace = "slowly and clearly" if speed < 0.95 else "at a natural pace"
        instructions = f"Read the text in {speakable.language.english_name}, {pace}."
        if has_nikud(text):
            instructions += " Pronounce words that carry nikud (vowel points) as marked."
        response = self._client.audio.speech.create(
            model=self._config.model,
            voice=voice,
            input=text,
            response_format="mp3",
            speed=max(0.25, min(4.0, speed)),
            instructions=instructions,
        )
        return response.read()


def gemini_style(config: GeminiTTSConfig, speed: float = 1.0) -> str | None:
    """The delivery style for Gemini's structured speech_metadata field: the configured style
    plus a pace hint below normal speed. None when the model takes no style (it would have to
    go into the spoken text). Shared by the app's client and the LiveKit voice agent."""
    if not config.style_supported:
        return None
    pace = "slowly and clearly" if speed < 0.95 else None
    return ", ".join(s for s in (config.style, pace) if s) or None


class GeminiTTS(_CachedProvider):
    """Gemini API speech generation: POST models/{model}:generateContent, AUDIO response.

    Only the prepared speech text is sent as the part's text: no instructions, no IPA. Style
    goes in the structured `speech_metadata` field, and only when the model is configured as
    supporting it (documented for the 3.8 models; the docs warn that directions written into
    the text may be read aloud). The response is base64 audio:
    WAV (RIFF) is kept, raw 16-bit PCM (audio/L16) is wrapped into WAV.
    Retries 429/5xx and timeouts with exponential backoff (Retry-After is honored).
    """

    name = "gemini"
    mime_type = "audio/wav"
    RETRY_STATUS = frozenset({429, 500, 502, 503, 504})

    def __init__(
        self,
        api_key: str,
        config: GeminiTTSConfig,
        cache: Cache | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(cache)
        self._config = config
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=config.base_url,
            headers={"x-goog-api-key": api_key},
            timeout=config.timeout_s,
            transport=transport,
        )
        if config.style and not config.style_supported:
            log.warning(
                "tts.gemini.style is set but style_supported is false for %s: the style is "
                "not sent (it would have to go into the spoken text)",
                config.model,
            )

    def _voice(self) -> str:
        return self._config.voice

    def _model_id(self) -> str:
        return self._config.model

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        # Without speech_metadata there is no way to ask for a pace, so every speed is the
        # same request (and the same cache entry).
        if not self._config.style_supported:
            speed = 1.0
        return super().synthesize(speakable, speed)

    def request_body(self, text: str, voice: str, speed: float = 1.0) -> dict[str, Any]:
        part: dict[str, Any] = {"text": text}
        if style := gemini_style(self._config, speed):
            part["speech_metadata"] = {"style": style}
        speech: dict[str, Any] = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
        if self._config.language_code:
            speech["languageCode"] = self._config.language_code
        return {
            "contents": [{"role": "user", "parts": [part]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech},
        }

    def spoken_text(self, text: str) -> str:
        return text if self._config.stress_marks else strip_stress_marks(text)

    def _request(self, speakable: SpeakableText, text: str, voice: str, speed: float) -> bytes:
        return self.request_audio(text, speed, voice)

    def request_audio(self, text: str, speed: float = 1.0, voice: str | None = None) -> bytes:
        """WAV audio for `text`, with the same request, retries and errors as synthesize().

        For the LiveKit voice agent, whose plugins take plain strings: the text it passes has
        already been through the speech gate (voice/replies.py). App code uses synthesize(),
        which takes only a SpeakableText. Not cached."""
        text = self.spoken_text(text)
        if not self._config.style_supported:
            speed = 1.0
        body = self.request_body(text, voice or self._voice(), speed)
        url = f"/models/{self._config.model}:generateContent"
        attempts = self._config.max_retries + 1
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                response = self._http.post(url, json=body)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if last:
                    raise TTSError(f"Gemini TTS request failed: {exc}") from exc
                self._backoff(attempt, None, str(exc))
                continue
            if response.status_code == 200:
                return self._audio(response.json())
            message, retry_delay, daily = self._error_info(response)
            error = f"Gemini TTS error {response.status_code}: {message}"
            retry_after = response.headers.get("retry-after") or retry_delay
            # A daily quota will not recover within the request: fail now (-> fallback).
            if response.status_code in self.RETRY_STATUS and not last and not daily:
                delay = self._delay(attempt, retry_after)
                if delay <= self._config.max_backoff_s:
                    log.warning("%s; retry %d in %.1f s", error, attempt + 1, delay)
                    self._sleep(delay)
                    continue
            raise TTSError(error)
        raise TTSError("Gemini TTS: no attempts made")  # unreachable

    def _delay(self, attempt: int, retry_after: str | float | None) -> float:
        delay = self._config.backoff_s * 2**attempt
        if retry_after:
            with contextlib.suppress(ValueError):  # an HTTP date: keep the backoff
                delay = max(delay, float(retry_after))
        return delay

    def _backoff(self, attempt: int, retry_after: str | None, reason: object) -> None:
        delay = self._delay(attempt, retry_after)
        log.warning("Gemini TTS: %s; retry %d in %.1f s", reason, attempt + 1, delay)
        self._sleep(delay)

    @staticmethod
    def _error_info(response: httpx.Response) -> tuple[str, float | None, bool]:
        """(short message with the exhausted quota, RetryInfo delay in s, a daily quota?).
        Gemini reports quota details and the retry delay in the body, not in headers."""
        try:
            error = response.json().get("error") or {}
        except ValueError:
            return response.text[:300], None, False
        delay: float | None = None
        quotas: list[str] = []
        for detail in error.get("details") or []:
            kind = str(detail.get("@type", ""))
            if kind.endswith("RetryInfo"):
                with contextlib.suppress(ValueError):
                    delay = float(str(detail.get("retryDelay", "")).rstrip("s"))
            elif kind.endswith("QuotaFailure"):
                quotas += [
                    str(v.get("quotaId") or v.get("quotaMetric"))
                    for v in detail.get("violations") or []
                ]
        message = str(error.get("message") or response.text).split("\n")[0][:200]
        if quotas:
            message += f" (quota: {', '.join(dict.fromkeys(quotas))})"
        return message, delay, any("PerDay" in q for q in quotas)

    def _audio(self, data: dict[str, Any]) -> bytes:
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                audio = base64.b64decode(inline["data"])
                mime = str(inline.get("mimeType") or inline.get("mime_type") or "")
                return self._as_wav(audio, mime)
        reason = (candidates[0].get("finishReason") if candidates else None) or (
            data.get("promptFeedback") or {}
        ).get("blockReason")
        raise TTSError(f"Gemini TTS returned no audio (reason: {reason or 'unknown'})")

    def _as_wav(self, audio: bytes, mime: str) -> bytes:
        if audio[:4] == b"RIFF":
            return audio
        lowered = mime.lower()
        if lowered and not any(t in lowered for t in ("l16", "pcm", "wav")):
            raise TTSError(f"Gemini TTS: unexpected audio type {mime!r}")
        match = re.search(r"rate=(\d+)", lowered)
        rate = int(match.group(1)) if match else self._config.sample_rate
        return pcm16_to_wav(audio, rate)


def pcm16_to_wav(pcm: bytes, sample_rate: int, channels: int = 1) -> bytes:
    """Raw signed 16-bit little-endian PCM -> a WAV file."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buffer.getvalue()


class FallbackTTS:
    """`primary`, and `fallback` when it fails (API error, timeout, rate limit after retries).
    The result records why the fallback was used."""

    def __init__(self, primary: TTSProvider, fallback: TTSProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        speakable = require_speakable(speakable)
        try:
            return self.primary.synthesize(speakable, speed=speed)
        except Exception as exc:
            log.warning(
                "TTS %s failed (%s); falling back to %s", self.primary.name, exc, self.fallback.name
            )
            result = self.fallback.synthesize(speakable, speed=speed)
            return dataclasses.replace(result, fallback_reason=f"{self.primary.name}: {exc}")
