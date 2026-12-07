"""The speech gate.

TTS accepts only `SpeakableText`. A `SpeakableText` can only be minted by speech preparation from a
`ValidatedOutput`, and a `ValidatedOutput` can only be minted by the validation pipeline for an
output without critical issues. Constructing either directly raises `SpeechGateError`.

Python cannot make this airtight, so the minting functions are private (`_mint_*`) and
`tests/test_gate.py` checks that only the two allowed modules import them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from linguasimple.core.types import Lang, OutcomeStatus


class SpeechGateError(TypeError):
    """Raised when something tries to bypass validation on the way to TTS."""


_VALIDATED_TOKEN = object()
_SPEAKABLE_TOKEN = object()


@dataclass(frozen=True, slots=True)
class ValidatedOutput:
    text: str
    language: Lang
    status: OutcomeStatus
    _token: object = field(repr=False, compare=False, default=None)
    # The request's source text: context for speech preparation (e.g. source-aware nikud).
    source_text: str = ""
    source_lang: Lang | None = None

    def __post_init__(self) -> None:
        if self._token is not _VALIDATED_TOKEN:
            raise SpeechGateError("ValidatedOutput can only be created by the validation pipeline")
        if self.status is OutcomeStatus.FAILED:
            raise SpeechGateError("an output with critical issues cannot be marked as validated")

    # Immutable: copies (e.g. Gradio session state) return the same object, keeping the token.
    def __copy__(self) -> ValidatedOutput:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> ValidatedOutput:
        return self


@dataclass(frozen=True, slots=True)
class SpeakableText:
    """What TTS reads (`speech_text`) next to what the user sees (`display_text`, the validated
    text, never modified by speech preparation)."""

    speech_text: str
    display_text: str
    language: Lang
    _token: object = field(repr=False, compare=False, default=None)
    report: Any = field(default=None, compare=False)  # speech_prep.prepare.SpeechPrepReport

    def __post_init__(self) -> None:
        if self._token is not _SPEAKABLE_TOKEN:
            raise SpeechGateError("SpeakableText can only be created by speech preparation")

    @property
    def text(self) -> str:
        """The text TTS reads (alias of speech_text)."""
        return self.speech_text

    def __copy__(self) -> SpeakableText:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> SpeakableText:
        return self


def _mint_validated(
    text: str,
    language: Lang,
    status: OutcomeStatus,
    source_text: str = "",
    source_lang: Lang | None = None,
) -> ValidatedOutput:
    return ValidatedOutput(
        text=text,
        language=language,
        status=status,
        _token=_VALIDATED_TOKEN,
        source_text=source_text,
        source_lang=source_lang,
    )


def _mint_speakable(
    speech_text: str, display_text: str, language: Lang, report: Any = None
) -> SpeakableText:
    return SpeakableText(
        speech_text=speech_text,
        display_text=display_text,
        language=language,
        _token=_SPEAKABLE_TOKEN,
        report=report,
    )


def require_speakable(value: object) -> SpeakableText:
    """Runtime guard for TTS providers (type hints are not enforced at runtime)."""
    if not isinstance(value, SpeakableText):
        raise SpeechGateError(
            f"TTS only accepts SpeakableText, got {type(value).__name__}; "
            "pass validated output through speech preparation first"
        )
    return value
