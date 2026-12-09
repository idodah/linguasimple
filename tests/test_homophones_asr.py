from collections.abc import Sequence
from pathlib import Path

from linguasimple.core.types import Lang
from linguasimple.hebrew.homophones import (
    HomophoneCorrector,
    correct_transcript,
    respellings,
)
from linguasimple.providers.asr import Transcript

GROUPS = Path(__file__).resolve().parents[1] / "configs" / "hebrew" / "homophones.yaml"


class FakeScorer:
    """Known words and fixed scores per (spelling, next word)."""

    def __init__(self, known: set[str], scores: dict[tuple[str, str], float]) -> None:
        self.known = known
        self.scores = scores

    def known_word(self, word: str) -> bool:
        return word in self.known

    def word_scores(self, left: str, words: Sequence[str], right: str) -> list[float]:
        nxt = right.split()[0] if right.split() else ""
        return [self.scores.get((w, nxt), -20.0) for w in words]


def test_respellings_swap_sound_alike_letters_and_finals() -> None:
    assert "עם" in respellings("אם")
    assert "וכדומה" in respellings("וקדומה")
    assert "כוח" in respellings("כוך")  # final kaf <-> het
    assert "תל" in respellings("טל")
    assert "שם" in respellings("סם")
    assert respellings("בית") == {"בית".replace("ת", "ט")}


def test_corrects_when_context_clearly_prefers_another_spelling() -> None:
    scorer = FakeScorer({"אם", "עם"}, {("עם", "חברים"): -1.0, ("אם", "חברים"): -12.0})
    corrector = HomophoneCorrector(scorer, margin=6.0)
    text, changes = corrector.correct("הלכתי לסרט אם חברים")
    assert text == "הלכתי לסרט עם חברים"
    assert changes[0].heard == "אם" and changes[0].written == "עם"


def test_keeps_the_transcript_below_the_margin() -> None:
    scorer = FakeScorer({"אם", "עם"}, {("עם", "חברים"): -5.0, ("אם", "חברים"): -8.0})
    text, changes = HomophoneCorrector(scorer, margin=6.0).correct("לסרט אם חברים")
    assert text == "לסרט אם חברים" and changes == []


def test_unknown_alternatives_are_not_candidates() -> None:
    corrector = HomophoneCorrector(FakeScorer({"נכון"}, {}), margin=6.0)
    assert corrector.candidates("נחון") == ["נכון"]
    assert corrector.candidates("שלום") == []


def test_listed_groups_with_a_prefix() -> None:
    corrector = HomophoneCorrector.load(FakeScorer({"לא", "לו"}, {}), GROUPS)
    assert "לו" in corrector.candidates("לא")
    assert "ולו" in corrector.candidates("ולא")


def test_transcript_keeps_what_was_heard() -> None:
    scorer = FakeScorer({"נכון"}, {("נכון", "מאוד"): -2.0})
    corrector = HomophoneCorrector(scorer, margin=6.0).correct
    heard = Transcript("זה נחון מאוד", Lang.HE, None, "m", 0.1, False)
    fixed = correct_transcript(heard, corrector)
    assert fixed.text == "זה נכון מאוד" and fixed.heard == "זה נחון מאוד"
    assert fixed.corrections[0]["written"] == "נכון"
    english = Transcript("that is right", Lang.EN, None, "m", 0.1, False)
    assert correct_transcript(english, corrector) is english


def test_a_failing_corrector_keeps_the_transcript() -> None:
    def broken(text: str):
        raise RuntimeError("model unavailable")

    heard = Transcript("זה נחון", Lang.HE, None, "m", 0.1, False)
    assert correct_transcript(heard, broken) is heard
