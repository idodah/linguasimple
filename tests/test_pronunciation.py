"""RenikudPlus phones -> nikud, reading comparison, explicit-nikud merging and the Dicta +
RenikudPlus combination. Offline: the G2P model is replaced by hand-written phones."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from linguasimple.core.settings import HebrewSpeechConfig
from linguasimple.core.types import Lang
from linguasimple.speech_prep.g2p import (
    STRESS_NIKUD,
    G2PResult,
    Phone,
    phones_to_nikud,
    reading_conflicts,
    readings_match,
    stress_from_end,
    to_ipa,
    word_to_nikud,
)
from linguasimple.speech_prep.nikud import (
    Diacritization,
    DiacritizationRequest,
    fully_vocalized,
    has_nikud,
    merge_given_nikud,
    strip_nikud,
)
from linguasimple.speech_prep.prepare import SpeechPreparer
from linguasimple.speech_prep.pronunciation import (
    DictaRenikudDiacritizer,
    RenikudDiacritizer,
    add_stress_mark,
)


def P(word: str, spec: str) -> tuple[Phone, ...]:
    """Phones from a compact spec, one item per letter: consonant/vowel[/'] ('-' = none)."""
    out = []
    for i, (letter, item) in enumerate(zip(word, spec.split(), strict=True)):
        parts = item.split("/")
        cons, vowel = ("" if x == "-" else x for x in parts[:2])
        out.append(Phone(i, letter, cons, vowel, len(parts) > 2))
    return tuple(out)


BARBER = P("הספר", "h/a s/a p/a/' ʁ/-")  # hasapˈaʁ
BOOK = P("ספר", "s/e/' f/e ʁ/-")  # sˈefeʁ
COUNTED = P("ספר", "s/a f/a/' ʁ/-")  # safˈaʁ
MORNING = P("בוקר", "b/o/' -/- k/e ʁ/-")  # bˈokeʁ


def test_phones_to_nikud_distinguish_homographs() -> None:
    barber, book, counted = (
        word_to_nikud("הספר", BARBER),
        word_to_nikud("ספר", BOOK),
        word_to_nikud("ספר", COUNTED),
    )
    assert strip_nikud(barber) == "הספר"
    assert readings_match(barber, "הַסַּפָּר") and not readings_match(barber, "הַסֵּפֶר")
    assert readings_match(book, "סֵפֶר") and not readings_match(book, "סַפָּר")
    assert readings_match(counted, "סָפַר") and not readings_match(counted, "סַפָּר")  # f vs p


def test_mater_vav_and_shuruk() -> None:
    assert word_to_nikud("בוקר", MORNING) == "בּוֹקֶר"
    assert word_to_nikud("שוק", P("שוק", "ʃ/u -/- k/-")) == "שׁוּק"
    assert word_to_nikud("שם", P("שם", "s/a m/-")) == "שַׂם"  # sin dot


def test_stress_marks() -> None:
    assert STRESS_NIKUD in word_to_nikud("ספר", BOOK, "non_final")  # penultimate: marked
    assert STRESS_NIKUD not in word_to_nikud("הספר", BARBER, "non_final")  # final: default
    assert STRESS_NIKUD in word_to_nikud("הספר", BARBER, "all")
    assert STRESS_NIKUD not in word_to_nikud("ספר", BOOK, "off")
    assert add_stress_mark("סֵפֶר", 0) == "סֵ֫פֶר"


def test_ipa_and_stress_position() -> None:
    assert to_ipa("הספר", BARBER) == "hasapˈaʁ"
    assert to_ipa("ספר", BOOK) == "sˈefeʁ"
    assert stress_from_end("sˈefeʁ") == 2 and stress_from_end("hasapˈaʁ") == 1
    assert stress_from_end("sefeʁ") is None


def test_reading_comparison_is_by_sound() -> None:
    assert readings_match("סַפָּר", "סָפַּר")  # patah = qamats
    assert readings_match("לֶסַפֵּר", "לְסַפֵּר")  # vocal sheva = e
    assert readings_match("הַבַּיְתָה", "הַבַּיְתָה")
    assert not readings_match("סַפַר", "סַפָּר")  # f / p
    assert not readings_match("שַׁם", "שַׂם")  # shin / sin
    assert not readings_match("ספר", "סֵפֶר")  # no nikud: not the gold reading


def test_reading_conflicts_against_phones() -> None:
    assert reading_conflicts("הַסֵּפֶר", BARBER)  # Dicta's "the book" vs "the barber"
    assert reading_conflicts("הַסַּפָּר", BARBER) == []
    assert reading_conflicts("בּוֹקֶר", MORNING) == []  # mater ו: vowel on the letter before
    assert reading_conflicts("סֵפֶר", BOOK) == []


@pytest.mark.parametrize(
    ("given", "predicted", "merged", "overridden"),
    [
        ("אני רוֹצָה", "אֲנִי רוֹצֶה", "אֲנִי רוֹצָה", 1),  # explicit nikud wins
        ("ספּר", "סַפָּר", "סַפָּר", 0),  # partial and consistent: completed
        ("הרַמַטְכָּל", "הָרְמַטְכֶּל", "הָרַמַטְכָּל", 1),  # prefix vocalized around given
        ("שלום", "שָׁלוֹם", "שָׁלוֹם", 0),
    ],
)
def test_merge_given_nikud(given: str, predicted: str, merged: str, overridden: int) -> None:
    assert merge_given_nikud(given, predicted) == (merged, overridden)


def test_merge_with_different_letters_returns_prediction() -> None:
    assert merge_given_nikud("ספר", "סְפָרִים") == ("סְפָרִים", 0)


def test_fully_vocalized() -> None:
    assert fully_vocalized("הַסַּפָּר קָרָא סֵפֶר.")
    assert not fully_vocalized("אני רוֹצֶה ללכת הביתה.")
    assert not fully_vocalized("Google Maps")


# --- Diacritizers with a fake G2P -------------------------------------------------------------


@dataclass
class FakeG2P:
    readings: dict[str, tuple[Phone, ...]]
    model_id: str = "fake-renikud"
    calls: list[tuple[str, str, str]] = field(default_factory=list)

    def analyze(self, text: str, speaker: str = "unknown", listener: str = "unknown") -> G2PResult:
        self.calls.append((text, speaker, listener))
        phones: list[Phone] = []
        pos = 0
        for word in text.split():
            start = text.index(word, pos)
            core = word.strip(".,")
            for p in self.readings[core]:
                phones.append(Phone(p.index + start, p.letter, p.consonant, p.vowel, p.stressed))
            pos = start + len(word)
        return G2PResult(text, tuple(phones), to_ipa(text, phones), self.model_id, 0.0)


class FakeDicta:
    name = "local"

    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[DiacritizationRequest] = []

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        self.requests.append(request)
        return Diacritization(self.text, "local", "fake-dicta", "full")


SENTENCE = "הספר קרא ספר."
READ = P("קרא", "k/a ʁ/a/' -/-")
G2P = {"הספר": BARBER, "קרא": READ, "ספר": BOOK}
DICTA_WRONG = "הַסֵּפֶר קָרָא סֵפֶר."  # what Dicta outputs: "the book read a book"


def _request(text: str = SENTENCE, speaker: str = "unknown") -> DiacritizationRequest:
    return DiacritizationRequest(text, text, speaker_gender=speaker)


def test_dicta_renikud_resolves_conflicts_with_renikud() -> None:
    g2p = FakeG2P(G2P)
    combo = DictaRenikudDiacritizer(FakeDicta(DICTA_WRONG), g2p, "renikud")  # type: ignore[arg-type]
    result = combo.diacritize(_request())
    words = result.text.rstrip(".").split()
    assert readings_match(words[0], "הַסַּפָּר") and words[1:] == ["קָרָא", "סֵפֶר"]
    assert [c["word"] for c in result.conflicts] == ["הספר"]
    assert result.conflicts[0]["chosen"] == "renikud" and result.ipa.startswith("hasapˈaʁ")
    assert len(g2p.calls) == 1  # one RenikudPlus run per text


def test_dicta_renikud_can_keep_dicta_and_add_stress() -> None:
    g2p: Any = FakeG2P(G2P)
    combo = DictaRenikudDiacritizer(FakeDicta(DICTA_WRONG), g2p, "dicta", "non_final")
    result = combo.diacritize(_request())
    assert result.text.startswith("הַסֵּפֶר")  # conflict reported, Dicta kept
    assert result.conflicts and result.conflicts[0]["chosen"] == "dicta"
    assert "סֵ֫פֶר" in result.text  # penultimate stress marked


def test_renikud_diacritizer_passes_gender() -> None:
    g2p = FakeG2P(G2P)
    RenikudDiacritizer(g2p).diacritize(_request(speaker="female"))  # type: ignore[arg-type]
    assert g2p.calls[0][1] == "female"


# --- Speech preparation: explicit nikud ------------------------------------------------------


class Recorder:
    name = "rec"

    def __init__(self, out: str | None = None) -> None:
        self.out = out
        self.requests: list[DiacritizationRequest] = []

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        self.requests.append(request)
        return Diacritization(self.out or request.text, "rec", "rec", "full")


def _preparer(diacritizer: Any, **update: Any) -> SpeechPreparer:
    config = HebrewSpeechConfig(**{"diacritization": "full", "backend": "local", **update})
    return SpeechPreparer(config, None, diacritizer)


def test_fully_vocalized_input_runs_no_model() -> None:
    rec = Recorder()
    text, report = _preparer(rec).prepare_text("הַסַּפָּר קָרָא סֵפֶר.", Lang.HE)
    assert text == "הַסַּפָּר קָרָא סֵפֶר." and rec.requests == []
    assert report.diacritization == "given"


def test_partial_nikud_models_see_plain_text_and_given_marks_win() -> None:
    rec = Recorder("אֲנִי רוֹצֶה לָלֶכֶת הַבַּיְתָה.")
    text, report = _preparer(rec).prepare_text("אני רוֹצָה ללכת הביתה.", Lang.HE)
    assert not has_nikud(rec.requests[0].text)  # the model never sees nikud
    assert text == "אֲנִי רוֹצָה לָלֶכֶת הַבַּיְתָה." and report.given_nikud_words == 1


def test_speaker_gender_from_config_or_override() -> None:
    rec = Recorder()
    renikud = {"speaker_gender": "male", "listener_gender": "female"}
    preparer = _preparer(rec, renikud=renikud)
    preparer.prepare_text("אני רוצה ללכת.", Lang.HE)
    preparer.prepare_text("אני רוצה ללכת.", Lang.HE, speaker_gender="female")
    assert [(r.speaker_gender, r.listener_gender) for r in rec.requests] == [
        ("male", "female"),
        ("female", "female"),
    ]


def test_vocalized_numbers_and_acronyms_normalize() -> None:
    preparer = _preparer(None, diacritization="off")
    text, _ = preparer.prepare_text("יֵשׁ לִי 2 יְלָדִים וּ-2 יְלָדוֹת.", Lang.HE)
    assert strip_nikud(text) == "יש לי שני ילדים ושתי ילדות."
    text, _ = preparer.prepare_text("מַנְכָּ״ל הַחֶבְרָה וְהָרַמַטְכָּ״ל.", Lang.HE)
    assert text == "מַנְכָּל הַחֶבְרָה וְהָרַמַטְכָּל."
    text, _ = preparer.prepare_text('מנכ"ל החברה.', Lang.HE)
    assert text == "מַנְכָּל החברה."  # read "mankal", not "menakel"


def test_phones_to_nikud_keeps_non_hebrew() -> None:
    text = "תפתח את Google Maps."
    result = G2PResult(text, P("תפתח", "t/i f/- t/a/' χ/-"), "", "m", 0.0)
    out = phones_to_nikud(result)
    assert out == "תִפְתַח את Google Maps."  # furtive patah under the final ח
