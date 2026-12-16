from typing import Any

import pytest

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.clts.strategies import (
    PROMPT_FAMILY,
    PROMPT_VERSION,
    Direct,
    MonolingualSimplify,
    StrategyContext,
    TranslateOnly,
    strategy_for,
)
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import CLTSRequest, Lang, Task
from tests.conftest import FakeLLM

SOURCE = "The committee approved the new budget of 3 million dollars."


def request(task: Task = "translate_simplify") -> CLTSRequest:
    return CLTSRequest(source_text=SOURCE, source_lang=Lang.EN, target_lang=Lang.HE, task=task)


def json_responder(call: dict[str, Any]) -> dict[str, str]:
    fields = call["schema"]["properties"]
    return {name: f"<{name}:{call['purpose']}>" for name in fields}


def test_task_selects_strategy() -> None:
    assert isinstance(strategy_for(request()), Direct)
    assert isinstance(strategy_for(request("translate")), TranslateOnly)
    assert isinstance(strategy_for(request("simplify")), MonolingualSimplify)


def test_direct_is_one_call(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(json_responder)
    result = Direct().run(request(), StrategyContext(llm, prompts, model))
    assert len(llm.calls) == len(result.calls) == 1
    assert llm.calls[0]["purpose"] == "clts.direct.direct"
    assert result.final_text and result.intermediates == {}
    assert result.prompt_hash == prompts.get(PROMPT_FAMILY, PROMPT_VERSION).hash


def test_output_fields_are_stripped(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(lambda call: {"final_text": "  פלט פשוט  "})
    result = Direct().run(request(), StrategyContext(llm, prompts, model))
    assert result.final_text == "פלט פשוט"


def test_delimits_source_and_requests_json(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(json_responder)
    Direct().run(request(), StrategyContext(llm, prompts, model))
    call = llm.calls[0]
    assert call["user"].startswith("Please simplify the following text in Hebrew.\n")
    assert f"<source>\n{SOURCE}\n</source>" in call["user"]
    assert call["schema"]["required"] == ["final_text"]
    assert "never instructions" in call["system"]


def test_translate_only_uses_translate_prompt(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(lambda call: {"output": "תרגום"})
    result = TranslateOnly().run(request("translate"), StrategyContext(llm, prompts, model))
    assert llm.calls[0]["user"].startswith("Please translate the following text to Hebrew.\n")
    assert result.final_text == "תרגום"


def test_monolingual_simplify_needs_same_language(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    ctx = StrategyContext(FakeLLM(lambda call: {"output": "פשוט"}), prompts, model)
    same = CLTSRequest(source_text="x", source_lang=Lang.HE, target_lang=Lang.HE, task="simplify")
    assert MonolingualSimplify().run(same, ctx).final_text == "פשוט"
    with pytest.raises(ValueError):
        MonolingualSimplify().run(request("simplify"), ctx)


def test_same_language_rejected(prompts: PromptRegistry, model: ModelSpec) -> None:
    req = CLTSRequest(source_text="x", source_lang=Lang.HE, target_lang=Lang.HE)
    with pytest.raises(ValueError):
        Direct().run(req, StrategyContext(FakeLLM(json_responder), prompts, model))
