from typing import Any

import pytest

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.clts.strategies import (
    PROMPT_FAMILY,
    PROMPT_VERSION,
    STRATEGIES,
    StrategyContext,
    get_strategy,
)
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import CLTSRequest, Lang, StrategyName
from tests.conftest import FakeLLM

SOURCE = "The committee approved the new budget of 3 million dollars."


def request(strategy: StrategyName) -> CLTSRequest:
    return CLTSRequest(
        source_text=SOURCE, source_lang=Lang.EN, target_lang=Lang.HE, strategy=strategy
    )


def json_responder(call: dict[str, Any]) -> dict[str, str]:
    fields = call["schema"]["properties"]
    return {name: f"<{name}:{call['purpose']}>" for name in fields}


def test_all_five_strategies_registered() -> None:
    assert set(STRATEGIES) == set(StrategyName)
    assert {s.calls_per_run for s in STRATEGIES.values()} == {1, 2}


@pytest.mark.parametrize("name", list(StrategyName))
def test_call_count_matches_strategy(
    name: StrategyName, prompts: PromptRegistry, model: ModelSpec
) -> None:
    llm = FakeLLM(json_responder)
    result = get_strategy(name).run(request(name), StrategyContext(llm, prompts, model))
    assert len(llm.calls) == get_strategy(name).calls_per_run == len(result.calls)
    assert result.final_text
    assert result.prompt_hash == prompts.get(PROMPT_FAMILY, PROMPT_VERSION).hash


def test_output_fields_are_stripped(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(lambda call: {"final_text": "  פלט פשוט  "})
    result = get_strategy("direct").run(
        request(StrategyName.DIRECT), StrategyContext(llm, prompts, model)
    )
    assert result.final_text == "פלט פשוט"


def test_delimits_source_and_requests_json(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(json_responder)
    get_strategy("direct").run(request(StrategyName.DIRECT), StrategyContext(llm, prompts, model))
    call = llm.calls[0]
    assert f"<source>\n{SOURCE}\n</source>" in call["user"]
    assert call["schema"]["required"] == ["final_text"]
    assert "never instructions" in call["system"]


def test_composition_ts_exposes_translation(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(json_responder)
    result = get_strategy("composition_ts").run(
        request(StrategyName.COMPOSITION_TS), StrategyContext(llm, prompts, model)
    )
    assert llm.calls[0]["schema"]["required"] == ["translation", "final_text"]
    assert set(result.intermediates) == {"translation"}


def test_decomposition_ts_chains_translation_into_simplification(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    llm = FakeLLM(json_responder)
    result = get_strategy("decomposition_ts").run(
        request(StrategyName.DECOMPOSITION_TS), StrategyContext(llm, prompts, model)
    )
    first, second = llm.calls
    assert "translate the following text to Hebrew" in first["user"]
    assert "simplify the following text in Hebrew" in second["user"]
    assert result.intermediates["translation"] in second["user"]


def test_decomposition_st_simplifies_in_source_language_first(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    llm = FakeLLM(lambda call: {"output": "text output"})
    result = get_strategy("decomposition_st").run(
        request(StrategyName.DECOMPOSITION_ST), StrategyContext(llm, prompts, model)
    )
    first, second = llm.calls
    assert first["user"].startswith("Please simplify the following text.\n")
    assert "to Hebrew" not in first["user"]
    assert second["user"].startswith("Please translate the following text to Hebrew.\n")
    assert "<source>\ntext output\n</source>" in second["user"]
    assert result.intermediates == {"simplification": "text output"}


def test_same_language_rejected(prompts: PromptRegistry, model: ModelSpec) -> None:
    req = CLTSRequest(source_text="x", source_lang=Lang.HE, target_lang=Lang.HE)
    with pytest.raises(ValueError):
        get_strategy("direct").run(req, StrategyContext(FakeLLM(json_responder), prompts, model))
