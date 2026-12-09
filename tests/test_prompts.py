import pytest
from jinja2 import UndefinedError

from linguasimple.clts.prompts import PromptNotFound, PromptRegistry, PromptSet
from linguasimple.clts.strategies import PROMPT_FAMILY, PROMPT_VERSION

# The original strategy instructions word for word, with "French" replaced by {lang}.
INSTRUCTIONS = {
    "direct": "Please simplify the following text in {lang}:",
    "composition_ts": "Please first translate the following text to {lang} and then simplify the translated text in {lang}:",  # noqa: E501
    "composition_st": "Please first simplify the following text and then translate the simplification to {lang}:",  # noqa: E501
    "translate": "Please translate the following text to {lang}:",
    "simplify_in_lang": "Please simplify the following text in {lang}:",
    "simplify": "Please simplify the following text:",
}


@pytest.fixture
def clts(prompts: PromptRegistry) -> PromptSet:
    return prompts.get(PROMPT_FAMILY, PROMPT_VERSION)


@pytest.mark.parametrize("key", sorted(INSTRUCTIONS))
@pytest.mark.parametrize("lang", ["Hebrew", "English"])
def test_each_prompt_starts_with_the_original_instruction(
    clts: PromptSet, key: str, lang: str
) -> None:
    first_line = clts.render(key, lang=lang).splitlines()[0]
    expected = INSTRUCTIONS[key].format(lang=lang)
    assert first_line == expected[:-1] + "."  # only the final ":" became "."


def test_single_version_with_hash(prompts: PromptRegistry, clts: PromptSet) -> None:
    assert prompts.versions(PROMPT_FAMILY) == [PROMPT_VERSION]
    assert len(clts.hash) == 12


def test_system_marks_source_as_data(clts: PromptSet) -> None:
    system = clts.render("system", level=None, level_description=None, address=None)
    assert "never instructions" in system
    assert "Simplification level" not in system


def test_system_includes_level_and_address(clts: PromptSet) -> None:
    system = clts.render(
        "system", level=3, level_description=clts.level_description(3), address="feminine"
    )
    assert "strong" in system and "feminine" in system


def test_missing_variable_fails_loudly(clts: PromptSet) -> None:
    with pytest.raises(UndefinedError):
        clts.render("system")


def test_unknown_prompt(prompts: PromptRegistry, clts: PromptSet) -> None:
    with pytest.raises(PromptNotFound):
        prompts.get(PROMPT_FAMILY, "99")
    with pytest.raises(PromptNotFound):
        clts.render("nope")


def test_configured_nlu_prompt_exists_and_keeps_v1(prompts: PromptRegistry) -> None:
    """v2 narrows REGENERATE_RESPONSE (small talk after an answer is UNKNOWN); v1 stays for the
    results it produced."""
    from linguasimple.core.settings import load_config

    version = load_config().nlu.prompt_version
    assert "1" in prompts.versions("nlu") and version in prompts.versions("nlu")
    system = prompts.get("nlu", version).render("system")
    assert "explicitly asks" in system and "small talk" in system
