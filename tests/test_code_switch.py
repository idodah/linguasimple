from pathlib import Path

import pytest

from linguasimple.core.types import Lang
from linguasimple.evaluation.asr_metrics import normalize, word_errors
from linguasimple.evaluation.code_switch_eval import heard, heard_any, target_cer
from linguasimple.speech_prep.code_switch import CodeSwitchLexicon, Loanword
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer

LEXICON = Path(__file__).resolve().parents[1] / "configs" / "hebrew" / "code_switching.yaml"


@pytest.fixture(scope="module")
def lexicon() -> CodeSwitchLexicon:
    return CodeSwitchLexicon.load(LEXICON)


def test_lexicon_loads_both_directions(lexicon: CodeSwitchLexicon) -> None:
    assert len(lexicon.english_in_hebrew) > 20
    assert len(lexicon.hebrew_in_english) > 10
    assert lexicon.spellings()["וואטסאפ"] == lexicon.spellings()["whatsapp"]


def test_hebrew_voice_transliterates_with_prefix_vowel(lexicon: CodeSwitchLexicon) -> None:
    text, changes = lexicon.for_hebrew_voice("שלחו לי ב-WhatsApp את הלינק")
    assert "WhatsApp" not in text
    assert strip_nikud(text) == "שלחו לי בווטסאפ את הלינק"
    assert text.split()[2].startswith("בְּ")
    assert changes[0]["word"] == "ב-WhatsApp"


def test_hebrew_voice_longer_entry_first_and_unlisted_kept(lexicon: CodeSwitchLexicon) -> None:
    text, changes = lexicon.for_hebrew_voice("פתחו את Google Maps ואת Foobarix")
    assert strip_nikud(text).startswith("פתחו את גוגל מפס")
    assert "Foobarix" in text
    assert len(changes) == 1


def test_hebrew_voice_ignores_non_prefix_letters(lexicon: CodeSwitchLexicon) -> None:
    # "שלח" is not a prefix: the Latin word is not part of a Hebrew prefixed word.
    text, changes = lexicon.for_hebrew_voice("שלחZoom")
    assert text == "שלחZoom" and changes == []


def test_english_voice_romanizes_listed_terms(lexicon: CodeSwitchLexicon) -> None:
    text, changes = lexicon.for_english_voice("Pay your ארנונה and ביטוח לאומי on time.")
    assert "ארנונה" not in text and "Bituakh Leumi" in text
    assert [c["direction"] for c in changes] == ["he->en", "he->en"]


def test_english_voice_unlisted_only_with_romanizer(lexicon: CodeSwitchLexicon) -> None:
    text, _ = lexicon.for_english_voice("Ask about the שמשמש fee.")
    assert "שמשמש" in text
    text, changes = lexicon.for_english_voice("Ask about the שמשמש fee.", lambda w: "shmashmesh")
    assert text == "Ask about the shmashmesh fee."
    assert changes[-1]["direction"] == "he->en (g2p)"


def test_preparer_applies_code_switch_per_language() -> None:
    lex = CodeSwitchLexicon([Loanword(("Zoom",), "זוּם", ("זום",))], [])
    on = SpeechPreparer(code_switch=lex)
    off = SpeechPreparer(code_switch=lex, code_switch_languages=frozenset({Lang.EN}))
    assert "Zoom" not in on.prepare_text("נדבר בZoom", Lang.HE)[0]
    assert "Zoom" in off.prepare_text("נדבר בZoom", Lang.HE)[0]


def test_eval_helpers() -> None:
    transcript = normalize("שלחו בוואטסאפ את הקישור").split()
    assert heard("וואטסאפ", transcript)
    assert heard_any(["link", "קישור"], transcript)
    assert not heard("לינק", transcript)
    assert target_cer(["וואטסאפ"], transcript) == 0.0
    assert target_cer(["ווטסאפ"], normalize("שלחו בוואטסאפ").split()) > 0.0


def test_asr_scoring_accepts_either_script() -> None:
    assert word_errors("שלחו ב-WhatsApp את הלינק", "שלחו בוואטסאפ את ה-link").errors == 0
    assert word_errors("פתחו את Google Maps", "פתחו את גוגל מפס").errors == 0
