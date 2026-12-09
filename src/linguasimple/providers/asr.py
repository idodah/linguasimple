"""Speech recognition. Always transcribes in the spoken language; never translates.

- OpenAIASR:        OpenAI transcription API (no local model, any machine)
- FasterWhisperASR: a local Whisper model via faster-whisper (CTranslate2), such as ivrit.ai's
                    Hebrew fine-tune; CPU int8 on a laptop, float16 on a GPU
- RoutedASR:        Hebrew audio -> the Hebrew model, everything else -> the default provider
"""

from __future__ import annotations

import hashlib
import io
import math
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from linguasimple.core.langid import detect_language
from linguasimple.core.types import Lang
from linguasimple.providers.llm import Cache

SAMPLE_RATE = 16_000


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    probability: float


@dataclass(frozen=True)
class Transcript:
    text: str
    language: Lang | None  # the hint if given, otherwise detected
    confidence: float | None  # mean token probability, when the model provides it
    model: str
    latency_s: float
    cached: bool
    audio_s: float | None = None  # duration of the audio, when known
    words: tuple[Word, ...] = field(default=())
    heard: str | None = None  # the recognizer's text, when post-processing changed it
    corrections: tuple[dict[str, object], ...] = field(default=())  # homophone respellings
    numbers: tuple[dict[str, str], ...] = field(default=())  # number words written as numbers

    @property
    def real_time_factor(self) -> float | None:
        if self.audio_s and not self.cached:
            return self.latency_s / self.audio_s
        return None


Audio = Path | bytes


class ASRProvider(Protocol):
    def transcribe(self, audio: Audio, language: Lang | None = None) -> Transcript: ...


def _audio_key(model: str, language: Lang | None, data: bytes) -> str:
    return "asr:" + hashlib.sha256(f"{model}|{language}|".encode() + data).hexdigest()


def _read(audio: Audio) -> tuple[bytes, str]:
    if isinstance(audio, bytes):
        return audio, "audio.wav"
    return Path(audio).read_bytes(), Path(audio).name


class OpenAIASR:
    def __init__(self, client: Any, model: str, cache: Cache | None = None) -> None:
        self._client = client
        self._model = model
        self._cache = cache
        self.name = model

    def transcribe(self, audio: Audio, language: Lang | None = None) -> Transcript:
        data, name = _read(audio)
        key = _audio_key(self._model, language, data)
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


class FasterWhisperASR:
    """A local Whisper model in CTranslate2 format, loaded lazily on first use."""

    def __init__(
        self,
        repo: str,
        revision: str,
        device: str = "auto",
        compute_type: str = "auto",
        beam_size: int = 5,
        cache: Cache | None = None,
    ) -> None:
        self.repo, self.revision = repo, revision
        self.name = f"{repo}@{revision[:7]}"
        self._device, self._compute_type, self._beam = device, compute_type, beam_size
        self._cache = cache
        self._model: Any = None
        self._lock = threading.Lock()

    def load(self) -> Any:
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel  # pyright: ignore[reportMissingImports]
                from huggingface_hub import snapshot_download

                path = snapshot_download(self.repo, revision=self.revision)
                device = self._device
                if device == "auto":
                    import ctranslate2  # pyright: ignore[reportMissingImports]

                    device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
                compute = self._compute_type
                if compute == "auto":
                    compute = "float16" if device == "cuda" else "int8"
                self._model = WhisperModel(path, device=device, compute_type=compute)
            return self._model

    def detect(self, samples: Any) -> tuple[str, float]:
        """Whisper language ID on the first 30 s: (language code, probability)."""
        language, probability, _ = self.load().detect_language(samples)
        return language, probability

    def transcribe(
        self, audio: Audio | Any, language: Lang | None = None, use_cache: bool = True
    ) -> Transcript:
        """audio: a file path, encoded bytes, or a 16 kHz mono float32 numpy array."""
        model = self.load()
        samples = self._samples(audio)
        key = None
        if self._cache is not None and use_cache:
            key = _audio_key(self.name, language, samples.tobytes())
            if (hit := self._cache.get(key)) is not None:
                return Transcript(**{**hit, "cached": True, "latency_s": 0.0})

        start = time.perf_counter()
        segments, info = model.transcribe(
            samples,
            language=language.value if language else None,
            task="transcribe",  # never translate
            beam_size=self._beam,
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=False,  # fewer repetition loops on short clips
        )
        segments = list(segments)
        latency = time.perf_counter() - start
        text = " ".join(s.text.strip() for s in segments).strip()
        words = tuple(
            Word(w.word.strip(), w.start, w.end, w.probability)
            for s in segments
            for w in (s.words or [])
        )
        confidence = (
            sum(math.exp(s.avg_logprob) for s in segments) / len(segments) if segments else None
        )
        detected = {"he": Lang.HE, "en": Lang.EN}.get(info.language)
        record = {
            "text": text,
            "language": language or detected or detect_language(text),
            "confidence": confidence,
            "model": self.name,
            "latency_s": latency,
            "cached": False,
            "audio_s": len(samples) / SAMPLE_RATE,
            "words": words,
        }
        if key is not None:
            self._cache.set(key, record)  # type: ignore[union-attr]
        return Transcript(**record)

    @staticmethod
    def _samples(audio: Audio | Any) -> Any:
        from faster_whisper import decode_audio  # pyright: ignore[reportMissingImports]

        if isinstance(audio, bytes):
            return decode_audio(io.BytesIO(audio), sampling_rate=SAMPLE_RATE)
        if isinstance(audio, Path | str):
            return decode_audio(str(audio), sampling_rate=SAMPLE_RATE)
        return audio  # already samples


class RoutedASR:
    """Hebrew -> the local Hebrew model; English -> the default provider.

    ivrit.ai's fine-tune lost Whisper's language ID: it labels English speech as Hebrew with
    ~100% probability (tested 2026-12-05). So without a hint the route is decided by the
    transcript: the Hebrew model transcribes first, and if the result is mostly Latin script the
    audio is transcribed again by the default provider.
    """

    def __init__(self, hebrew: FasterWhisperASR, default: ASRProvider) -> None:
        self.hebrew = hebrew
        self.default = default
        self.name = f"{hebrew.name} (he) / {getattr(default, 'name', 'default')}"

    def transcribe(self, audio: Audio, language: Lang | None = None) -> Transcript:
        if language is Lang.EN:
            return self.default.transcribe(audio, Lang.EN)
        transcript = self.hebrew.transcribe(audio, Lang.HE if language is Lang.HE else None)
        if language is None and detect_language(transcript.text) is not Lang.HE:
            return self.default.transcribe(audio, None)
        return Transcript(**{**transcript.__dict__, "language": Lang.HE})
