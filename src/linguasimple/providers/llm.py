"""LLM access behind a small protocol, with an OpenAI implementation and a disk cache.

Two ways to call a model:
- complete():      text or strict-JSON output (simplification, judge, reviser, explanations)
- call_function(): one forced function call whose arguments are the result (NLU)
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Protocol

from linguasimple.core.settings import ModelPrice, ModelSpec
from linguasimple.core.types import LLMCall

_CACHE_FORMAT = 2  # bump when the cached record layout changes


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    data: dict[str, Any] | None
    call: LLMCall


class LLMClient(Protocol):
    def complete(
        self,
        *,
        model: ModelSpec,
        user: str,
        system: str | None = None,
        json_schema: dict[str, Any] | None = None,
        purpose: str = "",
        cache_salt: str = "",
    ) -> LLMResponse: ...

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
    ) -> LLMResponse: ...


def strict_object_schema(fields: dict[str, Any]) -> dict[str, Any]:
    """JSON schema for OpenAI strict structured output. Field order = generation order."""
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def string_fields(*names: str) -> dict[str, Any]:
    return strict_object_schema({name: {"type": "string"} for name in names})


class Cache(Protocol):
    def get(self, key: str, default: Any = None) -> Any: ...
    def set(self, key: str, value: Any) -> Any: ...


def _function_tool(name: str, description: str, parameters: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
            "strict": True,
        },
    }


class OpenAILLM:
    """OpenAI chat completions with retries (SDK), timeouts, a response cache and cost accounting.

    Chat Completions is used rather than the Responses API because it is stable across SDK
    versions and supports strict JSON-schema output and function calling, all this project needs.
    """

    def __init__(
        self,
        client: Any,
        cache: Cache | None = None,
        pricing: dict[str, ModelPrice] | None = None,
    ) -> None:
        self._client = client
        self._cache = cache
        self._pricing = pricing or {}

    # --- public API ---------------------------------------------------------------------------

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
        messages = self._messages(system, user)
        extra: dict[str, Any] = {}
        if json_schema is not None:
            extra["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": json_schema, "strict": True},
            }
        record, call = self._chat(model, messages, extra, purpose, cache_salt)
        text = record["content"] or ""
        data = self._parse_json(text, model.id, purpose) if json_schema is not None else None
        return LLMResponse(text=text, data=data, call=call)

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
        extra = {
            "tools": [_function_tool(name, description, parameters)],
            "tool_choice": {"type": "function", "function": {"name": name}},
        }
        record, call = self._chat(model, self._messages(system, user), extra, purpose, "")
        tool_calls = record["tool_calls"]
        if not tool_calls or tool_calls[0]["name"] != name:
            raise LLMError(f"{purpose}: model did not call {name}")
        arguments = tool_calls[0]["arguments"]
        return LLMResponse(
            text=arguments, data=self._parse_json(arguments, model.id, purpose), call=call
        )

    # --- internals ----------------------------------------------------------------------------

    @staticmethod
    def _messages(system: str | None, user: str) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})
        return messages

    def _chat(
        self,
        model: ModelSpec,
        messages: list[dict[str, Any]],
        extra: dict[str, Any],
        purpose: str,
        cache_salt: str,
    ) -> tuple[dict[str, Any], LLMCall]:
        kwargs = {**model.params, **extra}
        key = self._cache_key(model.id, messages, kwargs, cache_salt)
        if self._cache is not None and (hit := self._cache.get(key)) is not None:
            return hit, self._call_record(hit, model.id, purpose, cached=True)

        start = time.perf_counter()
        completion = self._client.chat.completions.create(
            model=model.id, messages=messages, **kwargs
        )
        latency = time.perf_counter() - start
        message = completion.choices[0].message
        if getattr(message, "refusal", None):
            raise LLMError(f"model refused ({purpose}): {message.refusal}")
        usage = completion.usage
        record = {
            "content": message.content,
            "tool_calls": [
                {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments}
                for tc in (getattr(message, "tool_calls", None) or [])
            ],
            "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
            "latency_s": latency,
        }
        if self._cache is not None:
            self._cache.set(key, record)
        return record, self._call_record(record, model.id, purpose, cached=False)

    def _call_record(
        self, record: dict[str, Any], model_id: str, purpose: str, cached: bool
    ) -> LLMCall:
        return LLMCall(
            purpose=purpose,
            model=model_id,
            input_tokens=record["input_tokens"],
            output_tokens=record["output_tokens"],
            latency_s=0.0 if cached else record["latency_s"],
            cached=cached,
            cost_usd=None if cached else self._cost(model_id, record),
        )

    @staticmethod
    def _parse_json(text: str, model_id: str, purpose: str) -> dict[str, Any]:
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"invalid JSON from {model_id} ({purpose})") from exc

    def _cost(self, model_id: str, record: dict[str, Any]) -> float | None:
        price = self._pricing.get(model_id)
        if price is None:
            return None
        return (record["input_tokens"] * price.input + record["output_tokens"] * price.output) / 1e6

    @staticmethod
    def _cache_key(
        model_id: str, messages: list[dict[str, Any]], kwargs: dict[str, Any], salt: str
    ) -> str:
        payload = json.dumps(
            {"fmt": _CACHE_FORMAT, "model": model_id, "messages": messages, "kwargs": kwargs,
             "salt": salt},
            sort_keys=True,
            ensure_ascii=False,
        )  # fmt: skip
        return "llm:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()
