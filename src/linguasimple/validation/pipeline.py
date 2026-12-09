"""Generate -> validate -> refine (bounded) -> pick the best attempt -> mint ValidatedOutput."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.clts.strategies import StrategyContext, strategy_for
from linguasimple.core.gate import ValidatedOutput, _mint_validated
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import (
    Attempt,
    CLTSRequest,
    CLTSResult,
    Lang,
    LLMCall,
    OutcomeStatus,
    Severity,
    ValidationReport,
)
from linguasimple.hebrew.morphology import MorphAnalyzer
from linguasimple.hebrew.transliteration import transliterated_words
from linguasimple.providers.llm import LLMClient, string_fields
from linguasimple.validation.checks import hebrew_agreement_issues, run_deterministic_checks
from linguasimple.validation.judge import Judge, TransliterationCheck, verdict_to_issues

log = logging.getLogger(__name__)


class Validator:
    def __init__(
        self,
        judge: Judge | None,
        analyzer: MorphAnalyzer | None = None,
        transliteration: TransliterationCheck | None = None,
        vocalize: Callable[[str, str, Lang], str] | None = None,
        hints: Callable[[str, str], list[str]] | None = None,
    ) -> None:
        self._judge = judge
        self._analyzer = analyzer
        self._transliteration = transliteration
        # Hebrew answers are judged with nikud on dictionary homographs, chosen from the source:
        # the judge read a correct הספר ספר ("the barber counted") as "the book counted"
        # (meaning 2/5) and pushed the revision to a wrong word. The answer itself is unchanged.
        self._vocalize = vocalize
        # Revision hints for Hebrew: the dictionary word for a source word the answer lacks.
        self._hints = hints

    def validate(self, request: CLTSRequest, output: str) -> ValidationReport:
        issues = run_deterministic_checks(request.source_text, output, request.target_lang)
        if request.target_lang is Lang.HE and self._analyzer is not None and output.strip():
            issues += hebrew_agreement_issues(output, self._analyzer)
        report = ValidationReport(issues=issues)
        # Skip the (paid) judge when a cheap check already failed critically.
        if self._judge is None or report.count(Severity.CRITICAL):
            return report
        calls = []
        if (
            self._transliteration is not None
            and request.source_lang is Lang.EN
            and request.target_lang is Lang.HE
            and (words := transliterated_words(request.source_text, output))
        ):
            found, calls = self._transliteration.check(
                request.source_text, output, words, request.target_lang
            )
            issues = [*issues, *found]
        judged = output
        if self._vocalize is not None and request.target_lang is Lang.HE:
            try:
                judged = self._vocalize(output, request.source_text, request.source_lang)
            except Exception:
                log.exception("homograph nikud for the judge failed; judging the plain text")
        verdict, call = self._judge.evaluate(
            request.source_text, judged, request.source_lang, request.target_lang
        )
        report = ValidationReport(
            issues=[
                *issues,
                *verdict_to_issues(verdict, expect_simpler=request.task != "translate"),
            ],
            judge=verdict,
            calls=[*calls, call],
        )
        if report.needs_revision and self._hints is not None and request.target_lang is Lang.HE:
            report.hints = self._hints(request.source_text, output)
        return report


class Reviser:
    def __init__(self, llm: LLMClient, prompts: PromptRegistry, model: ModelSpec) -> None:
        self._llm = llm
        self._prompts = prompts.get("validation", "v1")
        self._model = model

    def revise(
        self, request: CLTSRequest, draft: str, report: ValidationReport
    ) -> tuple[str, LLMCall]:
        variables = {
            "source": request.source_text,
            "draft": draft,
            "source_lang": request.source_lang.english_name,
            "target_lang": request.target_lang.english_name,
            "issues": [i.message for i in report.issues if i.severity is not Severity.WARNING],
            "hints": report.hints,
        }
        response = self._llm.complete(
            model=self._model,
            system=self._prompts.render("revise_system", **variables),
            user=self._prompts.render("revise_user", **variables),
            json_schema=string_fields("final_text"),
            purpose="validation.revise",
        )
        data = response.data or {}
        return str(data.get("final_text", "")).strip(), response.call


@dataclass
class Outcome:
    result: CLTSResult
    attempts: list[Attempt]
    best_index: int
    validated: ValidatedOutput | None

    @property
    def best(self) -> Attempt:
        return self.attempts[self.best_index]

    @property
    def status(self) -> OutcomeStatus:
        return self.best.report.status

    @property
    def all_calls(self) -> list[LLMCall]:
        calls = list(self.result.calls)
        for attempt in self.attempts:
            calls.extend(attempt.calls)
            calls.extend(attempt.report.calls)
        return calls


def _rank(attempt: Attempt, index: int) -> tuple[int, int, int, int]:
    """Lower is better: fewer critical, then fewer errors, then higher meaning, then later."""
    report = attempt.report
    meaning = report.judge.meaning_preservation if report.judge else 0
    return (report.count(Severity.CRITICAL), report.count(Severity.ERROR), -meaning, -index)


class CLTSPipeline:
    def __init__(
        self,
        strategy_ctx: StrategyContext,
        validator: Validator,
        reviser: Reviser,
        max_refinements: int,
    ) -> None:
        self._ctx = strategy_ctx
        self._validator = validator
        self._reviser = reviser
        self._max_refinements = max_refinements

    def validate_text(
        self, request: CLTSRequest, text: str
    ) -> tuple[ValidationReport, ValidatedOutput | None]:
        """Validate a given text against the request (no generation, no revision). For
        evaluations that speak fixed texts: they still pass the same checks as app output."""
        report = self._validator.validate(request, text)
        if report.status is OutcomeStatus.FAILED:
            return report, None
        return report, _mint_validated(
            text,
            request.target_lang,
            report.status,
            source_text=request.source_text,
            source_lang=request.source_lang,
        )

    def run(self, request: CLTSRequest) -> Outcome:
        result = strategy_for(request).run(request, self._ctx)
        attempts = [
            Attempt(
                kind="initial",
                text=result.final_text,
                report=self._validator.validate(request, result.final_text),
            )
        ]
        while attempts[-1].report.needs_revision and len(attempts) <= self._max_refinements:
            text, call = self._reviser.revise(request, attempts[-1].text, attempts[-1].report)
            attempts.append(
                Attempt(
                    kind="revision",
                    text=text,
                    report=self._validator.validate(request, text),
                    calls=[call],
                )
            )
        best_index = min(range(len(attempts)), key=lambda i: _rank(attempts[i], i))
        best = attempts[best_index]
        validated = None
        if best.report.status is not OutcomeStatus.FAILED:
            validated = _mint_validated(
                best.text,
                request.target_lang,
                best.report.status,
                source_text=request.source_text,
                source_lang=request.source_lang,
            )
        return Outcome(result=result, attempts=attempts, best_index=best_index, validated=validated)
