"""DictaBERT integration, tested on real model output saved in tests/data (no model needed).

Regenerate the fixture after changing the pinned revision; run the live model check with
LINGUASIMPLE_MODEL_TESTS=1 (needs `uv sync --extra morph`).
"""

import json
import os
from pathlib import Path

import pytest

from linguasimple.core.types import CLTSRequest, Lang, Severity
from linguasimple.hebrew.morphology import (
    LABEL,
    Analysis,
    agreement_errors,
    analysis_from_dicta,
    counted_genders,
    simplicity_features,
    split_sentences,
)
from linguasimple.hebrew.numbers import verbalize_numbers
from linguasimple.speech_prep.prepare import speech_text
from linguasimple.validation.pipeline import Validator

SAMPLES: dict[str, dict] = json.loads(
    (Path(__file__).parent / "data" / "dictabert_samples.json").read_text(encoding="utf-8")
)


class FixtureAnalyzer:
    """Serves saved DictaBERT output for known sentences, sentence by sentence."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def analyze(self, text: str) -> Analysis:
        self.calls.append(text)
        return analysis_from_dicta(text, [(base, SAMPLES[s]) for base, s in split_sentences(text)])


def analyze(text: str) -> Analysis:
    return FixtureAnalyzer().analyze(text)


def test_parse_offsets_heads_and_features() -> None:
    text = "הבנות הלכה לבית הספר בתל אביב."
    a = analyze(text)
    subject = a.tokens[0]
    assert (subject.text, subject.pos, subject.gender, subject.dep_func) == (
        "הבנות",
        "NOUN",
        "f",
        "nsubj",
    )
    assert a.tokens[subject.head].text == "הלכה"
    assert subject.segments == ("ה", "בנות")
    assert all(text[t.start : t.end] == t.text for t in a.tokens)
    assert [(e.text, e.label) for e in a.entities] == [("בתל אביב", "GPE")]


def test_multi_sentence_offsets_and_heads_are_global() -> None:
    first, second = "נסגרו 3 מוסדות בעיר.", "הילדים משחק בחצר."
    text = f"{first} {second}"
    a = analyze(text)
    assert all(text[t.start : t.end] == t.text for t in a.tokens)
    kid = next(t for t in a.tokens if t.text == "הילדים")
    assert kid.sentence == 1 and a.tokens[kid.head].text == "משחק"


@pytest.mark.parametrize(
    ("sentence", "expected"),
    [
        ("מטופלים מעל גיל 65 לא צריכים לקחת יותר מ-2 טבליות ביום.", {"65": LABEL, "2": "f"}),
        ("נסגרו 3 מוסדות בעיר.", {"3": "m"}),  # -ות but masculine
        ("בבריכה היו 5 צפרדעים ירוקות.", {"5": "f"}),  # -ים but feminine
        ("בשנת 2024 נפתחו 12 מרפאות חדשות.", {"2024": LABEL, "12": "f"}),
    ],
)
def test_counted_genders(sentence: str, expected: dict[str, str]) -> None:
    hints = counted_genders(analyze(sentence))
    assert {sentence[k:].split()[0].strip("-"): v for k, v in hints.items()} == expected


@pytest.mark.parametrize(
    ("sentence", "rules_only", "with_dictabert"),
    [
        ("נסגרו 3 מוסדות בעיר.", "נסגרו שלוש מוסדות בעיר.", "נסגרו שלושה מוסדות בעיר."),
        (
            "בבריכה היו 5 צפרדעים ירוקות.",
            "בבריכה היו חמישה צפרדעים ירוקות.",
            "בבריכה היו חמש צפרדעים ירוקות.",
        ),
    ],
)
def test_dictabert_fixes_irregular_plurals(
    sentence: str, rules_only: str, with_dictabert: str
) -> None:
    assert verbalize_numbers(sentence) == rules_only
    assert verbalize_numbers(sentence, counted_genders(analyze(sentence))) == with_dictabert
    assert speech_text(sentence, Lang.HE, FixtureAnalyzer()) == with_dictabert


def test_speech_text_matches_rules_on_regular_sentence() -> None:
    sentence = "מטופלים מעל גיל 65 לא צריכים לקחת יותר מ-2 טבליות ביום."
    assert speech_text(sentence, Lang.HE, FixtureAnalyzer()) == speech_text(sentence, Lang.HE)


def test_analyzer_failure_falls_back_to_rules() -> None:
    class Broken:
        def analyze(self, text: str) -> Analysis:
            raise RuntimeError("model crashed")

    assert speech_text("קחו 2 טבליות.", Lang.HE, Broken()) == "קחו שתי טבליות."


@pytest.mark.parametrize(
    ("sentence", "relations"),
    [
        ("הבנות הלכה לבית הספר בתל אביב.", ["subject-verb"]),
        ("הילדים משחק בחצר.", ["subject-verb"]),
        ("הרופאה החדשה בדקה את המטופלים.", []),
        ("דני ורותי הלכו לים.", []),
        ("מטופלים מעל גיל 65 לא צריכים לקחת יותר מ-2 טבליות ביום.", []),
        # Known miss: the parser attaches the mismatched adjective to the verb (advmod).
        ("קנינו ספרים חדשה.", []),
    ],
)
def test_agreement_errors(sentence: str, relations: list[str]) -> None:
    errors = agreement_errors(analyze(sentence))
    assert [e.relation for e in errors] == relations
    if errors:
        assert "number" in errors[0].message()


def test_coordinated_nouns_share_a_plural_adjective() -> None:
    from linguasimple.hebrew.morphology import Token

    def tok(text: str, pos: str, gender: str, number: str, dep: str, head: int) -> Token:
        feats = {"Gender": gender, "Number": number}
        return Token(text, 0, 0, pos, feats, text, dep, head, 0)

    # "האופי והזהות הילידיים" (found as a false alarm in the CLTS evaluation outputs)
    tokens = (
        tok("האופי", "NOUN", "Masc", "Sing", "obl", -1),
        tok("והזהות", "NOUN", "Fem", "Sing", "conj", 0),
        tok("הילידיים", "ADJ", "Masc", "Plur", "amod", 0),
    )
    assert agreement_errors(Analysis("האופי והזהות הילידיים", tokens)) == []
    single = (tokens[0], tok("הילידיים", "ADJ", "Masc", "Plur", "amod", 0))
    assert [e.relation for e in agreement_errors(Analysis("", single))] == ["noun-adjective"]


def test_validator_adds_agreement_issue_for_hebrew_only() -> None:
    validator = Validator(judge=None, analyzer=FixtureAnalyzer())
    he = CLTSRequest(
        source_text="The kids play in the yard.", source_lang=Lang.EN, target_lang=Lang.HE
    )
    issues = validator.validate(he, "הילדים משחק בחצר.").issues
    assert [(i.check, i.severity) for i in issues] == [("hebrew.agreement", Severity.WARNING)]

    analyzer = FixtureAnalyzer()
    en = CLTSRequest(source_text="הילדים משחקים בחצר.", source_lang=Lang.HE, target_lang=Lang.EN)
    Validator(judge=None, analyzer=analyzer).validate(en, "The kids play in the yard.")
    assert analyzer.calls == []  # English outputs are never sent to the Hebrew parser


def test_simplicity_features() -> None:
    f = simplicity_features(analyze("נסגרו 3 מוסדות בעיר. הילדים משחק בחצר."))
    assert f["sentences"] == 2 and f["words"] == 7
    assert f["words_per_sentence"] == 3.5 and f["max_dependency_depth"] >= 1


def test_split_sentences() -> None:
    assert split_sentences("  א ב.  ג ד!\nה") == [(2, "א ב."), (8, "ג ד!"), (13, "ה")]


@pytest.mark.skipif(
    os.environ.get("LINGUASIMPLE_MODEL_TESTS") != "1", reason="model tests disabled"
)
def test_real_model_matches_fixture() -> None:
    from linguasimple.core.settings import load_config
    from linguasimple.hebrew.morphology import load_analyzer

    config = load_config()
    analyzer = load_analyzer("dictabert", config.hebrew.dictabert_revision)
    assert analyzer is not None
    for sentence in SAMPLES:
        live, saved = analyzer.analyze(sentence), analyze(sentence)
        assert [(t.text, t.pos, t.dep_func, t.head) for t in live.tokens] == [
            (t.text, t.pos, t.dep_func, t.head) for t in saved.tokens
        ]
