from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import LLMCall
from linguasimple.providers.llm import LLMResponse, ToolRunResult, ToolSpec, ToolStep

ROOT = Path(__file__).resolve().parents[1]

Responder = Callable[[dict[str, Any]], str | dict[str, Any]]


class FakeLLM:
    """Records every call; answers with a responder function (str for text, dict for JSON)."""

    def __init__(self, responder: Responder) -> None:
        self.responder = responder
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        *,
        model: ModelSpec,
        user: str,
        system: str | None = None,
        json_schema: dict[str, Any] | None = None,
        purpose: str = "",
        cache_salt: str = "",
    ) -> LLMResponse:
        call = {
            "model": model.id,
            "user": user,
            "system": system,
            "schema": json_schema,
            "purpose": purpose,
            "cache_salt": cache_salt,
        }
        return self._answer(call)

    def call_function(
        self,
        *,
        model: ModelSpec,
        user: str,
        system: str,
        name: str,
        description: str,
        parameters: dict[str, Any],
        purpose: str = "",
    ) -> LLMResponse:
        call = {
            "model": model.id,
            "user": user,
            "system": system,
            "schema": parameters,
            "function": name,
            "purpose": purpose,
        }
        return self._answer(call)

    def run_tools(
        self,
        *,
        model: ModelSpec,
        user: str,
        system: str,
        tools: list[ToolSpec],
        max_steps: int = 4,
        purpose: str = "",
    ) -> ToolRunResult:
        """The responder returns {"tool_calls": [(name, args), ...], "text": "..."}."""
        call = {"model": model.id, "user": user, "system": system, "purpose": purpose}
        self.calls.append(call)
        answer = self.responder(call)
        assert isinstance(answer, dict)
        by_name = {t.name: t for t in tools}
        steps = [
            ToolStep(name=n, arguments=a, result=by_name[n].handler(a))
            for n, a in answer.get("tool_calls", [])
        ]
        return ToolRunResult(text=answer["text"], steps=steps)

    def _answer(self, call: dict[str, Any]) -> LLMResponse:
        self.calls.append(call)
        answer = self.responder(call)
        if isinstance(answer, dict):
            text, data = json.dumps(answer, ensure_ascii=False), answer
        else:
            text, data = answer, None
        return LLMResponse(
            text=text,
            data=data,
            call=LLMCall(
                purpose=call["purpose"], model=call["model"], input_tokens=10, output_tokens=5
            ),
        )


@pytest.fixture
def prompts() -> PromptRegistry:
    return PromptRegistry(ROOT / "configs" / "prompts")


@pytest.fixture
def model() -> ModelSpec:
    return ModelSpec(id="fake-model")


GOOD_VERDICT = {
    "added_information": [],
    "omitted_key_information": [],
    "polarity_changed": False,
    "entity_errors": [],
    "meaning_preservation": 5,
    "simplicity": 4,
    "fluency": 5,
}
