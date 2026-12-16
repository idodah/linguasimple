from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from linguasimple.core.langid import detect_language
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Lang
from linguasimple.providers.asr import OpenAIASR
from linguasimple.providers.llm import LLMError, OpenAILLM, strict_object_schema

ROOT = Path(__file__).resolve().parents[1]


# --- OpenAILLM function calling, with a scripted fake client --------------------------------


def _message(
    content: str | None = None, tool_calls: list[tuple[str, str, str]] | None = None
) -> Any:
    calls = [
        SimpleNamespace(id=i, function=SimpleNamespace(name=n, arguments=a))
        for i, n, a in tool_calls or []
    ]
    return SimpleNamespace(content=content, refusal=None, tool_calls=calls)


class ScriptedCompletions:
    def __init__(self, messages: list[Any]) -> None:
        self.messages = messages
        self.requests: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)
        return SimpleNamespace(choices=[SimpleNamespace(message=self.messages.pop(0))], usage=usage)


def _llm(messages: list[Any]) -> tuple[OpenAILLM, ScriptedCompletions]:
    completions = ScriptedCompletions(messages)
    return OpenAILLM(SimpleNamespace(chat=SimpleNamespace(completions=completions))), completions


MODEL = ModelSpec(id="m")


def test_call_function_forces_the_tool_and_parses_arguments() -> None:
    llm, completions = _llm(
        [_message(tool_calls=[("c1", "route_request", '{"intent": "SIMPLIFY"}')])]
    )
    response = llm.call_function(
        model=MODEL, user="u", system="s", name="route_request", description="d",
        parameters=strict_object_schema({"intent": {"type": "string"}}),
    )  # fmt: skip
    sent = completions.requests[0]
    assert sent["tool_choice"] == {"type": "function", "function": {"name": "route_request"}}
    assert sent["tools"][0]["function"]["strict"] is True
    assert response.data == {"intent": "SIMPLIFY"}


def test_call_function_without_tool_call_raises() -> None:
    llm, _ = _llm([_message(content="I refuse to call tools")])
    with pytest.raises(LLMError):
        llm.call_function(
            model=MODEL, user="u", system="s", name="f", description="d", parameters={}
        )


# --- ASR ---------------------------------------------------------------------------------------


class FakeTranscriptions:
    def __init__(self, text: str) -> None:
        self.text = text
        self.kwargs: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.kwargs.append(kwargs)
        logprobs = [SimpleNamespace(logprob=-0.1), SimpleNamespace(logprob=-0.3)]
        return SimpleNamespace(text=self.text, logprobs=logprobs)


def _asr(text: str) -> tuple[OpenAIASR, FakeTranscriptions]:
    fake = FakeTranscriptions(text)
    client = SimpleNamespace(audio=SimpleNamespace(transcriptions=fake))
    return OpenAIASR(client, "asr-model"), fake


def test_asr_detects_language_and_confidence() -> None:
    asr, fake = _asr("  מה זה נוגדי קרישה?  ")
    transcript = asr.transcribe(b"RIFF....", language=None)
    assert transcript.text == "מה זה נוגדי קרישה?" and transcript.language is Lang.HE
    assert transcript.confidence == pytest.approx(0.8187, abs=1e-3)
    assert "language" not in fake.kwargs[0] and fake.kwargs[0]["include"] == ["logprobs"]


def test_asr_passes_language_hint() -> None:
    asr, fake = _asr("hello")
    asr.transcribe(b"x", language=Lang.EN)
    assert fake.kwargs[0]["language"] == "en"


@pytest.mark.parametrize(
    ("text", "lang"),
    [("שלום עולם", Lang.HE), ("Hello world", Lang.EN), ("בדיקת COVID-19", Lang.HE), ("123", None)],
)
def test_detect_language(text: str, lang: Lang | None) -> None:
    assert detect_language(text) is lang
