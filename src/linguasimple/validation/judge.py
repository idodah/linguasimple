"""LLM-as-judge for meaning preservation, additions, omissions and polarity.

The judge is called by code (it is a mandatory check, not an agent tool). Its scores are
estimates; issues derived from it are ERROR or CRITICAL so they trigger refinement.
"""

from __future__ import annotations

from typing import Any

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Issue, JudgeVerdict, Lang, LLMCall, Severity
from linguasimple.providers.llm import LLMClient, strict_object_schema

_LIST = {"type": "array", "items": {"type": "string"}}
_SCORE = {"type": "integer", "enum": [1, 2, 3, 4, 5]}

JUDGE_SCHEMA: dict[str, Any] = strict_object_schema(
    {
        "added_information": _LIST,
        "omitted_key_information": _LIST,
        "polarity_changed": {"type": "boolean"},
        "entity_errors": _LIST,
        "meaning_preservation": _SCORE,
        "simplicity": _SCORE,
        "fluency": _SCORE,
    }
)


class Judge:
    def __init__(self, llm: LLMClient, prompts: PromptRegistry, model: ModelSpec) -> None:
        self._llm = llm
        self._prompts = prompts.get("validation", "v1")
        self._model = model

    def evaluate(
        self, source: str, output: str, source_lang: Lang, target_lang: Lang
    ) -> tuple[JudgeVerdict, LLMCall]:
        variables = {
            "source": source,
            "output": output,
            "source_lang": source_lang.english_name,
            "target_lang": target_lang.english_name,
        }
        response = self._llm.complete(
            model=self._model,
            system=self._prompts.render("judge_system", **variables),
            user=self._prompts.render("judge_user", **variables),
            json_schema=JUDGE_SCHEMA,
            purpose="validation.judge",
        )
        return JudgeVerdict.model_validate(response.data), response.call


def verdict_to_issues(verdict: JudgeVerdict, expect_simpler: bool = True) -> list[Issue]:
    issues: list[Issue] = []
    if verdict.polarity_changed:
        issues.append(
            Issue(
                check="judge.polarity",
                severity=Severity.CRITICAL,
                message="A negation, modality or direction was reversed.",
            )
        )
    for item in verdict.added_information:
        issues.append(
            Issue(check="judge.addition", severity=Severity.ERROR, message=f"Added: {item}")
        )
    for item in verdict.omitted_key_information:
        issues.append(
            Issue(check="judge.omission", severity=Severity.ERROR, message=f"Omitted: {item}")
        )
    for item in verdict.entity_errors:
        issues.append(
            Issue(check="judge.entity", severity=Severity.ERROR, message=f"Entity: {item}")
        )
    if verdict.meaning_preservation <= 2:
        issues.append(
            Issue(
                check="judge.meaning",
                severity=Severity.ERROR,
                message=f"Meaning preservation scored {verdict.meaning_preservation}/5.",
            )
        )
    if verdict.fluency <= 2:
        issues.append(
            Issue(
                check="judge.fluency",
                severity=Severity.WARNING,
                message=f"Fluency scored {verdict.fluency}/5.",
            )
        )
    if expect_simpler and verdict.simplicity <= 2:
        issues.append(
            Issue(
                check="judge.simplicity",
                severity=Severity.WARNING,
                message=f"Simplicity scored {verdict.simplicity}/5.",
            )
        )
    return issues
