"""Homograph pronunciation dictionary (speech_prep.homographs): no models needed."""

from __future__ import annotations

from pathlib import Path

import pytest

from linguasimple.core.settings import HebrewSpeechConfig, load_config
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import Analysis, Token
from linguasimple.speech_prep.g2p import readings_match
from linguasimple.speech_prep.homographs import HomographLexicon, HomographResolver
from linguasimple.speech_prep.nikud import strip_nikud
from linguasimple.speech_prep.prepare import SpeechPreparer

LEXICON = """
version: 1
entries:
  ספר:
    - {nikud: סֵפֶר, pos: noun, sense: book, en: [book], he: [עמודים, מדף]}
    - {nikud: סַפָּר, pos: noun, sense: barber, en: [barber], he: [תספורת]}
    - {nikud: סָפַר, pos: verb, sense: counted, en: [counted]}
  חלב:
    - {nikud: חָלָב, pos: noun, sense: milk, en: [milk], forms: {החלב: הֶחָלָב}}
    - {nikud: חֵלֶב, pos: noun, sense: fat, en: [fat]}
"""


@pytest.fixture
def resolver(tmp_path: Path) -> HomographResolver:
    path = tmp_path / "homographs.yaml"
    path.write_text(LEXICON, encoding="utf-8")
    return HomographResolver.load(path)


def _word(text: str, plain: str) -> str:
    return next(w.strip(".,?") for w in text.split() if strip_nikud(w).strip(".,?") == plain)


def test_the_configured_dictionary_loads_and_is_consistent() -> None:
    config = load_config()
    lexicon = HomographLexicon.load(config.path(config.speech_prep.hebrew.homographs.lexicon))
    assert len(lexicon.entries) >= 30
    assert {r.sense for r in lexicon.entries["ספר"]} >= {"book", "barber", "counted"}


def test_a_reading_with_other_letters_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("entries:\n  ספר:\n    - {nikud: סִפּוּר}\n    - {nikud: סֵפֶר}\n", "utf-8")
    with pytest.raises(ValueError, match="not a reading"):
        HomographLexicon.load(path)


def test_the_english_source_picks_the_reading(resolver: HomographResolver) -> None:
    text, decisions = resolver.resolve("הַסֵּפֶר שֶׁלִּי חָדָשׁ.", "", "My barber is new.", Lang.EN)
    assert readings_match(_word(text, "הספר"), "הַסַּפָּר")
    assert decisions[0].evidence == "source:barber" and decisions[0].changed


def test_several_cues_are_paired_in_order(resolver: HomographResolver) -> None:
    text, _ = resolver.resolve("הספר קרא ספר.", "", "The barber read a book.", Lang.EN)
    words = text.rstrip(".").split()
    assert readings_match(words[0], "הַסַּפָּר") and readings_match(words[2], "סֵפֶר")


def test_the_article_rules_out_a_verb(resolver: HomographResolver) -> None:
    # The source names only the verb; with the article it cannot be the verb.
    text, decisions = resolver.resolve("הספר נפל.", "", "He counted.", Lang.EN)
    assert not readings_match(_word(text, "הספר"), "הַסָּפַר")
    assert all(d.sense != "counted" for d in decisions)


def test_a_following_et_means_a_verb(resolver: HomographResolver) -> None:
    text, decisions = resolver.resolve("הוא ספר את הכסף.")
    assert readings_match(_word(text, "ספר"), "סָפַר")
    assert decisions[0].evidence == "grammar"


def test_hebrew_context_without_a_source(resolver: HomographResolver) -> None:
    text, decisions = resolver.resolve("הספר נתן לי תספורת.")
    assert readings_match(_word(text, "הספר"), "הַסַּפָּר")
    assert decisions[0].evidence == "context:תספורת"


def test_context_is_not_used_when_the_spelling_repeats_nearby(
    resolver: HomographResolver,
) -> None:
    model = "הַסַּפָּר סָפַר כַּמָּה עַמּוּדִים"
    text, decisions = resolver.resolve(model)
    assert text == model and decisions == []


def test_a_form_fixes_the_article_vowel(resolver: HomographResolver) -> None:
    text, _ = resolver.resolve("הַחָלָב בַּמְּקָרֵר.", "", "The milk is in the fridge.", Lang.EN)
    assert _word(text, "החלב") == "הֶחָלָב"


def test_the_model_reading_is_kept_when_it_sounds_right(resolver: HomographResolver) -> None:
    model = "הַסֵּפֶר עַל הַשּׁוּלְחָן."
    text, decisions = resolver.resolve(model, "", "The book is on the table.", Lang.EN)
    assert text == model
    assert len(decisions) == 1 and not decisions[0].changed


def test_given_nikud_is_kept(resolver: HomographResolver) -> None:
    given = "הוא סֵפֶר."
    text, decisions = resolver.resolve("הוּא סֵפֶר.", given, "He is a barber.", Lang.EN)
    assert _word(text, "ספר") == "סֵפֶר" and decisions == []


def test_a_prefix_keeps_the_model_vowel(resolver: HomographResolver) -> None:
    text, _ = resolver.resolve("הִימָּנְעוּ מֵחָלָב.", "", "Avoid fat.", Lang.EN)
    assert _word(text, "מחלב") == "מֵחֵלֶב"


