"""Speech recognition. Always transcribes in the spoken language; never translates.

Day 2: OpenAI transcription API (no GPU needed). Day 4 adds ivrit.ai faster-whisper for Hebrew.
"""

from __future__ import annotations

import hashlib
import io
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from linguasimple.core.langid import detect_language
from linguasimple.core.types import Lang
from linguasimple.providers.llm import Cache


@dataclass(frozen=True)
class Transcript:
    text: str
    language: Lang | None  # the hint if given, otherwise detected from the text
    confidence: float | None  # geometric-mean token probability, when the API provides it
    model: str
    latency_s: float
    cached: bool


class ASRProvider(Protocol):
    def transcribe(self, audio: Path | bytes, language: Lang | None = None) -> Transcript: ...


class OpenAIASR:
    def __init__(self, client: Any, model: str, cache: Cache | None = None) -> None:
        self._client = client
        self._model = model
        self._cache = cache

    def transcribe(self, audio: Path | bytes, language: Lang | None = None) -> Transcript:
        data = audio if isinstance(audio, bytes) else Path(audio).read_bytes()
        name = "audio.wav" if isinstance(audio, bytes) else Path(audio).name
        key = "asr:" + hashlib.sha256(f"{self._model}|{language}|".encode() + data).hexdigest()
        if self._cache is not None and (hit := self._cache.get(key)) is not None:
            return Transcript(**{**hit, "cached": True, "latency_s": 0.0})

        kwargs: dict[str, Any] = {"include": ["logprobs"]}
        if language is not None:
            kwargs["language"] = language.value
        start = time.perf_counter()
        response = self._client.audio.transcriptions.create(
            model=self._model,
            file=(name, io.BytesIO(data)),
            response_format="json",
            **kwargs,
        )
        latency = time.perf_counter() - start
        text = (response.text or "").strip()
        logprobs = getattr(response, "logprobs", None) or []
        confidence = (
            math.exp(sum(lp.logprob for lp in logprobs) / len(logprobs)) if logprobs else None
        )
        record = {
            "text": text,
            "language": language or detect_language(text),
            "confidence": confidence,
            "model": self._model,
            "latency_s": latency,
            "cached": False,
        }
        if self._cache is not None:
            self._cache.set(key, record)
        return Transcript(**record)
