"""What the real-time voice agent may say for each turn.

The speech gate holds in voice mode too: model-generated text is spoken only as SpeakableText
(validated, then prepared for speech). Everything else the agent says is a fixed app message.
Outputs that cannot be spoken (blocked by validation, or unverified explanations) go to the
room chat as text instead. A spoken result's transcript shows the validated text as written.
"""

from __future__ import annotations

from dataclasses import dataclass

from linguasimple.conversation import _HELP, Session, Turn
from linguasimple.core.langid import detect_language
from linguasimple.core.types import Lang
from linguasimple.speech_prep.prepare import SpeechPreparer

GREETING = (
    "Hi, this is LinguaSimple. Say a text and what to do with it, in English or Hebrew. "
    "שלום, אפשר לדבר איתי גם בעברית."
)
_BLOCKED = {
    Lang.EN: "I couldn't verify this result, so I won't read it aloud. It's in the chat.",
    Lang.HE: "לא הצלחתי לאמת את התוצאה, ולכן לא אקריא אותה. היא מופיעה בצ'אט.",
}
_AGAIN = {  # an unclear turn after the full help was given once
    Lang.EN: "I didn't catch a request. Say the text and what to do with it.",
    Lang.HE: "לא הבנתי את הבקשה. אמרו את הטקסט ומה לעשות איתו.",
}
_EXPLAINED = {
    Lang.EN: "I wrote the explanation in the chat. Explanations aren't read aloud.",
    Lang.HE: "כתבתי את ההסבר בצ'אט. הסברים לא מוקראים.",
}


@dataclass(frozen=True)
class VoiceReply:
    speak: str  # SpeakableText.speech_text or a fixed app message
    chat: str | None = None  # shown in the room chat, never spoken
    language: Lang | None = None  # language of `speak`, for the TTS language_code
    # The transcript of `speak` as the user should read it: SpeakableText.display_text (the
    # validated text, without speech nikud or spelled-out numbers). None: `speak` itself.
    display: str | None = None


def voice_reply(
    turn: Turn, session: Session, message: str, speech: SpeechPreparer | None
) -> VoiceReply:
    """Blocking (speech preparation may call a model): run it off the event loop."""
    speech = speech or SpeechPreparer()
    lang = detect_language(message) or Lang.EN
    if turn.kind == "clts":
        assert turn.pipeline is not None
        outcome = turn.pipeline.outcome
        if outcome.validated is None:
            return VoiceReply(_BLOCKED[lang], chat=outcome.best.text, language=lang)
        # Spoken, and shown once as written in the transcript; not posted to the chat too.
        speakable = speech.prepare(outcome.validated)
        return VoiceReply(
            speakable.speech_text, language=speakable.language, display=speakable.display_text
        )
    if turn.kind == "audio":
        assert session.last_validated is not None  # an audio turn needs a previous answer
        speakable = speech.prepare(session.last_validated)
        return VoiceReply(
            speakable.speech_text, language=speakable.language, display=speakable.display_text
        )
    if turn.kind == "explanation":
        return VoiceReply(_EXPLAINED[lang], chat=turn.reply, language=lang)
    # clarify: a fixed app message. The full help is said only the first time; every unclear
    # turn (background speech, a text with no request) used to repeat it.
    reply = turn.reply
    if reply in _HELP.values():
        if session.help_given:
            reply = _AGAIN[detect_language(reply) or lang]
        session.help_given = True
    return VoiceReply(reply, language=detect_language(reply))
