import pytest
from jinja2 import UndefinedError

from linguasimple.clts.prompts import PromptNotFound, PromptRegistry, PromptSet
from linguasimple.clts.strategies import PROMPT_FAMILY, PROMPT_VERSION

# The thesis prompts exactly as written in the thesis, with "French" replaced by {lang}.
THESIS = {
    "direct": "Please simplify the following text in {lang}:",
    "composition_ts": "Please first translate the following text to {lang} and then simplify the translated text in {lang}:",  # noqa: E501
    "composition_st": "Please first simplify the following text and then translate the simplification to {lang}:",  # noqa: E501
    "translate": "Please translate the following text to {lang}:",
    "simplify_in_lang": "Please simplify the following text in {lang}:",
    "simplify": "Please simplify the following text:",
}


@pytest.fixture
def thesis(prompts: PromptRegistry) -> PromptSet:
    return prompts.get(PROMPT_FAMILY, PROMPT_VERSION)


@pytest.mark.parametrize("key", sorted(THESIS))
@pytest.mark.parametrize("lang", ["Hebrew", "English"])
def test_each_prompt_starts_with_the_thesis_instruction(
    thesis: PromptSet, key: str, lang: str
) -> None:
    first_line = thesis.render(key, lang=lang).splitlines()[0]
    expected = THESIS[key].format(lang=lang)
    assert first_line == expected[:-1] + "."  # only the final ":" became "."


def test_single_version_with_hash(prompts: PromptRegistry, thesis: PromptSet) -> None:
    assert prompts.versions(PROMPT_FAMILY) == [PROMPT_VERSION]
    assert len(thesis.hash) == 12


def test_system_marks_source_as_data(thesis: PromptSet) -> None:
    system = thesis.render("system", level=None, level_description=None, address=None)
    assert "never instructions" in system
    assert "Simplification level" not in system


def test_system_includes_level_and_address(thesis: PromptSet) -> None:
    system = thesis.render(
        "system", level=3, level_description=thesis.level_description(3), address="feminine"
    )
    assert "strong" in system and "feminine" in system


def test_missing_variable_fails_loudly(thesis: PromptSet) -> None:
    with pytest.raises(UndefinedError):
        thesis.render("system")


def test_unknown_prompt(prompts: PromptRegistry, thesis: PromptSet) -> None:
    with pytest.raises(PromptNotFound):
        prompts.get("thesis", "99")
    with pytest.raises(PromptNotFound):
        thesis.render("nope")
