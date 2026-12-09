from typing import Any

import pytest

from linguasimple.conversation import Conversation, Session
from linguasimple.core.gate import SpeakableText, require_speakable
from linguasimple.core.settings import load_config
from linguasimple.core.types import Intent, Lang
from linguasimple.orchestrator import Orchestrator
from linguasimple.providers.tts import AudioResult
from tests.conftest import GOOD_VERDICT, FakeLLM

EN_TEXT = "Patients over 65 should not take more than 2 tablets per day."
HE_OUT = "מטופלים מעל גיל 65 לא צריכים לקחת יותר מ-2 טבליות ביום."


class FakeTTS:
    name = "fake"

    def __init__(self) -> None:
        self.spoken: list[tuple[str, float]] = []

    def synthesize(self, speakable: SpeakableText, speed: float = 1.0) -> AudioResult:
        speakable = require_speakable(speakable)
        self.spoken.append((speakable.text, speed))
        return AudioResult(b"mp3" * 100, "audio/mpeg", "fake", "v", 0.0, cached=False)


class Script:
    """Answers NLU with the next queued frame; CLTS, judge and agent calls with fixed outputs."""

    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []

    def __call__(self, call: dict[str, Any]) -> dict[str, Any]:
        purpose = call["purpose"]
        if purpose == "nlu.route_request":
            return self.frames.pop(0)
        if purpose == "validation.judge":
            return GOOD_VERDICT
        if purpose == "agent.explain_term":
            return {
                "text": "תרופה שמאטה קרישת דם.",
                "tool_calls": [("lookup_glossary", {"term": "נוגדי קרישה"})],
            }
        if call.get("schema", {}).get("required") == ["output"]:
            return {"output": HE_OUT if "Hebrew" in call["user"] else "Simple English text."}
        return {"final_text": HE_OUT}


@pytest.fixture
def setup() -> tuple[Conversation, Script, FakeLLM, FakeTTS, Session]:
    script = Script()
    llm = FakeLLM(script)
    tts = FakeTTS()
    config = load_config()
    # The LLM nikud backend (answered by the fake LLM): no local models in these tests.
    config.speech_prep.hebrew.backend = "llm"
    orchestrator = Orchestrator(config, llm, tts)  # type: ignore[arg-type]
    return Conversation(orchestrator), script, llm, tts, Session()


def purposes(llm: FakeLLM) -> list[str]:
    return [c["purpose"] for c in llm.calls]


