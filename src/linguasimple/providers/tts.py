"""Text-to-speech providers. Every provider accepts only SpeakableText (see core.gate)."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from linguasimple.core.gate import SpeakableText, require_speakable
from linguasimple.core.settings import ElevenLabsConfig, OpenAITTSConfig
from linguasimple.providers.llm import Cache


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


class TTSProvider(Protocol):
    name: str

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult: ...


def _cache_key(*parts: object) -> str:
    return "tts:" + hashlib.sha256("\x1f".join(map(str, parts)).encode("utf-8")).hexdigest()


class _CachedProvider:
    name = "base"

    def __init__(self, cache: Cache | None) -> None:
        self._cache = cache

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        speakable = require_speakable(speakable)
        voice = self._voice()
        key = _cache_key(self.name, self._model_id(), voice, round(speed, 2), speakable.text)
        if self._cache is not None and (hit := self._cache.get(key)) is not None:
            return AudioResult(hit, "audio/mpeg", self.name, voice, 0.0, cached=True)
        start = time.perf_counter()
        audio = self._request(speakable, voice, speed)
        latency = time.perf_counter() - start
        if self._cache is not None:
            self._cache.set(key, audio)
        return AudioResult(audio, "audio/mpeg", self.name, voice, latency, cached=False)

    def _voice(self) -> str:
        raise NotImplementedError

    def _model_id(self) -> str:
        raise NotImplementedError

    def _request(self, speakable: SpeakableText, voice: str, speed: float) -> bytes:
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

    def _request(self, speakable: SpeakableText, voice: str, speed: float) -> bytes:
        body: dict[str, Any] = {
            "text": speakable.text,
            "model_id": self._config.model_id,
            # ElevenLabs accepts speeds in roughly [0.7, 1.2].
            "voice_settings": {"speed": max(0.7, min(1.2, speed))},
        }
        response = self._http.post(
            f"/text-to-speech/{voice}",
            params={"output_format": self._config.output_format},
            json=body,
        )
        if response.status_code != 200:
            raise TTSError(f"ElevenLabs error {response.status_code}: {response.text[:300]}")
        return response.content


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

    def _request(self, speakable: SpeakableText, voice: str, speed: float) -> bytes:
        pace = "slowly and clearly" if speed < 0.95 else "at a natural pace"
        response = self._client.audio.speech.create(
            model=self._config.model,
            voice=voice,
            input=speakable.text,
            response_format="mp3",
            speed=max(0.25, min(4.0, speed)),
            instructions=f"Read the text in {speakable.language.english_name}, {pace}.",
        )
        return response.read()
