from pathlib import Path

from linguasimple.core.settings import HebrewSpeechConfig, RenikudConfig
from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import Analysis, Token
from linguasimple.speech_prep.g2p import STRESS_NIKUD
from linguasimple.speech_prep.prepare import SpeechPreparer
from linguasimple.speech_prep.stress import StressLexicon, mark_stress, resolve_stress

LEXICON = StressLexicon.load(Path("configs/hebrew/stress.yaml"))


def _tok(text: str, start: int, pos: str, feats: dict[str, str] | None = None, dep: str = "",
         head: int = -1) -> Token:  # fmt: skip
    return Token(text, start, start + len(text), pos, feats or {}, text, dep, head, 0, (text,))


class FakeAnalyzer:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tuple(tokens)

    def analyze(self, text: str) -> Analysis:
        return Analysis(text, self.tokens)


def _she_came(*rest: Token) -> FakeAnalyzer:
    return FakeAnalyzer([_tok("היא", 0, "PRON"), _tok("באה", 4, "VERB", {"Gender": "Fem"}), *rest])


def test_mark_stress_on_a_syllable_from_the_end() -> None:
    assert mark_stress("בָּאָה", 2) == f"בָּ{STRESS_NIKUD}אָה"
    assert mark_stress("בָּאָה", 1) == f"בָּאָ{STRESS_NIKUD}ה"
    assert mark_stress(f"בָּ{STRESS_NIKUD}אָה", 1) == f"בָּאָ{STRESS_NIKUD}ה"  # moved
    assert mark_stress("וּבָאָה", 2) == f"וּבָ{STRESS_NIKUD}אָה"
    assert mark_stress("בָּא", 2) == "בָּא"  # one syllable: unchanged


def test_english_source_decides_and_is_marked() -> None:
    text = "הִיא בָּאָה."
    _, decisions = resolve_stress(text, LEXICON, _she_came(), None, "She came.", Lang.EN)
    assert [(d.word, d.stress, d.evidence) for d in decisions] == [("באה", 2, "source:past")]
    spoken, _ = resolve_stress(
        text, LEXICON, _she_came(), None, "She is coming.", Lang.EN, write_marks=True
    )
    assert spoken == f"הִיא בָּאָ{STRESS_NIKUD}ה."


def test_hebrew_time_words_whole_words_only() -> None:
    _, past = resolve_stress("הִיא בָּאָה אֶתְמוֹל.", LEXICON, _she_came(_tok("אתמול", 8, "ADV")))
    assert past[0].stress == 2 and past[0].evidence == "context:past"
    _, none = resolve_stress("הִיא בָּאָה לְמָחֳרָת.", LEXICON, _she_came(_tok("למחרת", 8, "ADV")))
    assert none == []  # למחרת is not מחר


def test_coordinated_verb_tense() -> None:
    analyzer = _she_came(_tok("ויצאה", 8, "VERB", {"Tense": "Past"}, "conj", 1))
    _, decisions = resolve_stress("הִיא בָּאָה וְיָצְאָה.", LEXICON, analyzer)
    assert decisions[0].stress == 2 and decisions[0].evidence == "conj:ויצאה"


def test_masculine_and_nouns_are_other_words() -> None:
    he_wanted = FakeAnalyzer([_tok("הוא", 0, "PRON"), _tok("רצה", 4, "VERB", {"Gender": "Masc"})])
    assert resolve_stress("הוּא רָצָה אֶתְמוֹל.", LEXICON, he_wanted)[1] == []
    portion = FakeAnalyzer([_tok("קחו", 0, "VERB"), _tok("מנה", 4, "NOUN")])
    _, decisions = resolve_stress("קְחוּ מָנָה.", LEXICON, portion)
    assert decisions[0].stress == 1 and decisions[0].evidence == "pos:NOUN"


def test_preparer_marks_only_with_targeted() -> None:
    text = "הִיא בָּאָה אֶתְמוֹל."
    analyzer = _she_came(_tok("אתמול", 8, "ADV"))
    for marks, expected in (("off", text), ("targeted", f"הִיא בָּ{STRESS_NIKUD}אָה אֶתְמוֹל.")):
        config = HebrewSpeechConfig(
            diacritization="off",
            normalize=False,
            renikud=RenikudConfig.model_validate({"stress_marks": marks}),
        )
        preparer = SpeechPreparer(config, analyzer, stress=LEXICON)
        spoken, report = preparer.prepare_text(text, Lang.HE)
        assert spoken == expected
        assert report.stress[0]["evidence"] == "context:past"