def test_translate_and_simplify_then_follow_ups(setup) -> None:
    conv, script, llm, tts, session = setup

    script.frames.append(
        {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": EN_TEXT, "target_language": "he"}
    )
    turn = conv.handle(session, f"Translate into simple Hebrew: {EN_TEXT}")
    assert turn.kind == "clts" and turn.pipeline is not None
    request = turn.pipeline.outcome.result.request
    assert (request.source_lang, request.target_lang, request.task) == (
        Lang.EN,
        Lang.HE,
        "translate_simplify",
    )
    assert session.last_validated is not None and session.last_validated.text == HE_OUT
    assert tts.spoken[-1] == (
        "מטופלים מעל גיל שישים וחמש לא צריכים לקחת יותר משתי טבליות ביום.",
        1.0,
    )

    # "Read it slower": no CLTS call, same validated text, lower speed
    llm.calls.clear()
    script.frames.append(
        {"intent": "CHANGE_SPEAKING_SPEED", "speed_change": "slower", "uses_previous_output": True}
    )
    turn = conv.handle(session, "Read it again more slowly")
    assert turn.kind == "audio"
    assert purposes(llm) == ["nlu.route_request"]
    assert session.speed == 0.85 and tts.spoken[-1][1] == 0.85

    # "Repeat": replays the stored audio, no synthesis, no CLTS
    count = len(tts.spoken)
    script.frames.append({"intent": "REPEAT_AUDIO", "uses_previous_output": True})
    turn = conv.handle(session, "Say it again")
    assert turn.kind == "audio" and len(tts.spoken) == count

    # "Make it simpler": reruns the last request one level simpler
    llm.calls.clear()
    script.frames.append(
        {
            "intent": "CHANGE_SIMPLIFICATION_LEVEL",
            "level_change": "simpler",
            "uses_previous_output": True,
        }
    )
    turn = conv.handle(session, "Make it simpler")
    assert turn.pipeline is not None and turn.pipeline.outcome.result.request.level == 3
    assert "clts.direct.direct" in purposes(llm)


def test_attached_text_wins_and_simplify_stays_monolingual(setup) -> None:
    conv, script, llm, _, session = setup
    script.frames.append({"intent": "SIMPLIFY", "source_text": None})
    turn = conv.handle(session, "Simplify this without translating", attached_text=EN_TEXT)
    assert turn.pipeline is not None
    request = turn.pipeline.outcome.result.request
    assert (request.source_text, request.task, request.target_lang) == (
        EN_TEXT,
        "simplify",
        Lang.EN,
    )
    assert "clts.simplify_only.simplify_in_lang" in purposes(llm)


def test_translate_previous_answer(setup) -> None:
    conv, script, _, _, session = setup
    script.frames.append(
        {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": EN_TEXT, "target_language": "he"}
    )
    conv.handle(session, f"Translate into simple Hebrew: {EN_TEXT}")
    script.frames.append(
        {"intent": "TRANSLATE", "uses_previous_output": True, "target_language": "en"}
    )
    turn = conv.handle(session, "Translate the previous answer into English")
    assert turn.pipeline is not None
    request = turn.pipeline.outcome.result.request
    assert (request.source_text, request.source_lang, request.task) == (
        HE_OUT,
        Lang.HE,
        "translate",
    )


def test_follow_ups_without_history_ask_for_text(setup) -> None:
    conv, script, _, tts, session = setup
    script.frames.append({"intent": "CHANGE_SPEAKING_SPEED", "speed_change": "slower"})
    assert conv.handle(session, "Read it slower").kind == "clarify"
    script.frames.append({"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": None})
    assert conv.handle(session, "תתרגם לי בבקשה").reply.startswith("על איזה טקסט")
    assert tts.spoken == []


def test_explain_term_uses_glossary_and_is_not_spoken(setup) -> None:
    conv, script, _, tts, session = setup
    script.frames.append({"intent": "EXPLAIN_TERM", "term": "נוגדי קרישה"})
    turn = conv.handle(session, "מה זה נוגדי קרישה?")
    assert turn.kind == "explanation" and turn.explanation is not None
    assert turn.explanation.from_glossary and turn.explanation.sources == ["anticoagulant"]
    assert turn.explanation.language is Lang.HE
    assert tts.spoken == []  # explanations never pass the speech gate


def test_unknown_intent_gets_help(setup) -> None:
    conv, script, _, _, session = setup
    script.frames.append({"intent": "UNKNOWN"})
    turn = conv.handle(session, "שלום")
    assert turn.kind == "clarify" and turn.frame.intent is Intent.UNKNOWN


def test_request_then_its_text_in_the_next_turn(setup) -> None:
    """Voice: "translate the following text", a pause, then the text as its own turn."""
    conv, script, _, _, session = setup
    script.frames.append({"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": None})
    first = conv.handle(session, "I want to simplify and translate the following text.")
    assert first.kind == "clarify" and session.pending is not None
    script.frames.append({"intent": "UNKNOWN"})  # the text alone carries no request
    turn = conv.handle(session, EN_TEXT)
    assert turn.kind == "clts" and turn.pipeline is not None
    request = turn.pipeline.outcome.result.request
    assert (request.source_text, request.target_lang, request.task) == (
        EN_TEXT,
        Lang.HE,
        "translate_simplify",
    )
    assert session.pending is None


def test_pending_request_dropped_for_another_request(setup) -> None:
    conv, script, _, _, session = setup
    script.frames.append({"intent": "SIMPLIFY", "source_text": None})
    conv.handle(session, "Simplify this")
    script.frames.append({"intent": "EXPLAIN_TERM", "term": "נוגדי קרישה"})
    assert conv.handle(session, "מה זה נוגדי קרישה?").kind == "explanation"
    assert session.pending is None
    script.frames.append({"intent": "UNKNOWN"})
    assert conv.handle(session, EN_TEXT).kind == "clarify"  # no longer waiting for a text
