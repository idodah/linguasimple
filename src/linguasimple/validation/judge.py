"""LLM-as-judge for meaning preservation, additions, omissions and polarity.

The judge is called by code (it is a mandatory check, not an agent tool). Its scores are
estimates; issues derived from it are ERROR or CRITICAL so they trigger refinement.
"""

from __future__ import annotations

import logging
from typing import Any

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Issue, JudgeVerdict, Lang, LLMCall, Severity
from linguasimple.hebrew.transliteration import Transliteration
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


log = logging.getLogger(__name__)

TRANSLITERATION_SCHEMA: dict[str, Any] = strict_object_schema(
    {
        "words": {
            "type": "array",
            "items": strict_object_schema(
                {
                    "hebrew": {"type": "string"},
                    "usual_word": {"type": "boolean"},
                    "meaning_in_hebrew": {"type": "string"},
                    "better_word": {"type": "string"},
                }
            ),
        }
    }
)


class TransliterationCheck:
    """English words an answer writes in Hebrew letters (hebrew.transliteration finds them by
    spelling): one short model call asks whether each is the usual Hebrew word. Those that are
    not become errors, so the answer is revised (הברבר for "the barber" -> הספר)."""

    def __init__(self, llm: LLMClient, prompts: PromptRegistry, model: ModelSpec) -> None:
        self._llm = llm
        self._prompts = prompts.get("validation", "v1")
        self._model = model

    def check(
        self, source: str, output: str, words: list[Transliteration], target_lang: Lang
    ) -> tuple[list[Issue], list[LLMCall]]:
        variables = {
            "source": source,
            "output": output,
            "words": words,
            "target_lang": target_lang.english_name,
        }
        try:
            response = self._llm.complete(
                model=self._model,
                system=self._prompts.render("transliteration_system", **variables),
                user=self._prompts.render("transliteration_user", **variables),
                json_schema=TRANSLITERATION_SCHEMA,
                purpose="validation.transliteration",
            )
            answers = {a["hebrew"]: a for a in (response.data or {})["words"]}
        except Exception:  # an extra check: never fail validation because of it
            log.exception("transliteration check failed; skipped")
            return [], []
        issues = []
        for word in words:
            answer = answers.get(word.hebrew)
            if answer is None or answer["usual_word"]:
                continue
            meaning = (answer.get("meaning_in_hebrew") or "").strip()
            better = (answer.get("better_word") or "").strip()
            issues.append(
                Issue(
                    check="transliteration",
                    severity=Severity.ERROR,
                    message=(
                        f'"{word.hebrew}" writes the English word "{word.english}" in Hebrew '
                        "letters, but it is not the usual Hebrew word"
                        + (f" (in Hebrew it means: {meaning})" if meaning else "")
                        + f'. Translate "{word.english}"'
                        + (f" (e.g. {better})" if better else "")
                        + "; if that makes the same spelling repeat, keep it anyway or reword."
                    ),
                )
            )
        return issues, [response.call]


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
