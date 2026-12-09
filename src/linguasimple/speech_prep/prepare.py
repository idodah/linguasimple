"""TTS front-end: turns a ValidatedOutput into SpeakableText.

Runs after translation, simplification, validation and revision, immediately before synthesis,
and only on the final validated text. The display text is never modified: SpeakableText keeps
it next to the speech text.

All languages: markup removal, bidi-control removal, Unicode NFC, whitespace normalization.
Hebrew, in order:
1. Normalization: dates, times, currencies, units, numbers (with gender agreement),
   percentages, Hebrew acronyms and (optionally) Latin acronyms become the words a speaker
   would say. Checked by speech_prep.checks: no Hebrew word lost, no digit added.
2. Diacritization (optional): nikud from the source-aware LLM or the local Dicta model,
   selective or full. Checked: only marks added, every character kept.
Code-switching (optional, after normalization): listed English words in a Hebrew answer become
   vocalized Hebrew transliterations; Hebrew terms in an English answer become romanizations
   (speech_prep.code_switch).
3. Homographs (optional): words in the pronunciation dictionary get the reading that grammar,
   the source text or the Hebrew context points to (speech_prep.homographs). Same check.
A failed step falls back (normalization -> the original text; nikud -> no nikud), is logged
and recorded in the SpeechPrepReport. Speech preparation never raises on these failures.
"""

from __future__ import annotations

import logging
import re
import threading
import time
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

from linguasimple.core.gate import SpeakableText, ValidatedOutput, _mint_speakable
from linguasimple.core.settings import HebrewSpeechConfig
from linguasimple.core.types import Lang, LLMCall
from linguasimple.hebrew.acronyms import expand_acronyms
from linguasimple.hebrew.dates import verbalize_dates_and_times
from linguasimple.hebrew.morphology import MorphAnalyzer, counted_genders, preceding_genders
from linguasimple.hebrew.numbers import normalize_shekel, verbalize_numbers
from linguasimple.hebrew.units import normalize_currency, normalize_units, spell_latin_acronyms
from linguasimple.speech_prep.articles import resolve_articles
from linguasimple.speech_prep.checks import normalization_issues
from linguasimple.speech_prep.code_switch import CodeSwitchLexicon
from linguasimple.speech_prep.homographs import HomographResolver
from linguasimple.speech_prep.nikud import (
    DiacritizationRequest,
    Diacritizer,
    fully_vocalized,
    has_hebrew,
    has_nikud,
    merge_given_nikud,
    nikud_coverage,
    preserves_letters,
    restore_matres,
    strip_nikud,
)
from linguasimple.speech_prep.stress import StressLexicon, resolve_stress

log = logging.getLogger(__name__)

_BIDI_CONTROLS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\u061c]")
_MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.MULTILINE)
_EMPHASIS = re.compile(r"(\*\*|__|\*(?!\d)|`)")  # not the star of a code: *2700
_SPACES = re.compile(r"[ \t]+")


