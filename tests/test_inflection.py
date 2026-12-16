"""Hebrew word forms (hebrew.inflection) and morphology-aware ASR scoring. No models needed."""

from __future__ import annotations

import pytest

from linguasimple.evaluation.asr_metrics import (
    align,
    spelling_tolerant_errors,
    split_prefix_letters,
    substitution_kind,
)
from linguasimple.hebrew.inflection import base_forms, prefix_splits, spelling_key


def test_prefix_splits_follow_the_proclitic_order() -> None:
    assert ("וכשה", "ספר") in prefix_splits("וכשהספר")
    assert ("מה", "הרים") in prefix_splits("מההרים")
    assert ("הו", "ספר") not in prefix_splits("הוספר")  # ה before ו is not a prefix sequence


def test_spelling_key_ignores_finals_double_letters_and_nikud() -> None:
    assert spelling_key("הַפְנָיָה") == spelling_key("הפנייה") == spelling_key("הפניה")
    assert spelling_key("חריף") == "חריפ"


@pytest.mark.parametrize(
    ("inflected", "listed"),
    [
        ("ביופסיות", "ביופסיה"),
        ("כרוניים", "כרוני"),
        ("נוגדת", "נוגד"),
        ("תופעות", "תופעה"),
        ("השתתפויות", "השתתפות"),
        ("למינונים", "מינון"),
        ("biopsies", "biopsy"),
    ],
)
def test_base_forms_undo_inflection(inflected: str, listed: str) -> None:
    assert spelling_key(listed) in base_forms(inflected)


def test_alignment_and_substitution_kinds() -> None:
    ops = align(["א", "ב", "ג"], ["א", "ד"])
    assert [o[0] for o in ops].count("=") == 1 and len(ops) == 3
    assert substitution_kind("מדרגות", "במדרגות") == "prefix"
    assert substitution_kind("גליונות", "גיליונות") == "spelling"
    assert substitution_kind("האטלנטית", "האטלנטיים") == "inflection"
    assert substitution_kind("ערניים", "תיאור") == "other"


def test_spelling_tolerant_wer_and_prefix_morphemes() -> None:
    assert spelling_tolerant_errors("גליונות ישנים", "גיליונות ישנים").errors == 0
    assert split_prefix_letters("וכשה") == ["ו", "כש", "ה"]
    assert split_prefix_letters("מה") == ["מ", "ה"]
