from typing import Any

import pytest

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Intent, Lang
from linguasimple.nlu.llm_nlu import LLMNLU, ROUTE_REQUEST_PARAMETERS
from linguasimple.nlu.rules import rule_nlu, split_instruction
from tests.conftest import FakeLLM

MEDICAL = "Patients over 65 should not take more than 2 tablets per day."


@pytest.mark.parametrize(
    ("message", "intent", "target"),
    [
        (f"Translate this into simple Hebrew: {MEDICAL}", Intent.TRANSLATE_AND_SIMPLIFY, Lang.HE),
        (f"תתרגם לעברית פשוטה: {MEDICAL}", Intent.TRANSLATE_AND_SIMPLIFY, Lang.HE),
        (f"Translate to Hebrew: {MEDICAL}", Intent.TRANSLATE, Lang.HE),
        (f"Simplify this text without translating it: {MEDICAL}", Intent.SIMPLIFY, None),
        ("What does anticoagulant mean?", Intent.EXPLAIN_TERM, None),
        ("מה זה נוגדי קרישה?", Intent.EXPLAIN_TERM, None),
        ("Read it again more slowly", Intent.CHANGE_SPEAKING_SPEED, None),
        ("תקריא שוב לאט יותר", Intent.CHANGE_SPEAKING_SPEED, None),
        ("Say it again", Intent.REPEAT_AUDIO, None),
        ("Give me a different version", Intent.REGENERATE_RESPONSE, None),
        ("Hello there", Intent.UNKNOWN, None),
    ],
)
def test_rule_nlu_intents(message: str, intent: Intent, target: Lang | None) -> None:
    frame = rule_nlu(message, has_previous=True)
    assert frame.intent is intent
    assert frame.target_language is target
    assert frame.method == "rules"


def test_rule_nlu_simpler_needs_previous() -> None:
    assert (
        rule_nlu("Make it simpler", has_previous=True).intent is Intent.CHANGE_SIMPLIFICATION_LEVEL
    )
    assert rule_nlu("Make it simpler", has_previous=False).intent is Intent.SIMPLIFY


def test_split_instruction_separates_text() -> None:
    instruction, text = split_instruction(f"Translate into simple Hebrew: {MEDICAL}")
    assert instruction == "Translate into simple Hebrew"
    assert text == MEDICAL
    assert split_instruction("make it simpler") == ("make it simpler", None)


def test_term_extraction() -> None:
    assert rule_nlu("What does 'blood thinner' mean?").term == "blood thinner"
    assert rule_nlu("מה זה ארנונה?").term == "ארנונה"


def test_route_request_schema_is_strict() -> None:
    assert ROUTE_REQUEST_PARAMETERS["additionalProperties"] is False
    assert set(ROUTE_REQUEST_PARAMETERS["required"]) == set(ROUTE_REQUEST_PARAMETERS["properties"])


def _nlu(
    prompts: PromptRegistry, model: ModelSpec, answer: dict[str, Any] | Exception
) -> tuple[LLMNLU, FakeLLM]:
    def respond(call: dict[str, Any]) -> dict[str, Any]:
        if isinstance(answer, Exception):
            raise answer
        return answer

    llm = FakeLLM(respond)
    return LLMNLU(llm, prompts, model), llm


def test_llm_nlu_uses_forced_function_call(prompts: PromptRegistry, model: ModelSpec) -> None:
    message = f"Translate this into simple Hebrew: {MEDICAL}"
    nlu, llm = _nlu(
        prompts,
        model,
        {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": MEDICAL, "target_language": "he"},
    )
    frame, call = nlu.understand(message)
    assert llm.calls[0]["function"] == "route_request"
    assert message in llm.calls[0]["user"]
    assert frame.intent is Intent.TRANSLATE_AND_SIMPLIFY and frame.source_text == MEDICAL
    assert frame.method == "llm" and call is not None


def test_llm_nlu_rejects_source_text_not_in_message(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    message = f"Translate this into simple Hebrew: {MEDICAL}"
    paraphrased = "Older patients may take at most two pills daily."
    nlu, _ = _nlu(prompts, model, {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": paraphrased})
    frame, _ = nlu.understand(message)
    assert frame.source_text == MEDICAL  # replaced by the literal split, never the paraphrase


def test_llm_nlu_drops_previous_reference_without_history(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    nlu, _ = _nlu(
        prompts, model, {"intent": "CHANGE_SIMPLIFICATION_LEVEL", "uses_previous_output": True}
    )
    frame, _ = nlu.understand("make it simpler", has_previous=False)
    assert frame.uses_previous_output is False


def test_llm_nlu_falls_back_to_rules_on_failure(prompts: PromptRegistry, model: ModelSpec) -> None:
    from linguasimple.providers.llm import LLMError

    nlu, _ = _nlu(prompts, model, LLMError("boom"))
    frame, call = nlu.understand("Read it again more slowly", has_previous=True)
    assert frame.intent is Intent.CHANGE_SPEAKING_SPEED and frame.method == "rules" and call is None
