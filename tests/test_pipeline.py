from typing import Any

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.clts.strategies import StrategyContext
from linguasimple.core.gate import ValidatedOutput
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import CLTSRequest, Lang, OutcomeStatus, StrategyName
from linguasimple.validation.judge import Judge
from linguasimple.validation.pipeline import CLTSPipeline, Reviser, Validator
from tests.conftest import GOOD_VERDICT, FakeLLM

SOURCE = "Take 3 pills a day. Do not drive."


def make_pipeline(
    llm: FakeLLM, prompts: PromptRegistry, model: ModelSpec, max_refinements: int = 2
) -> CLTSPipeline:
    return CLTSPipeline(
        strategy_ctx=StrategyContext(llm, prompts, model),
        validator=Validator(Judge(llm, prompts, model)),
        reviser=Reviser(llm, prompts, model),
        max_refinements=max_refinements,
    )


def req() -> CLTSRequest:
    return CLTSRequest(
        source_text=SOURCE, source_lang=Lang.EN, target_lang=Lang.HE, strategy=StrategyName.DIRECT
    )


def scripted(generation: str, revisions: list[str], verdicts: list[dict[str, Any]]):
    revisions_iter, verdicts_iter = iter(revisions), iter(verdicts)

    def respond(call: dict[str, Any]) -> dict[str, Any]:
        if call["purpose"] == "validation.judge":
            return next(verdicts_iter)
        if call["purpose"] == "validation.revise":
            return {"final_text": next(revisions_iter)}
        return {"final_text": generation}

    return respond


def test_clean_output_is_verified_without_revision(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    llm = FakeLLM(scripted("קחו 3 כדורים ביום. אל תנהגו.", [], [GOOD_VERDICT]))
    outcome = make_pipeline(llm, prompts, model).run(req())
    assert outcome.status is OutcomeStatus.VERIFIED
    assert isinstance(outcome.validated, ValidatedOutput)
    assert [c["purpose"] for c in llm.calls] == ["clts.direct.direct", "validation.judge"]


def test_revision_fixes_changed_number(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(
        scripted("קחו 4 כדורים ביום. אל תנהגו.", ["קחו 3 כדורים ביום. אל תנהגו."], [GOOD_VERDICT])
    )
    outcome = make_pipeline(llm, prompts, model).run(req())
    # The first attempt fails the deterministic number check, so the judge is skipped for it.
    assert [a.kind for a in outcome.attempts] == ["initial", "revision"]
    assert outcome.best_index == 1
    assert outcome.status is OutcomeStatus.VERIFIED
    revise_call = next(c for c in llm.calls if c["purpose"] == "validation.revise")
    assert "'4'" in revise_call["user"]


def test_refinement_is_bounded_and_failure_blocks_speech(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    flipped = {**GOOD_VERDICT, "polarity_changed": True}
    llm = FakeLLM(scripted("קחו 3 כדורים. סעו.", ["קחו 3 כדורים. סעו."] * 5, [flipped] * 5))
    outcome = make_pipeline(llm, prompts, model, max_refinements=2).run(req())
    assert len(outcome.attempts) == 3
    assert outcome.status is OutcomeStatus.FAILED
    assert outcome.validated is None


def test_best_attempt_kept_when_revision_is_worse(
    prompts: PromptRegistry, model: ModelSpec
) -> None:
    omission = {**GOOD_VERDICT, "omitted_key_information": ["Do not drive"]}
    llm = FakeLLM(
        scripted(
            "קחו 3 כדורים ביום.",
            ["The English text"],  # wrong language: critical
            [omission],
        )
    )
    outcome = make_pipeline(llm, prompts, model, max_refinements=1).run(req())
    assert outcome.best_index == 0
    assert outcome.status is OutcomeStatus.PASSED_WITH_WARNINGS
    assert outcome.validated is not None and outcome.validated.text == "קחו 3 כדורים ביום."


def test_no_refinement_when_disabled(prompts: PromptRegistry, model: ModelSpec) -> None:
    llm = FakeLLM(scripted("Wrong language", [], []))
    outcome = make_pipeline(llm, prompts, model, max_refinements=0).run(req())
    assert len(outcome.attempts) == 1 and outcome.validated is None
