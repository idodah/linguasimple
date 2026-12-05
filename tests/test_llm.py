from types import SimpleNamespace
from typing import Any

import pytest

from linguasimple.core.settings import ModelPrice, ModelSpec
from linguasimple.providers.llm import LLMError, OpenAILLM, string_fields


class FakeCompletions:
    def __init__(self, content: str = '{"final_text": "שלום"}', refusal: str | None = None) -> None:
        self.content, self.refusal = content, refusal
        self.kwargs: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.kwargs.append(kwargs)
        message = SimpleNamespace(content=self.content, refusal=self.refusal)
        usage = SimpleNamespace(prompt_tokens=1000, completion_tokens=500)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def client(completions: FakeCompletions) -> Any:
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


MODEL = ModelSpec(id="m1", params={"reasoning_effort": "low"})


def test_passes_params_and_schema_and_parses_json() -> None:
    fake = FakeCompletions()
    llm = OpenAILLM(client(fake))
    response = llm.complete(
        model=MODEL, system="sys", user="hi", json_schema=string_fields("final_text"), purpose="t"
    )
    sent = fake.kwargs[0]
    assert sent["model"] == "m1" and sent["reasoning_effort"] == "low"
    assert sent["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "hi"},
    ]
    assert sent["response_format"]["json_schema"]["strict"] is True
    assert response.data == {"final_text": "שלום"}
    assert response.call.cost_usd is None  # no pricing configured


def test_cache_hit_skips_api_and_is_marked() -> None:
    fake, store = FakeCompletions(content="text"), {}

    class DictCache:
        def get(self, key: str, default: Any = None) -> Any:
            return store.get(key, default)

        def set(self, key: str, value: Any) -> None:
            store[key] = value

    llm = OpenAILLM(client(fake), cache=DictCache())
    first = llm.complete(model=MODEL, user="same")
    second = llm.complete(model=MODEL, user="same")
    third = llm.complete(model=MODEL, user="different")
    assert len(fake.kwargs) == 2
    assert (first.call.cached, second.call.cached, third.call.cached) == (False, True, False)
    assert second.text == "text"


def test_cost_from_pricing() -> None:
    llm = OpenAILLM(
        client(FakeCompletions(content="x")), pricing={"m1": ModelPrice(input=2.0, output=8.0)}
    )
    assert llm.complete(model=MODEL, user="u").call.cost_usd == pytest.approx(
        (1000 * 2 + 500 * 8) / 1e6
    )


def test_refusal_and_bad_json_raise() -> None:
    with pytest.raises(LLMError):
        OpenAILLM(client(FakeCompletions(refusal="no"))).complete(model=MODEL, user="u")
    with pytest.raises(LLMError):
        OpenAILLM(client(FakeCompletions(content="not json"))).complete(
            model=MODEL, user="u", json_schema=string_fields("a")
        )
