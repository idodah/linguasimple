"""Real-time voice mode: what the agent may speak (the speech gate) and what goes to chat.
No LiveKit needed: voice/replies.py holds the decisions, voice/agent.py only wires them."""

from __future__ import annotations

from typing import Any

from linguasimple.conversation import _HELP, Conversation, Session
from linguasimple.core.settings import load_config
from linguasimple.core.types import Lang
from linguasimple.orchestrator import Orchestrator
from linguasimple.voice.replies import _AGAIN, _BLOCKED, _EXPLAINED, voice_reply
from tests.conftest import FakeLLM
from tests.test_conversation import EN_TEXT, HE_OUT, FakeTTS, Script

SPOKEN = "מטופלים מעל גיל שישים וחמש לא צריכים לקחת יותר משתי טבליות ביום."


def _voice(script: Script) -> tuple[Conversation, FakeTTS, Session]:
    tts = FakeTTS()
    config = load_config()
    config.speech_prep.hebrew.backend = "llm"  # answered by the fake LLM; no local models
    orchestrator = Orchestrator(config, FakeLLM(script), tts)  # type: ignore[arg-type]
    return Conversation(orchestrator), tts, Session()


def test_validated_output_is_spoken_as_prepared_text_and_shown_as_written() -> None:
    script = Script()
    conv, tts, session = _voice(script)
    script.frames.append(
        {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": EN_TEXT, "target_language": "he"}
    )
    message = f"Translate into simple Hebrew: {EN_TEXT}"
    turn = conv.handle(session, message, speak=False)
    reply = voice_reply(turn, session, message, None)
    # Spoken as prepared, shown once as written (transcript), not repeated in the chat
    assert reply.speak == SPOKEN and reply.display == HE_OUT and reply.chat is None
    assert tts.spoken == []  # LiveKit's streaming TTS speaks it, not the file TTS

    # "Read it slower" in voice mode: speed changes, nothing is synthesized here
    script.frames.append(
        {"intent": "CHANGE_SPEAKING_SPEED", "speed_change": "slower", "uses_previous_output": True}
    )
    turn = conv.handle(session, "Read it slower", speak=False)
    assert turn.kind == "audio" and session.speed == 0.85 and tts.spoken == []
    again = voice_reply(turn, session, "Read it slower", None)
    assert again.speak == SPOKEN and again.display == HE_OUT


class EnglishOnly(Script):
    """Every CLTS attempt comes back in English: a critical failure for a Hebrew target."""

    def __call__(self, call: dict[str, Any]) -> str | dict[str, Any]:
        answer = super().__call__(call)
        if isinstance(answer, dict) and "final_text" in answer:
            return {"final_text": "Patients over 65 should take at most 2 tablets a day."}
        return answer


def test_blocked_output_is_never_spoken() -> None:
    script = EnglishOnly()
    conv, _, session = _voice(script)
    script.frames.append(
        {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": EN_TEXT, "target_language": "he"}
    )
    message = f"Translate into simple Hebrew: {EN_TEXT}"
    turn = conv.handle(session, message, speak=False)
    assert turn.pipeline is not None and turn.pipeline.outcome.validated is None
    reply = voice_reply(turn, session, message, None)
    assert reply.speak == _BLOCKED[Lang.EN]  # the user spoke English
    assert reply.chat is not None and "2 tablets" in reply.chat


def test_explanations_go_to_chat_not_speech() -> None:
    script = Script()
    conv, _, session = _voice(script)
    script.frames.append({"intent": "EXPLAIN_TERM", "term": "נוגדי קרישה"})
    message = "מה זה נוגדי קרישה?"
    turn = conv.handle(session, message, speak=False)
    reply = voice_reply(turn, session, message, None)
    assert reply.speak == _EXPLAINED[Lang.HE]
    assert reply.chat == "תרופה שמאטה קרישת דם."


def test_full_help_is_said_once_then_a_short_prompt() -> None:
    """Every unclear turn (background speech, a text with no request) repeated the full help."""
    script = Script()
    conv, _, session = _voice(script)
    replies = []
    for message in ("hmm", "the weather is nice", "שלום"):
        script.frames.append({"intent": "UNKNOWN"})
        turn = conv.handle(session, message, speak=False)
        assert turn.kind == "clarify"
        replies.append(voice_reply(turn, session, message, None))
    assert replies[0].speak == _HELP[Lang.EN]
    assert replies[1].speak == _AGAIN[Lang.EN]
    assert replies[2].speak == _AGAIN[Lang.HE] and replies[2].language is Lang.HE
    assert all(r.chat is None and r.display is None for r in replies)
