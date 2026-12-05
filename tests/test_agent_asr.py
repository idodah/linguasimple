from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from linguasimple.agent.glossary import Glossary
from linguasimple.core.langid import detect_language
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Lang
from linguasimple.providers.asr import OpenAIASR
from linguasimple.providers.llm import LLMError, OpenAILLM, ToolSpec, strict_object_schema

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def glossary() -> Glossary:
    return Glossary(ROOT / "configs" / "glossary.json")


@pytest.mark.parametrize(
    ("term", "entry"),
    [
        ("anticoagulants", "anticoagulant"),
        ("Blood Thinner", "anticoagulant"),
        ("נוגדי קרישה", "anticoagulant"),
        ("הנוגדי קרישה", "anticoagulant"),
        ("קופ״ח", "health_fund"),
        ("ארנונה", "arnona"),
        ("high blood pressure", "hypertension"),
    ],
)
def test_glossary_lookup(glossary: Glossary, term: str, entry: str) -> None:
    assert glossary.lookup(term)[0].id == entry


def test_glossary_miss_is_explicit(glossary: Glossary) -> None:
    assert glossary.lookup("quantum chromodynamics") == []
    assert glossary.lookup_text("quantum chromodynamics", Lang.EN).startswith("No glossary entry")


def test_glossary_text_in_requested_language(glossary: Glossary) -> None:
    assert glossary.lookup_text("ארנונה", Lang.HE).startswith("[arnona]")
    assert "local tax" in glossary.lookup_text("ארנונה", Lang.EN)


# --- OpenAILLM function calling and the tool loop, with a scripted fake client ----------------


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


def test_run_tools_executes_tools_and_feeds_results_back() -> None:
    seen: list[dict[str, Any]] = []
    tool = ToolSpec("lookup", "d", strict_object_schema({"term": {"type": "string"}}),
                    lambda args: seen.append(args) or "definition")  # fmt: skip
    llm, completions = _llm(
        [
            _message(tool_calls=[("c1", "lookup", '{"term": "x"}')]),
            _message(content="Final answer."),
        ]
    )
    result = llm.run_tools(model=MODEL, user="u", system="s", tools=[tool])
    assert result.text == "Final answer." and seen == [{"term": "x"}]
    assert [s.result for s in result.steps] == ["definition"]
    second = completions.requests[1]["messages"]
    assert second[-1] == {"role": "tool", "tool_call_id": "c1", "content": "definition"}
    assert len(result.calls) == 2


def test_run_tools_is_bounded() -> None:
    tool = ToolSpec("lookup", "d", {}, lambda args: "again")
    loop = [_message(tool_calls=[(f"c{i}", "lookup", "{}")]) for i in range(2)]
    llm, completions = _llm([*loop, _message(content="Done.")])
    result = llm.run_tools(model=MODEL, user="u", system="s", tools=[tool], max_steps=2)
    assert result.text == "Done."
    assert completions.requests[-1]["tool_choice"] == "none"  # final round: tools switched off


def test_failing_tool_is_reported_not_raised() -> None:
    def broken(args: dict[str, Any]) -> str:
        raise ValueError("bad term")

    llm, _ = _llm([_message(tool_calls=[("c1", "lookup", "{}")]), _message(content="Sorry.")])
    result = llm.run_tools(
        model=MODEL, user="u", system="s", tools=[ToolSpec("lookup", "d", {}, broken)]
    )
    assert result.steps[0].result == "error: bad term" and result.text == "Sorry."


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
