"""The speech gate: nothing reaches TTS unless it passed validation and speech preparation."""

import re
from pathlib import Path

import pytest

from linguasimple.core.gate import (
    SpeakableText,
    SpeechGateError,
    ValidatedOutput,
    _mint_validated,
    require_speakable,
)
from linguasimple.core.settings import OpenAITTSConfig
from linguasimple.core.types import Lang, OutcomeStatus
from linguasimple.providers.tts import OpenAITTS
from linguasimple.speech_prep.prepare import SpeechPreparer, normalize_for_speech

SRC = Path(__file__).resolve().parents[1] / "src" / "linguasimple"


def test_validated_output_cannot_be_constructed_directly() -> None:
    with pytest.raises(SpeechGateError):
        ValidatedOutput(text="x", language=Lang.HE, status=OutcomeStatus.VERIFIED)


def test_failed_output_cannot_be_validated() -> None:
    with pytest.raises(SpeechGateError):
        _mint_validated("x", Lang.HE, OutcomeStatus.FAILED)


def test_speakable_text_cannot_be_constructed_directly() -> None:
    with pytest.raises(SpeechGateError):
        SpeakableText(speech_text="x", display_text="x", language=Lang.HE)


@pytest.mark.parametrize("value", ["raw text", {"final_text": "json"}, b"bytes"])
def test_tts_rejects_anything_but_speakable(value: object) -> None:
    class ExplodingClient:
        def __getattr__(self, name: str):
            raise AssertionError("TTS client must not be reached")

    tts = OpenAITTS(ExplodingClient(), OpenAITTSConfig(model="m", voice="coral"))
    with pytest.raises(SpeechGateError):
        tts.synthesize(value)  # type: ignore[arg-type]
    with pytest.raises(SpeechGateError):
        require_speakable(value)


def test_speech_prep_requires_validated_output() -> None:
    with pytest.raises(TypeError):
        SpeechPreparer().prepare("raw text")  # type: ignore[arg-type]


def test_prepare_keeps_language_and_normalizes() -> None:
    validated = _mint_validated("**שלום**\n- פריט ראשון\n‏סוף.", Lang.HE, OutcomeStatus.VERIFIED)
    speakable = SpeechPreparer().prepare(validated)
    assert speakable.language is Lang.HE
    assert speakable.text == "שלום. פריט ראשון. סוף."


def test_normalize_removes_markdown_heading_and_numbering() -> None:
    assert (
        normalize_for_speech("# Title\n1. First step\n2) Second step!")
        == "Title. First step. Second step!"
    )


@pytest.mark.parametrize(
    ("token", "allowed"),
    [
        ("_mint_validated", {"validation/pipeline.py"}),
        ("_mint_speakable", {"speech_prep/prepare.py"}),
    ],
)
def test_only_allowed_modules_mint(token: str, allowed: set[str]) -> None:
    users = {
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if path.name != "gate.py" and re.search(rf"\b{token}\b", path.read_text(encoding="utf-8"))
    }
    assert users == allowed
