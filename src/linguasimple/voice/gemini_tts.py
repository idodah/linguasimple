"""Gemini TTS as a LiveKit TTS plugin, built on the app's own client (providers.tts.GeminiTTS).

The voice agent and the orchestrator send the same request: the text alone as the part's text,
the delivery style (and the pace for "slower") in speech_metadata, never in the spoken text.
LiveKit's own google.beta.GeminiTTS was tried first; with google-genai 3.8.0 its requests for
the 3.8 TTS models are rejected (400: "Unknown name speechConfig at generation_config"), because
the SDK re-cases the extra fields the plugin merges in. Not streamed: LiveKit feeds it one
sentence at a time (see agent.synthesize_with).
"""

from __future__ import annotations

import asyncio
import io
import wave

from livekit.agents import (  # pyright: ignore[reportMissingImports]
    DEFAULT_API_CONNECT_OPTIONS,
    APIConnectionError,
    APIConnectOptions,
    tts,
    utils,
)

from linguasimple.providers.tts import GeminiTTS, TTSError


class GeminiLiveKitTTS(tts.TTS):
    """LiveKit TTS over the app's GeminiTTS client (24 kHz mono 16-bit PCM)."""

    def __init__(self, client: GeminiTTS, model: str, sample_rate: int = 24_000) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=sample_rate,
            num_channels=1,
        )
        self.client = client
        self._model = model
        self.speed = 1.0

    @property
    def model(self) -> str:
        return self._model

    @property
    def provider(self) -> str:
        return "Gemini"

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> _GeminiStream:
        return _GeminiStream(tts=self, input_text=text, conn_options=conn_options)


def wav_to_pcm(wav: bytes) -> tuple[bytes, int, int]:
    """(PCM frames, sample rate, channels) of a 16-bit WAV."""
    with wave.open(io.BytesIO(wav)) as reader:
        return reader.readframes(reader.getnframes()), reader.getframerate(), reader.getnchannels()


class _GeminiStream(tts.ChunkedStream):
    def __init__(
        self, *, tts: GeminiLiveKitTTS, input_text: str, conn_options: APIConnectOptions
    ) -> None:
        super().__init__(tts=tts, input_text=input_text, conn_options=conn_options)
        self._gemini = tts

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        text = self._input_text.strip()
        if not text:
            return
        try:
            # The client retries 429/5xx itself, so a failure here is final: not retryable,
            # and LiveKit's FallbackAdapter moves on to the next voice.
            wav = await asyncio.to_thread(
                self._gemini.client.request_audio, text, self._gemini.speed
            )
        except TTSError as exc:
            raise APIConnectionError(f"gemini tts: {exc}", retryable=False) from exc
        pcm, rate, channels = wav_to_pcm(wav)
        output_emitter.initialize(
            request_id=utils.shortuuid(),
            sample_rate=rate,
            num_channels=channels,
            mime_type="audio/pcm",
        )
        output_emitter.push(pcm)
        output_emitter.flush()