def normalize_for_speech(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _BIDI_CONTROLS.sub("", text)
    text = _MARKDOWN_HEADING.sub("", text)
    text = _EMPHASIS.sub("", text)
    lines = []
    for raw in text.splitlines():
        line = _SPACES.sub(" ", _BULLET.sub("", raw)).strip()
        if not line:
            continue
        # A bullet or heading without final punctuation becomes its own sentence (natural pause).
        if line[-1] not in ".!?:;,…":
            line += "."
        lines.append(line)
    return " ".join(lines)


def speech_text(
    text: str,
    language: Lang,
    analyzer: MorphAnalyzer | None = None,
    latin_acronyms: str = "keep",
) -> str:
    """The normalized text a TTS engine will read (before nikud). Order matters: dates/times
    before numbers (numbers skip anything with / or :), currencies and units before numbers
    (the unit word sets the gender), numbers before acronyms (units like מ״ג set gender).
    With an analyzer, number gender comes from DictaBERT's parse of the text at that point."""
    text = normalize_for_speech(text)
    if language is Lang.HE:
        text = verbalize_dates_and_times(text)
        text = normalize_shekel(normalize_units(normalize_currency(text)))
        counted = preceding = None
        if analyzer is not None:
            try:
                analysis = analyzer.analyze(text)
                counted, preceding = counted_genders(analysis), preceding_genders(analysis)
            except Exception:  # the rule-based fallback is always available
                log.exception("morphological analysis failed; using rule-based number gender")
        text = verbalize_numbers(text, counted, preceding=preceding)
        text = expand_acronyms(text)
        if latin_acronyms == "spell":
            text = spell_latin_acronyms(text)
    return text


@dataclass
class SpeechPrepReport:
    """What speech preparation did, for logs and evaluation reports (no reasoning text)."""

    normalized: bool = True
    diacritization: str = "off"  # off | selective | full (what was applied)
    backend: str | None = None
    model: str | None = None
    nikud_coverage: float = 0.0
    fallback: str | None = None  # why a step fell back, if one did
    validation_failures: list[str] = field(default_factory=list)
    latency_s: dict[str, float] = field(default_factory=dict)
    calls: list[LLMCall] = field(default_factory=list)
    given_nikud_words: int = 0  # words whose explicit nikud was kept over the model's
    ipa: str | None = None  # RenikudPlus backends (diagnostics only; never spoken)
    pronunciation_conflicts: list[dict[str, Any]] = field(default_factory=list)
    homographs: list[dict[str, Any]] = field(default_factory=list)  # dictionary decisions
    code_switching: list[dict[str, Any]] = field(default_factory=list)  # rewritten words
    articles: list[dict[str, Any]] = field(default_factory=list)  # hidden-article decisions
    stress: list[dict[str, Any]] = field(default_factory=list)  # stress-pair decisions
    speaker_gender: str = "unknown"
    listener_gender: str = "unknown"

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["calls"] = [c.model_dump() for c in self.calls]
        return data


class SpeechPreparer:
    """Validated text -> SpeakableText. One per orchestrator; results are memoized, so
    "read it again" or "slower" reuse the prepared text without another model call."""

    def __init__(
        self,
        config: HebrewSpeechConfig | None = None,
        analyzer: MorphAnalyzer | None = None,
        diacritizer: Diacritizer | None = None,
        memo_size: int = 64,
        homographs: HomographResolver | None = None,
        code_switch: CodeSwitchLexicon | None = None,
        romanize: Callable[[str], str | None] | None = None,
        code_switch_languages: frozenset[Lang] = frozenset({Lang.HE, Lang.EN}),
        stress: StressLexicon | None = None,
        g2p: Any = None,
    ) -> None:
        self.config = config or HebrewSpeechConfig(diacritization="off")
        self.analyzer = analyzer
        self.diacritizer = diacritizer
        self.homographs = homographs
        self.code_switch = code_switch
        self.romanize = romanize  # English answers: unlisted Hebrew words (with code_switch)
        self.code_switch_languages = code_switch_languages  # answers whose voice it applies to
        self.stress = stress
        self.g2p = g2p  # RenikudPlus: its stress, for the stress report
        self._memo: OrderedDict[tuple[Any, ...], SpeakableText] = OrderedDict()
        self._memo_size = memo_size
        self._lock = threading.Lock()

    def prepare(
        self,
        validated: ValidatedOutput,
        speaker_gender: str | None = None,
        listener_gender: str | None = None,
    ) -> SpeakableText:
        """Genders (unknown|male|female) override speech_prep.hebrew.renikud for this text."""
        if not isinstance(validated, ValidatedOutput):
            raise TypeError("speech preparation only accepts ValidatedOutput")
        key = (
            validated.text,
            validated.language,
            validated.source_text,
            validated.source_lang,
            speaker_gender,
            listener_gender,
        )
        with self._lock:
            if (hit := self._memo.get(key)) is not None:
                self._memo.move_to_end(key)
                return hit
        text, report = self.prepare_text(
            validated.text,
            validated.language,
            validated.source_text,
            validated.source_lang,
            speaker_gender,
            listener_gender,
        )
        speakable = _mint_speakable(text, validated.text, validated.language, report)
        with self._lock:
            self._memo[key] = speakable
            while len(self._memo) > self._memo_size:
                self._memo.popitem(last=False)
        return speakable

    def prepare_text(
        self,
        display: str,
        language: Lang,
        source_text: str = "",
        source_lang: Lang | None = None,
        speaker_gender: str | None = None,
        listener_gender: str | None = None,
    ) -> tuple[str, SpeechPrepReport]:
        """The speech text and report for a display text (no gate token: for evaluation; the
        app goes through prepare())."""
        report = SpeechPrepReport(
            speaker_gender=speaker_gender or self.config.renikud.speaker_gender,
            listener_gender=listener_gender or self.config.renikud.listener_gender,
        )
        start = time.perf_counter()
        original = normalize_for_speech(display)  # the fallback: the text as written
        text, issues = original, []
        if self.config.normalize:
            try:
                text = speech_text(display, language, self.analyzer, self.config.latin_acronyms)
                issues = normalization_issues(display, text) if language is Lang.HE else []
            except Exception as exc:
                log.exception("speech normalization failed; speaking the original text")
                text, issues = original, [f"normalization error: {exc}"]
        report.normalized = self.config.normalize and not issues
        if issues:
            report.validation_failures += issues
            report.fallback = "normalization check failed; original text spoken"
            text = original
        if self.code_switch is not None and language in self.code_switch_languages:
            if language is Lang.HE:
                text, report.code_switching = self.code_switch.for_hebrew_voice(text)
            elif language is Lang.EN:
                text, report.code_switching = self.code_switch.for_english_voice(
                    text, self.romanize
                )
        report.latency_s["normalize"] = round(time.perf_counter() - start, 4)

        if language is Lang.HE:
            if not self.config.source_aware:
                source_text, source_lang = "", None
            before_nikud = text
            text = self._diacritize(text, display, source_text, source_lang, report)
            if self.homographs is not None:
                text = self._resolve_homographs(
                    text, before_nikud, source_text, source_lang, report
                )
            if self.config.hidden_article and self.analyzer is not None and has_nikud(text):
                text = self._resolve_articles(text, source_text, source_lang, report)
            if self.stress is not None and self.analyzer is not None and has_nikud(text):
                text = self._resolve_stress(text, source_text, source_lang, report)

        if report.validation_failures:
            log.warning("speech prep validation failed: %s", "; ".join(report.validation_failures))
        log.info(
            "speech prep: lang=%s nikud=%s backend=%s model=%s coverage=%.2f given=%d "
            "conflicts=%d homographs=%d/%d latency=%s calls=%d",
            language.value,
            report.diacritization,
            report.backend,
            report.model,
            report.nikud_coverage,
            report.given_nikud_words,
            len(report.pronunciation_conflicts),
            sum(d["changed"] for d in report.homographs),
            len(report.homographs),
            report.latency_s,
            len(report.calls),
        )
        return text, report

    def _diacritize(
        self,
        text: str,
        display: str,
        source_text: str,
        source_lang: Lang | None,
        report: SpeechPrepReport,
    ) -> str:
        mode = self.config.diacritization
        if mode == "off" or self.diacritizer is None or not has_hebrew(text):
            return text
        if fully_vocalized(text):
            # Explicit nikud on every word: spoken as written, no model runs.
            report.diacritization = "given"
            report.nikud_coverage = round(nikud_coverage(text), 3)
            return text
        if len(text) > self.config.max_chars:
            report.fallback = f"text longer than {self.config.max_chars} characters; no nikud"
            return text
        entities: tuple[str, ...] = ()
        if self.analyzer is not None:
            try:  # cached: validation already analyzed this text
                found = self.analyzer.analyze(display).entities
                entities = tuple(dict.fromkeys(e.text for e in found))
            except Exception:
                log.debug("entity lookup failed", exc_info=True)
        # Models get plain letters (RenikudPlus garbles nikud input; Dicta's handling of it is
        # undocumented). Explicit nikud is merged back below.
        plain = unicodedata.normalize("NFC", strip_nikud(text))
        request = DiacritizationRequest(
            text=plain,
            display_text=display,
            source_text=source_text if source_lang else "",
            source_lang=source_lang,
            mode=mode,
            entities=entities,
            speaker_gender=report.speaker_gender,
            listener_gender=report.listener_gender,
        )
        start = time.perf_counter()
        try:
            result = self.diacritizer.diacritize(request)
        except Exception as exc:
            log.exception("diacritization failed; speaking without nikud")
            report.validation_failures.append(f"diacritization error: {exc}")
            report.fallback = "diacritization failed; no nikud"
            return text
        finally:
            report.latency_s["diacritize"] = round(time.perf_counter() - start, 4)
        report.calls += result.calls
        report.backend, report.model = result.backend, result.model
        report.ipa = result.ipa or None
        report.pronunciation_conflicts = result.conflicts
        # Defective spelling (a dropped ו/י) is repaired; any other change is rejected below.
        vocalized = (restore_matres(plain, result.text) or result.text) if result.text else ""
        if not vocalized or not preserves_letters(plain, vocalized):
            report.validation_failures.append(
                f"diacritization changed the text ({result.backend}); nikud dropped"
            )
            report.fallback = "diacritization check failed; no nikud"
            return text
        if has_nikud(text):
            vocalized, report.given_nikud_words = merge_given_nikud(text, vocalized)
        report.diacritization = result.mode
        report.nikud_coverage = round(nikud_coverage(vocalized), 3)
        return vocalized

    def _resolve_articles(
        self, text: str, source_text: str, source_lang: Lang | None, report: SpeechPrepReport
    ) -> str:
        assert self.analyzer is not None
        return _articles_step(text, self.analyzer, source_text, source_lang, report)

    def _resolve_stress(
        self, text: str, source_text: str, source_lang: Lang | None, report: SpeechPrepReport
    ) -> str:
        assert self.stress is not None and self.analyzer is not None
        start = time.perf_counter()
        try:
            marked, decisions = resolve_stress(
                text,
                self.stress,
                self.analyzer,
                self.g2p,
                source_text,
                source_lang,
                write_marks=self.config.renikud.stress_marks != "off",
            )
        except Exception as exc:
            log.exception("stress step failed; keeping the model's stress")
            report.validation_failures.append(f"stress error: {exc}")
            return text
        finally:
            report.latency_s["stress"] = round(time.perf_counter() - start, 4)
        if not preserves_letters(text, marked):
            report.validation_failures.append("stress step changed the letters; ignored")
            return text
        report.stress = [d.as_dict() for d in decisions]
        if decisions:
            log.info(
                "stress: %s", ", ".join(f"{d.word}:{d.stress} ({d.evidence})" for d in decisions)
            )
        return marked

    def _resolve_homographs(
        self,
        text: str,
        before_nikud: str,
        source_text: str,
        source_lang: Lang | None,
        report: SpeechPrepReport,
    ) -> str:
        assert self.homographs is not None
        start = time.perf_counter()
        try:
            resolved, decisions = self.homographs.resolve(
                text, before_nikud, source_text, source_lang, analyzer=self.analyzer
            )
        except Exception as exc:
            log.exception("homograph resolution failed; keeping the model's readings")
            report.validation_failures.append(f"homograph error: {exc}")
            return text
        finally:
            report.latency_s["homographs"] = round(time.perf_counter() - start, 4)
        if not preserves_letters(text, resolved):
            report.validation_failures.append("homograph dictionary changed the letters; ignored")
            return text
        report.homographs = [d.as_dict() for d in decisions]
        if any(d.changed for d in decisions):
            report.nikud_coverage = round(nikud_coverage(resolved), 3)
            log.info(
                "homographs: %s",
                ", ".join(f"{d.word}->{d.reading} ({d.evidence})" for d in decisions if d.changed),
            )
        return resolved


def _articles_step(
    text: str,
    analyzer: MorphAnalyzer,
    source_text: str,
    source_lang: Lang | None,
    report: SpeechPrepReport,
) -> str:
    start = time.perf_counter()
    try:
        decided = frozenset(str(d["word"]) for d in report.homographs)
        resolved, decisions = resolve_articles(
            text, analyzer, source_text, source_lang, skip=decided
        )
    except Exception as exc:
        log.exception("hidden-article step failed; keeping the model's readings")
        report.validation_failures.append(f"article error: {exc}")
        return text
    finally:
        report.latency_s["articles"] = round(time.perf_counter() - start, 4)
    if not preserves_letters(text, resolved):
        report.validation_failures.append("article step changed the letters; ignored")
        return text
    report.articles = [d.as_dict() for d in decisions]
    changed = [d for d in decisions if d.changed]
    if changed:
        log.info("articles: %s", ", ".join(f"{d.word}->{d.spoken} ({d.evidence})" for d in changed))
    return resolved


def prepare_for_speech(
    validated: ValidatedOutput, analyzer: MorphAnalyzer | None = None
) -> SpeakableText:
    """Normalization only (no nikud). The app uses SpeechPreparer, built by the orchestrator."""
    return SpeechPreparer(analyzer=analyzer).prepare(validated)
