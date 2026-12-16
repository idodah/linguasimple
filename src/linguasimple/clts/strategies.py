"""Cross-lingual simplification: the direct strategy plus two single-task helpers.

- Direct               simplify the source straight into the target language (one call)
- TranslateOnly        translate without simplifying
- MonolingualSimplify  simplify without translating

The source is delimited as data and outputs are JSON fields (never model reasoning).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from linguasimple.clts.prompts import PromptRegistry, PromptSet
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import CLTSRequest, CLTSResult, Lang, LLMCall
from linguasimple.providers.llm import LLMClient, LLMError, string_fields

PROMPT_FAMILY = "clts"
PROMPT_VERSION = "1"


@dataclass
class StrategyContext:
    llm: LLMClient
    prompts: PromptRegistry
    model: ModelSpec


@dataclass
class _Run:
    """Collects calls and intermediates while a strategy executes."""

    request: CLTSRequest
    ctx: StrategyContext
    prompts: PromptSet
    label: str
    calls: list[LLMCall] = field(default_factory=list)

    def step(
        self, template: str, text: str, lang: Lang | None, fields: tuple[str, ...]
    ) -> dict[str, str]:
        """Run one prompt and return the requested JSON fields."""
        lang_name = lang.english_name if lang else ""
        instruction = self.prompts.render(template, lang=lang_name)
        purpose = f"clts.{self.label}.{template}"
        level = None if self.request.task == "translate" else self.request.level
        system = self.prompts.render(
            "system",
            level=level,
            level_description=self.prompts.level_description(level),
            address=self.request.address,
        )
        response = self.ctx.llm.complete(
            model=self.ctx.model,
            system=system,
            user=f"{instruction}\n\n<source>\n{text}\n</source>",
            json_schema=string_fields(*fields),
            purpose=purpose,
            cache_salt=f"regen-{self.request.regeneration}" if self.request.regeneration else "",
        )
        self.calls.append(response.call)
        data = response.data or {}
        missing = [f for f in fields if not isinstance(data.get(f), str)]
        if missing:
            raise LLMError(f"{purpose}: missing fields {missing}")
        return {f: data[f].strip() for f in fields}


class Strategy(ABC):
    label: ClassVar[str]
    cross_lingual: ClassVar[bool] = True

    def run(self, request: CLTSRequest, ctx: StrategyContext) -> CLTSResult:
        same = request.source_lang == request.target_lang
        if self.cross_lingual and same:
            raise ValueError(f"{self.label} needs different source and target languages")
        if not self.cross_lingual and not same:
            raise ValueError(f"{self.label} needs the same source and target language")
        prompts = ctx.prompts.get(PROMPT_FAMILY, PROMPT_VERSION)
        run = _Run(request=request, ctx=ctx, prompts=prompts, label=self.label)
        final_text, intermediates = self._execute(run)
        return CLTSResult(
            request=request,
            final_text=final_text,
            intermediates=intermediates,
            prompt_hash=prompts.hash,
            calls=run.calls,
        )

    @abstractmethod
    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]: ...


class Direct(Strategy):
    """Simplify straight into the target language in one call."""

    label = "direct"

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        out = run.step("direct", req.source_text, req.target_lang, ("final_text",))
        return out["final_text"], {}


class TranslateOnly(Strategy):
    """Helper for "Ask in your own words": plain translation, no simplification
    (the 'translate' instruction)."""

    label = "translate_only"

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        return run.step("translate", req.source_text, req.target_lang, ("output",))["output"], {}


class MonolingualSimplify(Strategy):
    """Helper for "Ask in your own words": simplify without translating
    (the 'simplify in {lang}' instruction)."""

    label = "simplify_only"
    cross_lingual = False

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        out = run.step("simplify_in_lang", req.source_text, req.target_lang, ("output",))
        return out["output"], {}


_DIRECT = Direct()
_TRANSLATE_ONLY = TranslateOnly()
_SIMPLIFY_ONLY = MonolingualSimplify()


def strategy_for(request: CLTSRequest) -> Strategy:
    if request.task == "translate":
        return _TRANSLATE_ONLY
    if request.task == "simplify":
        return _SIMPLIFY_ONLY
    return _DIRECT
