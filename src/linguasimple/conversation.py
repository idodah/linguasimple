"""Natural-language requests and follow-ups over a per-session context (the voice agent's turns).

The NLU decides what the user wants; this module decides what runs. Follow-ups reuse the
session's last validated output, so "read it slower" or "repeat" make no LLM call at all.
Session state lives in memory only and holds the minimum needed for follow-ups.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from linguasimple.agent.explain import Explanation
from linguasimple.core.gate import ValidatedOutput
from linguasimple.core.langid import detect_language, other_language
from linguasimple.core.types import CLTSRequest, Intent, IntentFrame, Lang, LLMCall, StrategyName
from linguasimple.orchestrator import Orchestrator, PipelineResult
from linguasimple.providers.tts import AudioResult
from linguasimple.reporting import STATUS_LABELS

SPEED_STEP = 0.15
MIN_SPEED, MAX_SPEED = 0.7, 1.2


@dataclass
class Session:
    strategy: StrategyName = StrategyName.DIRECT
    speed: float = 1.0
    last_request: CLTSRequest | None = None
    last_validated: ValidatedOutput | None = None
    last_audio: AudioResult | None = None
    help_given: bool = False  # voice mode: the full help is said once, then a short prompt
    # A translate/simplify request that came without its text ("translate the following
    # text", then a pause): the next message is taken as that text, unless it is a new request.
    pending: IntentFrame | None = None


@dataclass
class Turn:
    kind: Literal["clts", "audio", "explanation", "clarify"]
    frame: IntentFrame
    reply: str
    pipeline: PipelineResult | None = None
    audio: AudioResult | None = None
    explanation: Explanation | None = None
    calls: list[LLMCall] = field(default_factory=list)


_HELP = {
    Lang.EN: (
        "I can translate a text between English and Hebrew in simple words, simplify it without "
        "translating, explain a term, or read the last answer again (slower or faster). "
        "Paste or say the text together with what you want."
    ),
    Lang.HE: (
        "אני יכול לתרגם טקסט בין עברית לאנגלית במילים פשוטות, לפשט טקסט בלי לתרגם, "
        "להסביר מונח, או להקריא שוב את התשובה האחרונה (לאט יותר או מהר יותר). "
        "הדביקו או אמרו את הטקסט יחד עם הבקשה."
    ),
}
_NEED_TEXT = {
    Lang.EN: "Which text should I work on? Say or paste it now.",
    Lang.HE: "על איזה טקסט לעבוד? אמרו או הדביקו אותו עכשיו.",
}
_TEXT_INTENTS = (Intent.TRANSLATE_AND_SIMPLIFY, Intent.TRANSLATE, Intent.SIMPLIFY)
_NOTHING_YET = {
    Lang.EN: "There is no previous answer yet. Send a text first.",
    Lang.HE: "עדיין אין תשובה קודמת. שלחו קודם טקסט.",
}


class Conversation:
    def __init__(self, orchestrator: Orchestrator) -> None:
        self.o = orchestrator

    def handle(
        self,
        session: Session,
        message: str,
        attached_text: str | None = None,
        speak: bool = True,
    ) -> Turn:
        attached = (attached_text or "").strip() or None
        ui_lang = detect_language(message) or Lang.EN
        previous = session.last_validated
        frame, nlu_call = self.o.nlu.understand(
            message,
            has_attached_text=attached is not None,
            has_previous=previous is not None,
            previous_language=previous.language if previous else None,
        )
        frame = self._resume(session, frame, message, attached)
        turn = self._dispatch(session, frame, message, attached, speak, ui_lang)
        if nlu_call is not None:
            turn.calls.insert(0, nlu_call)
        return turn

    @staticmethod
    def _resume(
        session: Session, frame: IntentFrame, message: str, attached: str | None
    ) -> IntentFrame:
        """The message after a request that lacked its text: that text, under the pending
        request, unless the message is a request of its own (with its text, or another kind)."""
        pending, session.pending = session.pending, None
        if pending is None or attached is not None:
            return frame
        if frame.intent in _TEXT_INTENTS and frame.source_text:
            text = frame.source_text.strip()
            if text and text != message.strip():  # the NLU found an instruction and a text
                return frame
        elif frame.intent not in (*_TEXT_INTENTS, Intent.UNKNOWN):
            return frame  # explain, repeat, slower...: a new request
        return pending.model_copy(update={"source_text": message.strip()})

    # --- dispatch -----------------------------------------------------------------------------

    def _dispatch(
        self,
        session: Session,
        frame: IntentFrame,
        message: str,
        attached: str | None,
        speak: bool,
        ui_lang: Lang,
    ) -> Turn:
        intent = frame.intent
        if intent in (Intent.TRANSLATE_AND_SIMPLIFY, Intent.TRANSLATE, Intent.SIMPLIFY):
            return self._new_text(session, frame, attached, speak, ui_lang)
        if intent is Intent.EXPLAIN_TERM:
            return self._explain(session, frame, attached, ui_lang)
        if intent in (Intent.CHANGE_SPEAKING_SPEED, Intent.REPEAT_AUDIO):
            return self._audio(session, frame, ui_lang, speak)
        if intent in (Intent.CHANGE_SIMPLIFICATION_LEVEL, Intent.REGENERATE_RESPONSE):
            return self._redo(session, frame, speak, ui_lang)
        return Turn(kind="clarify", frame=frame, reply=_HELP[ui_lang])

    def _new_text(
        self, session: Session, frame: IntentFrame, attached: str | None, speak: bool, ui_lang: Lang
    ) -> Turn:
        text = attached or frame.source_text
        if text is None and frame.uses_previous_output and session.last_validated:
            text = session.last_validated.text
        if not text:
            session.pending = frame  # the next message is the text
            return Turn(kind="clarify", frame=frame, reply=_NEED_TEXT[ui_lang])

        source = detect_language(text) or Lang.EN
        if frame.intent is Intent.SIMPLIFY:
            target = frame.target_language or source
        else:
            target = frame.target_language or other_language(source)
        if source == target:
            task = "simplify"
        elif frame.intent is Intent.TRANSLATE:
            task = "translate"
        else:
            task = "translate_simplify"
        request = CLTSRequest(
            source_text=text,
            source_lang=source,
            target_lang=target,
            task=task,
            strategy=session.strategy,
            level=frame.level,
        )
        return self._run(session, frame, request, speak)

    def _redo(self, session: Session, frame: IntentFrame, speak: bool, ui_lang: Lang) -> Turn:
        last = session.last_request
        if last is None:
            return Turn(kind="clarify", frame=frame, reply=_NOTHING_YET[ui_lang])
        if frame.intent is Intent.REGENERATE_RESPONSE:
            request = last.model_copy(update={"regeneration": last.regeneration + 1})
        else:
            base = last.level or 2
            simpler = frame.level_change != "less_simple"
            level = min(3, base + 1) if simpler else max(1, base - 1)
            task = "translate_simplify" if last.task == "translate" else last.task
            request = last.model_copy(update={"level": level, "task": task, "regeneration": 0})
        return self._run(session, frame, request, speak)

    def _audio(self, session: Session, frame: IntentFrame, ui_lang: Lang, speak: bool) -> Turn:
        validated = session.last_validated
        if validated is None:
            return Turn(kind="clarify", frame=frame, reply=_NOTHING_YET[ui_lang])
        if frame.intent is Intent.CHANGE_SPEAKING_SPEED:
            step = -SPEED_STEP if frame.speed_change != "faster" else SPEED_STEP
            session.speed = round(min(MAX_SPEED, max(MIN_SPEED, session.speed + step)), 2)
        if not speak:  # the caller produces the audio itself (real-time voice mode)
            return Turn(kind="audio", frame=frame, reply=validated.text)
        if frame.intent is Intent.REPEAT_AUDIO and session.last_audio is not None:
            return Turn(kind="audio", frame=frame, reply=validated.text, audio=session.last_audio)
        _, audio = self.o.speak(validated, session.speed)
        session.last_audio = audio
        return Turn(kind="audio", frame=frame, reply=validated.text, audio=audio)

    def _explain(
        self, session: Session, frame: IntentFrame, attached: str | None, ui_lang: Lang
    ) -> Turn:
        if not frame.term:
            return Turn(kind="clarify", frame=frame, reply=_HELP[ui_lang])
        context = attached or (session.last_validated.text if session.last_validated else None)
        language = ui_lang
        explanation = self.o.explainer.explain(frame.term, language, context)
        return Turn(
            kind="explanation",
            frame=frame,
            reply=explanation.text,
            explanation=explanation,
            calls=list(explanation.calls),
        )

    def _run(self, session: Session, frame: IntentFrame, request: CLTSRequest, speak: bool) -> Turn:
        result = self.o.run(request, speak=speak, speed=session.speed)
        outcome = result.outcome
        session.last_request = request
        if outcome.validated is not None:
            session.last_validated = outcome.validated
            session.last_audio = result.audio
        reply = f"{outcome.best.text}\n\n_{STATUS_LABELS[outcome.status]}_"
        return Turn(
            kind="clts",
            frame=frame,
            reply=reply,
            pipeline=result,
            audio=result.audio,
            calls=outcome.all_calls,
        )
