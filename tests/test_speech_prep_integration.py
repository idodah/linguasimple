"""Speech preparation inside the app: after validation, before TTS, never on intermediates.
Offline (fake LLM and TTS). Live checks against the real model: LINGUASIMPLE_LIVE_TESTS=1."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from linguasimple.conversation import Conversation, Session
from linguasimple.core.settings import load_config
from linguasimple.core.types import CLTSRequest, Lang, StrategyName
from linguasimple.orchestrator import Orchestrator
from linguasimple.speech_prep.nikud import (
    LLMDiacritizer,
    preserves_letters,
    strip_nikud,
    vowel_signature,
)
from linguasimple.speech_prep.prepare import SpeechPreparer
from linguasimple.voice.replies import voice_reply
from tests.conftest import GOOD_VERDICT, FakeLLM
from tests.test_conversation import FakeTTS

EN = "The barber read a book. Take 2 tablets."
HE = "הספר קרא ספר. קחו 2 טבליות."
SPOKEN = "הַסַּפָּר קָרָא סֵפֶר. קְחוּ שְׁתֵּי טַבְלִיּוֹת."


class Script:
    def __init__(self) -> None:
        self.diacritize_inputs: list[str] = []

    def __call__(self, call: dict[str, Any]) -> dict[str, Any]:
        purpose = call["purpose"]
        if purpose == "validation.judge":
            return GOOD_VERDICT
        if purpose.startswith("speech.diacritize"):
            self.diacritize_inputs.append(call["user"])
            return {"speech_text": SPOKEN}
        if purpose == "nlu.route_request":
            return {"intent": "TRANSLATE_AND_SIMPLIFY", "source_text": EN, "target_language": "he"}
        # CLTS steps: every requested field; intermediates get a marker text, the final the HE
        fields = (call.get("schema") or {}).get("required", ["final_text"])
        return {f: HE if f == "final_text" else "טקסט ביניים 3." for f in fields}


def _app(
    mode: str = "full", homographs: bool = True
) -> tuple[Orchestrator, FakeLLM, FakeTTS, Script]:
    config = load_config()
    config.speech_prep.hebrew.diacritization = mode  # type: ignore[assignment]
    config.speech_prep.hebrew.homographs.enabled = homographs
    config.speech_prep.hebrew.backend = "llm"
    script = Script()
    llm, tts = FakeLLM(script), FakeTTS()
    return Orchestrator(config, llm, tts), llm, tts, script  # type: ignore[arg-type]


@pytest.mark.parametrize("strategy", list(StrategyName))
def test_nikud_runs_once_after_validation_for_every_strategy(strategy: StrategyName) -> None:
    orchestrator, llm, tts, script = _app()
    request = CLTSRequest(
        source_text=EN, source_lang=Lang.EN, target_lang=Lang.HE, strategy=strategy
    )
    result = orchestrator.run(request)
    purposes = [c["purpose"] for c in llm.calls]
    assert purposes[-1] == "speech.diacritize.full"  # last call, right before TTS
    assert purposes.count("speech.diacritize.full") == 1  # not on intermediate outputs
    assert "טקסט ביניים" not in script.diacritize_inputs[0]
    assert EN in script.diacritize_inputs[0]  # source-aware
    assert tts.spoken == [(SPOKEN, 1.0)]
    # display text untouched everywhere it is shown
    assert result.outcome.best.text == HE and result.outcome.validated is not None
    assert result.outcome.validated.text == HE
    assert result.speakable is not None and result.speakable.display_text == HE


def test_configured_default_is_dicta_renikud_full() -> None:
    hebrew = load_config().speech_prep.hebrew
    assert (hebrew.diacritization, hebrew.backend) == ("full", "dicta_renikud")


def test_llm_selective_mode() -> None:
    orchestrator, llm, _, _ = _app(mode="selective")
    orchestrator.run(CLTSRequest(source_text=EN, source_lang=Lang.EN, target_lang=Lang.HE))
    assert llm.calls[-1]["purpose"] == "speech.diacritize.selective"


def test_off_means_no_extra_call() -> None:
    orchestrator, llm, tts, _ = _app(mode="off", homographs=False)
    orchestrator.run(CLTSRequest(source_text=EN, source_lang=Lang.EN, target_lang=Lang.HE))
    assert not any(c["purpose"].startswith("speech.") for c in llm.calls)
    assert tts.spoken == [("הספר קרא ספר. קחו שתי טבליות.", 1.0)]


def test_without_a_nikud_model_the_dictionary_still_marks_homographs() -> None:
    orchestrator, llm, tts, _ = _app(mode="off")
    orchestrator.run(CLTSRequest(source_text=EN, source_lang=Lang.EN, target_lang=Lang.HE))
    assert not any(c["purpose"].startswith("speech.") for c in llm.calls)
    # "The barber read a book": the English cues, paired in order; other words stay plain
    assert tts.spoken == [("הַסַפָּר קרא סֵפֶר. קחו שתי טבליות.", 1.0)]


def test_english_target_is_not_diacritized() -> None:
    orchestrator, llm, _, _ = _app()
    orchestrator.run(CLTSRequest(source_text=HE, source_lang=Lang.HE, target_lang=Lang.EN))
    assert not any(c["purpose"].startswith("speech.") for c in llm.calls)


def test_conversation_and_voice_share_one_prepared_text() -> None:
    orchestrator, llm, tts, _ = _app()
    conversation, session = Conversation(orchestrator), Session()
    message = f"Translate into simple Hebrew: {EN}"
    turn = conversation.handle(session, message)
    assert tts.spoken[-1][0] == SPOKEN
    assert HE in turn.reply and "ַ" not in turn.reply  # chat shows the display text

    reply = voice_reply(turn, session, message, orchestrator.speech)
    assert reply.speak == SPOKEN and reply.display == HE and reply.language is Lang.HE
    assert reply.chat is None  # shown once, in the transcript
    assert [c["purpose"] for c in llm.calls].count("speech.diacritize.full") == 1


def test_simplification_evaluation_text_is_untouched_by_speech_prep() -> None:
    """clts_eval scores orchestrator.simplify(): no speech step, nothing changed."""
    orchestrator, llm, tts, _ = _app()
    outcome = orchestrator.simplify(
        CLTSRequest(source_text=EN, source_lang=Lang.EN, target_lang=Lang.HE)
    )
    assert outcome.best.text == HE
    assert not any(c["purpose"].startswith("speech.") for c in llm.calls) and tts.spoken == []


def test_validate_text_gates_fixed_texts() -> None:
    orchestrator, _, _, _ = _app()
    request = CLTSRequest(
        source_text=EN, source_lang=Lang.EN, target_lang=Lang.HE, task="translate"
    )
    _, validated = orchestrator.pipeline.validate_text(request, HE)
    assert validated is not None and validated.text == HE and validated.source_text == EN
    report, blocked = orchestrator.pipeline.validate_text(request, "The barber read a book.")
    assert blocked is None and report.status.value == "failed"  # not Hebrew: never spoken


def test_audio_eval_speaks_validated_text_and_blinds_manual_rating(tmp_path: Path) -> None:
    from linguasimple.evaluation import tts_prep_eval as ev

    orchestrator, _, tts, _ = _app()
    off = orchestrator.config.speech_prep.hebrew.model_copy(update={"diacritization": "off"})
    preparers = {"normalized": SpeechPreparer(off), "source_aware_full": orchestrator.speech}
    case = {
        "id": "barber",
        "category": "homograph",
        "source": EN,
        "display": HE,
        "targets": {"הספר": "הַסַּפָּר"},
        "speech_plain": "הספר קרא ספר. קחו שתי טבליות.",
    }
    rows = ev.run_audio(
        orchestrator, [case], preparers, {"fake": tts}, tmp_path, lambda p: "הספר קרא ספר קחו 2"
    )
    assert [s for s, _ in tts.spoken] == ["הספר קרא ספר. קחו שתי טבליות.", SPOKEN]
    assert all(r["wer"] == [1, 6] for r in rows)  # "טבליות" missing; 2 == שתי
    assert all(r["targets_heard"] == {"הספר": True} for r in rows)
    table = ev.summarize_audio(rows)
    assert [t["condition"] for t in table] == ["normalized", "source_aware_full"]
    ev.write_audio_report(tmp_path, rows, table)
    assert "| normalized | fake | 1 | 16.7% |" in (tmp_path / "audio.md").read_text("utf-8")

    manual = ev.write_manual_sheet(tmp_path, rows)
    assert manual is not None
    sheet = (manual / "ratings.csv").read_text("utf-8-sig")
    assert "normalized" not in sheet and "source_aware" not in sheet  # blinded
    assert sorted(p.name for p in (manual / "clips").iterdir()) == ["c001.mp3", "c002.mp3"]
    lines = sheet.splitlines()
    filled = [lines[0]] + [line.replace(",1,,,,,,", ",1,1,0,0,y,5,") for line in lines[1:]]
    (manual / "ratings.csv").write_text("\n".join(filled) + "\n", encoding="utf-8-sig")
    assert ev.write_manual_sheet(tmp_path, rows) is None  # never overwrites ratings
    scored = ev.score_manual(tmp_path)
    assert {t["condition"] for t in scored} == {"normalized", "source_aware_full"}
    assert all(t["target_accuracy"] == 1.0 and t["naturalness"] == 5.0 for t in scored)


# --- Live: the real model on homographs ------------------------------------------------------

HOMOGRAPHS = [
    ("The barber read a book.", "הספר קרא ספר.", {"הספר": "הַסַּפָּר", "ספר": "סֵפֶר"}),
    ("He told a story.", "הוא סיפר סיפור.", {"סיפר": "סִיפֵּר"}),
    ("The milk is in the fridge.", "החלב במקרר.", {"החלב": "הֶחָלָב"}),
    ("The fat is in the meat.", "החלב בבשר.", {"החלב": "הַחֵלֶב"}),
]


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("LINGUASIMPLE_LIVE_TESTS") != "1", reason="live tests disabled")
@pytest.mark.parametrize(("source", "display", "expected"), HOMOGRAPHS)
def test_live_source_aware_homographs(source: str, display: str, expected: dict[str, str]) -> None:
    orchestrator = Orchestrator.from_environment()
    diacritizer = orchestrator.speech.diacritizer
    assert isinstance(diacritizer, LLMDiacritizer)
    from linguasimple.speech_prep.nikud import DiacritizationRequest

    result = diacritizer.diacritize(
        DiacritizationRequest(display, display, source, Lang.EN, mode="full")
    )
    assert preserves_letters(display, result.text)
    words = {strip_nikud(w).strip("."): w.strip(".") for w in result.text.split()}
    for plain, vocalized in expected.items():
        assert strip_nikud(words[plain]) == plain
        # compare readings; sheva, dagesh and meteg vary between correct spellings
        assert vowel_signature(words[plain]) == vowel_signature(vocalized), (plain, words[plain])