def test_no_evidence_leaves_the_text(resolver: HomographResolver) -> None:
    assert resolver.resolve("הוּא סַפָּר.")[0] == "הוּא סַפָּר."
    assert resolver.resolve("הספר", "", "It is new.", Lang.EN)[1] == []


def test_a_hebrew_source_gives_no_english_cues(resolver: HomographResolver) -> None:
    assert resolver.resolve("הוּא סֵפֶר.", "", "barber", Lang.HE)[1] == []


def test_speech_preparer_reports_decisions_without_a_nikud_model(
    resolver: HomographResolver,
) -> None:
    preparer = SpeechPreparer(HebrewSpeechConfig(diacritization="off"), homographs=resolver)
    text, report = preparer.prepare_text("הספר שלי חדש.", Lang.HE, "My barber is new.", Lang.EN)
    assert readings_match(_word(text, "הספר"), "הַסַּפָּר")
    assert strip_nikud(text) == "הספר שלי חדש."
    assert report.homographs[0]["sense"] == "barber" and report.homographs[0]["changed"]
    assert "homographs" in report.latency_s


def test_source_aware_false_drops_the_source(resolver: HomographResolver) -> None:
    config = HebrewSpeechConfig(diacritization="off", source_aware=False)
    preparer = SpeechPreparer(config, homographs=resolver)
    _, report = preparer.prepare_text("הספר שלי חדש.", Lang.HE, "My barber is new.", Lang.EN)
    assert report.homographs == []


@pytest.mark.parametrize(
    ("unvocalized", "source", "expected"),
    [
        ("וספר", "and a barber", "וְסַפָּר"),
        ("בספר", "in a book", "בְּסֵפֶר"),
        ("מחלב", "from fat", "מֵחֵלֶב"),
        ("שהספר", "that the barber", "שֶׁהַסַּפָּר"),
    ],
)
def test_prefix_vowels_without_a_nikud_model(
    resolver: HomographResolver, unvocalized: str, source: str, expected: str
) -> None:
    text, _ = resolver.resolve(unvocalized, "", source, Lang.EN)
    assert readings_match(text, expected), text


# --- Rich morphology -------------------------------------------------------------------------


class _FakeAnalyzer:
    """DictaBERT stand-in: (word, pos, segments) per word, in order."""

    def __init__(self, *tokens: tuple[str, str, tuple[str, ...]]) -> None:
        self.tokens = tokens

    def analyze(self, text: str) -> Analysis:
        out, pos = [], 0
        for word, tag, segments in self.tokens:
            start = text.index(word, pos)
            pos = start + len(word)
            out.append(Token(word, start, pos, tag, {}, word, "", -1, 0, segments))
        return Analysis(text, tuple(out))


def test_an_infinitive_is_not_split_into_prefix_and_word(resolver: HomographResolver) -> None:
    # לספר "to tell" looks like ל + ספר; the test lexicon has no entry of its own for it.
    text = "אֲנִי רוֹצֶה לְסַפֵּר עַל הַסֵּפֶר."
    analyzer = _FakeAnalyzer(
        ("אני", "PRON", ("אני",)),
        ("רוצה", "VERB", ("רוצה",)),
        ("לספר", "VERB", ("לספר",)),
        ("על", "ADP", ("על",)),
        ("הספר", "NOUN", ("ה", "ספר")),
    )
    source = "I want to tell about the book."
    without, _ = resolver.resolve(text, "", source, Lang.EN)
    assert _word(without, "לספר") == "לְסֵפֶר"  # the rule alone gets it wrong
    resolved, decisions = resolver.resolve(text, "", source, Lang.EN, analyzer=analyzer)
    assert _word(resolved, "לספר") == "לְסַפֵּר"
    assert [d.word for d in decisions] == ["הספר"]


def test_the_configured_dictionary_lists_the_infinitive() -> None:
    config = load_config()
    resolver = HomographResolver.load(config.path(config.speech_prep.hebrew.homographs.lexicon))
    text, _ = resolver.resolve(
        "אֲנִי רוֹצֶה לְסַפֵּר לְךָ עַל הַסֵּפֶר.", "", "I want to tell you about the book.", Lang.EN
    )
    assert _word(text, "לספר") == "לְסַפֵּר"


def test_part_of_speech_decides_when_nothing_else_does(resolver: HomographResolver) -> None:
    analyzer = _FakeAnalyzer(("הוא", "PRON", ("הוא",)), ("ספר", "VERB", ("ספר",)))
    text, decisions = resolver.resolve("הוּא סֵפֶר.", analyzer=analyzer)
    assert readings_match(_word(text, "ספר"), "סָפַר")
    assert decisions[0].evidence == "morphology:VERB"


def test_the_source_outranks_the_part_of_speech(resolver: HomographResolver) -> None:
    analyzer = _FakeAnalyzer(("הוא", "PRON", ("הוא",)), ("ספר", "VERB", ("ספר",)))
    text, _ = resolver.resolve("הוּא סָפַר.", "", "He is a barber.", Lang.EN, analyzer=analyzer)
    assert readings_match(_word(text, "ספר"), "סַפָּר")


def test_a_listed_form_takes_more_prefixes(resolver: HomographResolver) -> None:
    text, _ = resolver.resolve("מֶהַחַלַב.", "", "from the milk", Lang.EN)
    assert readings_match(_word(text, "מהחלב"), "מֵהֶחָלָב")
    plain, _ = resolver.resolve("והחלב", "", "and the milk", Lang.EN)
    assert readings_match(plain, "וְהֶחָלָב")
