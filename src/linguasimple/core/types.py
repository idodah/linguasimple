"""Shared data types: languages, strategies, requests, results and validation reports."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Lang(StrEnum):
    EN = "en"
    HE = "he"

    @property
    def english_name(self) -> str:
        return {Lang.EN: "English", Lang.HE: "Hebrew"}[self]


DIRECTIONS: dict[str, tuple[Lang, Lang]] = {
    "en-he": (Lang.EN, Lang.HE),
    "he-en": (Lang.HE, Lang.EN),
}


class StrategyName(StrEnum):
    """The five CLTS strategies. Composition = one call, Decomposition = two calls."""

    DIRECT = "direct"
    COMPOSITION_TS = "composition_ts"
    COMPOSITION_ST = "composition_st"
    DECOMPOSITION_TS = "decomposition_ts"
    DECOMPOSITION_ST = "decomposition_st"


Address = Literal["masculine", "feminine", "plural"]

# What to do with the source text. The five CLTS strategies apply to translate_simplify;
# translate and simplify (monolingual) are single-call helper tasks reachable from the
# "Ask in your own words" tab.
Task = Literal["translate_simplify", "translate", "simplify"]


class CLTSRequest(BaseModel):
    source_text: str = Field(min_length=1)
    source_lang: Lang
    target_lang: Lang
    task: Task = "translate_simplify"
    strategy: StrategyName = StrategyName.DIRECT
    level: Literal[1, 2, 3] | None = None
    address: Address | None = None
    regeneration: int = 0  # > 0 bypasses the response cache to get a fresh answer


class Intent(StrEnum):
    TRANSLATE_AND_SIMPLIFY = "TRANSLATE_AND_SIMPLIFY"
    TRANSLATE = "TRANSLATE"
    SIMPLIFY = "SIMPLIFY"
    EXPLAIN_TERM = "EXPLAIN_TERM"
    REGENERATE_RESPONSE = "REGENERATE_RESPONSE"
    CHANGE_SIMPLIFICATION_LEVEL = "CHANGE_SIMPLIFICATION_LEVEL"
    CHANGE_SPEAKING_SPEED = "CHANGE_SPEAKING_SPEED"
    REPEAT_AUDIO = "REPEAT_AUDIO"
    UNKNOWN = "UNKNOWN"


class IntentFrame(BaseModel):
    """What the user wants, separated from the text they want it done to."""

    intent: Intent
    target_language: Lang | None = None
    source_text: str | None = None  # text to process, copied verbatim from the message
    uses_previous_output: bool = False
    level: Literal[1, 2, 3] | None = None
    level_change: Literal["simpler", "less_simple"] | None = None
    speed_change: Literal["slower", "faster"] | None = None
    term: str | None = None
    method: Literal["llm", "rules"] = "llm"


class LLMCall(BaseModel):
    """Accounting record for one LLM call (no prompt or output text is stored here)."""

    purpose: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    cached: bool = False
    cost_usd: float | None = None


class CLTSResult(BaseModel):
    request: CLTSRequest
    final_text: str
    intermediates: dict[str, str] = Field(default_factory=dict)
    prompt_hash: str
    calls: list[LLMCall] = Field(default_factory=list)


class Severity(StrEnum):
    CRITICAL = "critical"  # blocks speech
    ERROR = "error"  # triggers refinement; speech allowed with a warning if it persists
    WARNING = "warning"  # shown only


class Issue(BaseModel):
    check: str
    severity: Severity
    message: str


class JudgeVerdict(BaseModel):
    meaning_preservation: int = Field(ge=1, le=5)
    simplicity: int = Field(ge=1, le=5)
    fluency: int = Field(ge=1, le=5)
    added_information: list[str] = Field(default_factory=list)
    omitted_key_information: list[str] = Field(default_factory=list)
    polarity_changed: bool = False
    entity_errors: list[str] = Field(default_factory=list)


class OutcomeStatus(StrEnum):
    VERIFIED = "verified"  # no issues found
    PASSED_WITH_WARNINGS = "passed_with_warnings"  # no critical issues; speech allowed
    FAILED = "failed"  # critical issue remains; speech blocked


class ValidationReport(BaseModel):
    issues: list[Issue] = Field(default_factory=list)
    judge: JudgeVerdict | None = None
    calls: list[LLMCall] = Field(default_factory=list)
    hints: list[str] = Field(default_factory=list)  # for the revision only (not issues)

    def count(self, severity: Severity) -> int:
        return sum(1 for i in self.issues if i.severity is severity)

    @property
    def needs_revision(self) -> bool:
        return self.count(Severity.CRITICAL) + self.count(Severity.ERROR) > 0

    @property
    def status(self) -> OutcomeStatus:
        if self.count(Severity.CRITICAL):
            return OutcomeStatus.FAILED
        if self.issues:
            return OutcomeStatus.PASSED_WITH_WARNINGS
        return OutcomeStatus.VERIFIED


class Attempt(BaseModel):
    kind: Literal["initial", "revision"]
    text: str
    report: ValidationReport
    calls: list[LLMCall] = Field(default_factory=list)
