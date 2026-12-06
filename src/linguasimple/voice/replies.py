"""What the real-time voice agent may say for each Mode B turn.

The speech gate holds in voice mode too: model-generated text is spoken only as SpeakableText
(validated, then prepared for speech). Everything else the agent says is a fixed app message.
Outputs that cannot be spoken (blocked by validation, or unverified explanations) go to the
room chat as text instead.
"""

from __future__ import annotations

from dataclasses import dataclass

from linguasimple.conversation import Session, Turn
from linguasimple.core.langid import detect_language
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import MorphAnalyzer
from linguasimple.speech_prep.prepare import prepare_for_speech

GREETING = (
    "Hi, this is LinguaSimple. Say a text and what to do with it, in English or Hebrew. "
    "שלום, אפשר לדבר איתי גם בעברית."
)
_BLOCKED = {
    Lang.EN: "I couldn't verify this result, so I won't read it aloud. It's in the chat.",
    Lang.HE: "לא הצלחתי לאמת את התוצאה, ולכן לא אקריא אותה. היא מופיעה בצ'אט.",
}
_EXPLAINED = {
    Lang.EN: "I wrote the explanation in the chat. Explanations aren't read aloud.",
    Lang.HE: "כתבתי את ההסבר בצ'אט. הסברים לא מוקראים.",
}


@dataclass(frozen=True)
class VoiceReply:
    speak: str  # SpeakableText.text or a fixed app message
    chat: str | None = None  # shown in the room chat, never spoken


def voice_reply(
    turn: Turn, session: Session, message: str, morph: MorphAnalyzer | None
) -> VoiceReply:
    lang = detect_language(message) or Lang.EN
    if turn.kind == "clts":
        assert turn.pipeline is not None
        outcome = turn.pipeline.outcome
        if outcome.validated is None:
            return VoiceReply(_BLOCKED[lang], chat=outcome.best.text)
        return VoiceReply(prepare_for_speech(outcome.validated, morph).text, chat=outcome.best.text)
    if turn.kind == "audio":
        assert session.last_validated is not None  # an audio turn needs a previous answer
        return VoiceReply(prepare_for_speech(session.last_validated, morph).text)
    if turn.kind == "explanation":
        return VoiceReply(_EXPLAINED[lang], chat=turn.reply)
    return VoiceReply(turn.reply)  # clarify: fixed help messages
