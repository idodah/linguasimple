"""The five CLTS strategies as interchangeable components.

- direct            1 call   simplify in the target language
- composition_ts    1 call   translate, then simplify (decomposed inside one prompt)
- composition_st    1 call   simplify, then translate (decomposed inside one prompt)
- decomposition_ts  2 calls  translate -> simplify
- decomposition_st  2 calls  simplify -> translate

The source is delimited as data and outputs are JSON with explicit intermediate task results
(never model reasoning).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from linguasimple.clts.prompts import PromptRegistry, PromptSet
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import CLTSRequest, CLTSResult, Lang, LLMCall, StrategyName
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
    calls_per_run: ClassVar[int]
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


class CLTSStrategy(Strategy):
    name: ClassVar[StrategyName]

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        cls.label = cls.name.value


class Direct(CLTSStrategy):
    name = StrategyName.DIRECT
    calls_per_run = 1

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        out = run.step("direct", req.source_text, req.target_lang, ("final_text",))
        return out["final_text"], {}


class CompositionTS(CLTSStrategy):
    name = StrategyName.COMPOSITION_TS
    calls_per_run = 1

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        out = run.step(
            "composition_ts", req.source_text, req.target_lang, ("translation", "final_text")
        )
        return out["final_text"], {k: v for k, v in out.items() if k == "translation"}


class CompositionST(CLTSStrategy):
    name = StrategyName.COMPOSITION_ST
    calls_per_run = 1

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        out = run.step(
            "composition_st", req.source_text, req.target_lang, ("simplification", "final_text")
        )
        return out["final_text"], {k: v for k, v in out.items() if k == "simplification"}


class DecompositionTS(CLTSStrategy):
    name = StrategyName.DECOMPOSITION_TS
    calls_per_run = 2

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        translation = run.step("translate", req.source_text, req.target_lang, ("output",))["output"]
        final = run.step("simplify_in_lang", translation, req.target_lang, ("output",))["output"]
        return final, {"translation": translation}


class DecompositionST(CLTSStrategy):
    name = StrategyName.DECOMPOSITION_ST
    calls_per_run = 2

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        simplification = run.step("simplify", req.source_text, None, ("output",))["output"]
        final = run.step("translate", simplification, req.target_lang, ("output",))["output"]
        return final, {"simplification": simplification}


class TranslateOnly(Strategy):
    """Helper for "Ask in your own words": plain translation, no simplification
    (the 'translate' instruction)."""

    label = "translate_only"
    calls_per_run = 1

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        return run.step("translate", req.source_text, req.target_lang, ("output",))["output"], {}


class MonolingualSimplify(Strategy):
    """Helper for "Ask in your own words": simplify without translating
    (the 'simplify in {lang}' instruction)."""

    label = "simplify_only"
    calls_per_run = 1
    cross_lingual = False

    def _execute(self, run: _Run) -> tuple[str, dict[str, str]]:
        req = run.request
        out = run.step("simplify_in_lang", req.source_text, req.target_lang, ("output",))
        return out["output"], {}


STRATEGIES: dict[StrategyName, CLTSStrategy] = {
    s.name: s
    for s in (Direct(), CompositionTS(), CompositionST(), DecompositionTS(), DecompositionST())
}
_TRANSLATE_ONLY = TranslateOnly()
_SIMPLIFY_ONLY = MonolingualSimplify()


def get_strategy(name: StrategyName | str) -> CLTSStrategy:
    return STRATEGIES[StrategyName(name)]


def strategy_for(request: CLTSRequest) -> Strategy:
    if request.task == "translate":
        return _TRANSLATE_ONLY
    if request.task == "simplify":
        return _SIMPLIFY_ONLY
    return get_strategy(request.strategy)
