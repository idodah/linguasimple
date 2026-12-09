"""Hebrew word forms (hebrew.inflection), inflection-aware glossary lookup and morphology-aware
ASR scoring. No models needed."""

from __future__ import annotations

from pathlib import Path

import pytest

from linguasimple.agent.glossary import Glossary
from linguasimple.evaluation.asr_metrics import (
    align,
    spelling_tolerant_errors,
    split_prefix_letters,
    substitution_kind,
)
from linguasimple.hebrew.inflection import base_forms, phrase_matches, prefix_splits, spelling_key

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def glossary() -> Glossary:
    return Glossary(ROOT / "configs" / "glossary.json")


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


def test_inflection_is_undone_in_one_direction_only() -> None:
    assert not phrase_matches("דלק", "דלקת")  # fuel is not inflammation
    assert phrase_matches("דלקות", "דלקת")


def test_construct_phrases_match_with_the_article_on_the_second_word() -> None:
    assert phrase_matches("לתופעות הלוואי", "תופעת לוואי")
    assert phrase_matches("המחלות הכרוניות", "מחלה כרונית")
    assert not phrase_matches("תופעה", "תופעת לוואי")


@pytest.mark.parametrize(
    ("query", "entry"),
    [
        ("לתופעות הלוואי", "side_effect"),
        ("ביופסיות", "biopsy"),
        ("מדללי הדם", "anticoagulant"),
        ("בקופת החולים", "health_fund"),
        ("הפניות לרופא", "referral"),
        ("antibiotics", "antibiotic"),
    ],
)
def test_glossary_finds_inflected_terms(glossary: Glossary, query: str, entry: str) -> None:
    assert glossary.lookup(query)[0].id == entry


@pytest.mark.parametrize("query", ["דלק", "דלתות", "מינוי", "כרובית", "קופסה"])
def test_glossary_does_not_match_look_alikes(glossary: Glossary, query: str) -> None:
    assert glossary.lookup(query) == []


def test_glossary_eval_data_scores(glossary: Glossary) -> None:
    import json

    cases = [json.loads(x) for x in (ROOT / "eval_data/glossary/lookups.jsonl").open("rb")]
    for case in cases:
        hits = [e.id for e in glossary.lookup(case["query"])]
        if case["expected"] is None:
            assert hits == [], case
    found = sum(
        [e.id for e in glossary.lookup(c["query"])][:1] == [c["expected"]]
        for c in cases
        if c["expected"]
    )
    assert found >= 57  # 57 of 58 when written; a drop means a rule regressed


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
