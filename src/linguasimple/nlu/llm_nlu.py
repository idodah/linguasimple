"""LLM NLU: one forced function call (route_request) returns the IntentFrame.

Code then verifies the model's output: a source_text that is not literally in the message is
rejected (the model must not paraphrase or translate it) and replaced by the rule-based split.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Intent, IntentFrame, Lang, LLMCall
from linguasimple.nlu.rules import rule_nlu, split_instruction
from linguasimple.providers.llm import LLMClient, LLMError, strict_object_schema


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    if "enum" in schema:
        return {**schema, "type": [schema["type"], "null"], "enum": [*schema["enum"], None]}
    return {**schema, "type": [schema["type"], "null"]}


ROUTE_REQUEST_PARAMETERS = strict_object_schema(
    {
        "intent": {"type": "string", "enum": [i.value for i in Intent]},
        "source_text": _nullable({"type": "string"}),
        "uses_previous_output": {"type": "boolean"},
        "target_language": _nullable({"type": "string", "enum": ["he", "en"]}),
        "level": _nullable({"type": "integer", "enum": [1, 2, 3]}),
        "level_change": _nullable({"type": "string", "enum": ["simpler", "less_simple"]}),
        "speed_change": _nullable({"type": "string", "enum": ["slower", "faster"]}),
        "term": _nullable({"type": "string"}),
    }
)

_SPACES = re.compile(r"\s+")


def _squash(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def _in_message(fragment: str, message: str) -> bool:
    return bool(fragment.strip()) and _squash(fragment) in _squash(message)


class LLMNLU:
    def __init__(
        self, llm: LLMClient, prompts: PromptRegistry, model: ModelSpec, version: str = "1"
    ) -> None:
        self._llm = llm
        self._prompts = prompts.get("nlu", version)
        self.prompt_id = f"nlu@{version}"
        self._model = model

    def understand(
        self,
        message: str,
        has_attached_text: bool = False,
        has_previous: bool = False,
        previous_language: Lang | None = None,
    ) -> tuple[IntentFrame, LLMCall | None]:
        try:
            response = self._llm.call_function(
                model=self._model,
                system=self._prompts.render("system"),
                user=self._prompts.render(
                    "user",
                    message=message,
                    has_attached_text=has_attached_text,
                    has_previous=has_previous,
                    previous_language=previous_language.english_name if previous_language else None,
                ),
                name="route_request",
                description="Record the intent and parameters of the user's request.",
                parameters=ROUTE_REQUEST_PARAMETERS,
                purpose="nlu.route_request",
            )
            frame = IntentFrame.model_validate({**(response.data or {}), "method": "llm"})
        except (LLMError, ValidationError):
            return rule_nlu(message, has_attached_text, has_previous), None

        if frame.source_text is not None and not _in_message(frame.source_text, message):
            # Never process text the user did not write: fall back to a literal split.
            frame = frame.model_copy(update={"source_text": split_instruction(message)[1]})
        if frame.uses_previous_output and not has_previous:
            frame = frame.model_copy(update={"uses_previous_output": False})
        return frame, response.call
