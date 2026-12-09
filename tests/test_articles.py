from linguasimple.core.types import Lang
from linguasimple.hebrew.morphology import Analysis, Token
from linguasimple.speech_prep.articles import model_reading, resolve_articles, with_article


def _tok(text: str, start: int, pos: str, segs: tuple[str, ...], dep: str = "", head: int = -1):
    return Token(text, start, start + len(text), pos, {}, text, dep, head, 0, segs)


class FakeAnalyzer:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tuple(tokens)

    def analyze(self, text: str) -> Analysis:
        return Analysis(text, self.tokens)


def test_with_and_without_the_article() -> None:
    assert with_article("בַּבַּיִת", 0, False) == "בְּבַיִת"
    assert with_article("בְּבַיִת", 0, True) == "בַּבַּיִת"
    assert with_article("לְרוֹפֵא", 0, True) == "לָרוֹפֵא"  # qamats before ר
    assert with_article("בַּמְּקָרֵר", 0, False) == "בִּמְקָרֵר"  # hiriq before a sheva
    assert with_article("וּבַבַּיִת", 1, False) == "וּבְבַיִת"
    assert with_article("בֶּבַּיִת", 0, False) == "בְּבַיִת"  # malformed model output repaired


def test_model_reading() -> None:
    assert model_reading("בַּבַּיִת", 0) is True
    assert model_reading("בְּבַיִת", 0) is False
    assert model_reading("בֶּבַּיִת", 0) is None


def test_adjective_decides_without_a_source() -> None:
    text = "גָּר בַּבַּיִת גָּדוֹל."
    analyzer = FakeAnalyzer(
        [
            _tok("גר", 0, "VERB", ("גר",)),
            _tok("בבית", 3, "NOUN", ("ב", "בית"), "obl", 0),
            _tok("גדול", 8, "ADJ", ("גדול",), "amod", 1),
        ]
    )
    spoken, decisions = resolve_articles(text, analyzer)
    assert spoken == "גָּר בְּבַיִת גָּדוֹל."
    assert decisions[0].evidence == "adjective" and decisions[0].changed


def test_english_source_pairs_in_order() -> None:
    text = "לְכוּ לַמִּרְפָּאָה וְחַכּוּ בַּתּוֹר."
    analyzer = FakeAnalyzer(
        [
            _tok("לכו", 0, "VERB", ("לכו",)),
            _tok("למרפאה", 4, "NOUN", ("ל", "מרפאה"), "obl", 0),
            _tok("וחכו", 11, "VERB", ("ו", "חכו")),
            _tok("בתור", 16, "NOUN", ("ב", "תור"), "obl", 2),
        ]
    )
    source = "Go to the clinic and wait in a queue."
    spoken, decisions = resolve_articles(text, analyzer, source, Lang.EN)
    assert spoken == "לְכוּ לַמִּרְפָּאָה וְחַכּוּ בְּתוֹר."
    assert [d.definite for d in decisions] == [True, False]
    # without a source, no evidence: the model's reading stays
    assert resolve_articles(text, analyzer)[0] == text
    # words the homograph dictionary decided are skipped
    assert resolve_articles(text, analyzer, source, Lang.EN, skip=frozenset({"בתור"}))[0] == text


def test_construct_takes_no_article() -> None:
    text = "בַּבֵּית סֵפֶר"
    analyzer = FakeAnalyzer(
        [
            _tok("בבית", 0, "NOUN", ("ב", "בית"), "obl", -1),
            _tok("ספר", 5, "NOUN", ("ספר",), "compound:smixut", 0),
        ]
    )
    assert resolve_articles(text, analyzer)[0] == "בְּבֵית סֵפֶר"
