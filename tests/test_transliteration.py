from typing import Any

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import CLTSRequest, Lang, Severity
from linguasimple.hebrew.transliteration import transliterated_words
from linguasimple.validation.judge import Judge, TransliterationCheck
from linguasimple.validation.pipeline import Validator
from tests.conftest import GOOD_VERDICT, FakeLLM

BARBER = "The barber counted how many pages there are in his book."


def test_english_word_in_hebrew_letters() -> None:
    found = transliterated_words(BARBER, "הברבר ספר כמה עמודים יש בספר שלו.")
    assert [(t.english, t.hebrew) for t in found] == [("barber", "הברבר")]
    assert transliterated_words(BARBER, "הספר ספר כמה עמודים יש בספר שלו.") == []


def test_names_and_short_words_are_not_candidates() -> None:
    assert transliterated_words("Kennedy spoke.", "קנדי דיבר.") == []  # a name
    assert transliterated_words("I don't know.", "אני לא יודע מה המדיניות.") == []  # 3 consonants
    found = transliterated_words("Check the temperature.", "בדקו את הטמפרטורה.")
    assert [t.english for t in found] == ["temperature"]  # a candidate; the model call decides


def _validator(llm: FakeLLM, prompts: PromptRegistry, model: ModelSpec, **kw: Any) -> Validator:
    return Validator(
        Judge(llm, prompts, model), None, TransliterationCheck(llm, prompts, model), **kw
    )


def test_unusual_transliteration_is_an_error(prompts: PromptRegistry, model: ModelSpec) -> None:
    def respond(call: dict[str, Any]) -> dict[str, Any]:
        if call["purpose"] == "validation.transliteration":
            return {
                "words": [
                    {
                        "hebrew": "הברבר",
                        "usual_word": False,
                        "meaning_in_hebrew": "barbarian",
                        "better_word": "הספר",
                    }
                ]
            }
        return GOOD_VERDICT

    llm = FakeLLM(respond)
    request = CLTSRequest(source_text=BARBER, source_lang=Lang.EN, target_lang=Lang.HE)
    report = _validator(llm, prompts, model).validate(request, "הברבר ספר כמה עמודים יש בספר שלו.")
    errors = [i for i in report.issues if i.check == "transliteration"]
    assert len(errors) == 1 and errors[0].severity is Severity.ERROR
    assert "barbarian" in errors[0].message and report.needs_revision
