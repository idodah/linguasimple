import pytest

from linguasimple.core.types import Lang, Severity
from linguasimple.validation.checks import (
    check_numbers,
    check_target_language,
    digit_mentions,
    run_deterministic_checks,
    word_number_values,
)


def severities(issues) -> list[Severity]:
    return [i.severity for i in issues]


@pytest.mark.parametrize(
    ("text", "target", "ok"),
    [
        ("הוועדה אישרה תקציב חדש.", Lang.HE, True),
        ("הוועדה של Microsoft אישרה את ה-budget.", Lang.HE, True),
        ("The committee approved the budget.", Lang.HE, False),
        ("The committee approved the budget.", Lang.EN, True),
        ("The Knesset (הכנסת) voted on the new law yesterday.", Lang.EN, True),
        ("הוועדה אישרה תקציב חדש.", Lang.EN, False),
        ("123 456", Lang.HE, False),
        # Short code-switching: few Hebrew letters, but half the words are Hebrew.
        ("תפתח את Google Maps", Lang.HE, True),
        ("תִּפְתַּח אֶת Google Maps.", Lang.HE, True),
        ("שלח ל-Daniel את ה-PowerPoint", Lang.HE, True),
        ("Open Google Maps", Lang.HE, False),
        ("את Google Maps Settings", Lang.HE, False),  # 1 Hebrew word of 4
        # Long outputs keep the letter rule: a wrong-language answer is still caught.
        (
            "The committee approved the new budget for schools and hospitals in the north (בצפון).",
            Lang.HE,
            False,
        ),
    ],
)
def test_target_language(text: str, target: Lang, ok: bool) -> None:
    issues = check_target_language(text, target)
    assert (issues == []) is ok
    assert all(i.severity is Severity.CRITICAL for i in issues)


def test_digit_mentions_handle_thousands_decimals_and_scales() -> None:
    values = [set(m.values) for m in digit_mentions("1,250 people, 3.5% and 3 million dollars")]
    assert values == [{1250.0}, {3.5}, {3.0, 3_000_000.0}]


def test_hebrew_prefix_attached_to_number() -> None:
    assert [m.values for m in digit_mentions("ב2024 ו-15 אנשים")] == [
        frozenset({2024.0}),
        frozenset({15.0}),
    ]


def test_hebrew_number_words_with_prefixes() -> None:
    assert {3.0, 1000.0, 3000.0} <= word_number_values("ושלושה אלף")


@pytest.mark.parametrize(
    ("source", "output"),
    [  # found in the CLTS evaluation run: these were flagged critical and "fixed" by revision
        ("The tenth named storm of the season formed today.", "הסופה ה-10 בעונה נוצרה היום."),
        (
            "Gourley finished eleventh. Jelinek finished sixteenth.",
            "גורלי סיים במקום ה-11. ילינק סיים במקום ה-16.",
        ),
        (
            "גורלי סיים במקום האחד עשר. ילינק סיים במקום השישה עשר.",
            "Gourley finished 11th. Jelinek finished 16th.",
        ),
        ("הוא חגג עשרים ואחת שנים לנישואיו.", "He celebrated 21 years of marriage."),
        ("It lasted twenty-one days.", "זה נמשך 21 ימים."),
        ("היא הגיעה במקום השלישי.", "She came 3rd."),
    ],
)
def test_ordinals_teens_and_compound_number_words(source: str, output: str) -> None:
    assert check_numbers(source, output) == []


def test_same_numbers_pass() -> None:
    assert check_numbers("Budget of 3 million in 2024.", "תקציב של 3 מיליון ב-2024.") == []


def test_scale_rewritten_as_digits_passes() -> None:
    assert check_numbers("3 million people", "3,000,000 אנשים") == []


def test_number_written_as_word_satisfies_source() -> None:
    assert check_numbers("Take 3 pills.", "קחו שלושה כדורים.") == []


def test_changed_number_is_critical_and_missing() -> None:
    issues = check_numbers("Take 3 pills a day.", "קחו 4 כדורים ביום.")
    assert sorted(severities(issues)) == sorted([Severity.CRITICAL, Severity.ERROR])


def test_dropped_number_is_error_only() -> None:
    assert severities(check_numbers("Founded in 1948 by 12 people.", "נוסד ב-1948.")) == [
        Severity.ERROR
    ]


def test_empty_output_short_circuits() -> None:
    issues = run_deterministic_checks("Hello", "   ", Lang.HE)
    assert [i.check for i in issues] == ["not_empty"]
