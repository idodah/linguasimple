"""Plain summaries of an Outcome, shared by the CLI and the UI."""

from __future__ import annotations

from typing import Any

from linguasimple.core.types import LLMCall, OutcomeStatus, Severity
from linguasimple.validation.pipeline import Outcome

STATUS_LABELS = {
    OutcomeStatus.VERIFIED: "Verified: no issues found",
    OutcomeStatus.PASSED_WITH_WARNINGS: "Passed with warnings: review the issues below",
    OutcomeStatus.FAILED: "Not verified: a critical check failed, speech is blocked",
}


def usage_totals(calls: list[LLMCall]) -> dict[str, Any]:
    costs = [c.cost_usd for c in calls if not c.cached]
    known = all(c is not None for c in costs)
    return {
        "llm_calls": len(calls),
        "cached_calls": sum(c.cached for c in calls),
        "input_tokens": sum(c.input_tokens for c in calls),
        "output_tokens": sum(c.output_tokens for c in calls),
        "llm_latency_s": round(sum(c.latency_s for c in calls), 2),
        "cost_usd": round(sum(c or 0 for c in costs), 5) if known else None,
    }


def attempts_table(outcome: Outcome) -> list[dict[str, Any]]:
    rows = []
    for i, attempt in enumerate(outcome.attempts):
        judge = attempt.report.judge
        rows.append(
            {
                "attempt": i,
                "kind": attempt.kind,
                "chosen": i == outcome.best_index,
                "status": attempt.report.status.value,
                "critical": attempt.report.count(Severity.CRITICAL),
                "errors": attempt.report.count(Severity.ERROR),
                "warnings": attempt.report.count(Severity.WARNING),
                "meaning": judge.meaning_preservation if judge else None,
                "simplicity": judge.simplicity if judge else None,
                "fluency": judge.fluency if judge else None,
            }
        )
    return rows


def outcome_summary(outcome: Outcome) -> dict[str, Any]:
    best = outcome.best
    return {
        "status": outcome.status.value,
        "strategy": outcome.result.request.strategy.value,
        "prompt_hash": outcome.result.prompt_hash,
        "final_text": best.text,
        "intermediates": outcome.result.intermediates,
        "issues": [i.model_dump(mode="json") for i in best.report.issues],
        "judge": best.report.judge.model_dump() if best.report.judge else None,
        "attempts": attempts_table(outcome),
        "usage": usage_totals(outcome.all_calls),
    }
