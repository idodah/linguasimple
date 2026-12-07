"""The real RenikudPlus model (skipped unless onnxruntime is installed and the pinned model is
already in the Hugging Face cache: run the app or the evaluation once to download it)."""

from __future__ import annotations

import pytest

pytest.importorskip("onnxruntime")

from linguasimple.core.settings import RenikudConfig
from linguasimple.speech_prep.g2p import RenikudG2P, phones_to_nikud, readings_match


def _cached(config: RenikudConfig) -> bool:
    from huggingface_hub import try_to_load_from_cache

    files = (config.model_file, config.wrapper_file)
    return all(
        isinstance(try_to_load_from_cache(config.repo, f, revision=config.revision), str)
        for f in files
    )


CONFIG = RenikudConfig()
pytestmark = pytest.mark.skipif(not _cached(CONFIG), reason="RenikudPlus not downloaded")


@pytest.fixture(scope="module")
def g2p() -> RenikudG2P:
    return RenikudG2P(CONFIG)


SENTENCES = [
    "הספר קרא ספר.",
    "הספר ספר את הספרים.",
    "הספר סיפר גברים במספרת גברים.",
    "יש לי שני ילדים ושתי ילדות.",
    "תפתח את Google Maps.",
]


@pytest.mark.parametrize("text", SENTENCES)
def test_decode_matches_the_wrappers_ipa(g2p: RenikudG2P, text: str) -> None:
    """Our per-letter decode reproduces the wrapper's own phonemize() output."""
    assert g2p.analyze(text).ipa == g2p.load().phonemize(text, number_norm="off")


def test_homographs_and_gender(g2p: RenikudG2P) -> None:
    words = phones_to_nikud(g2p.analyze("הספר קרא ספר.")).rstrip(".").split()
    assert readings_match(words[0], "הַסַּפָּר") and readings_match(words[2], "סֵפֶר")
    he, she = (g2p.analyze("אני רוצה ללכת.", speaker=s).ipa for s in ("male", "female"))
    assert "ʁotsˈe" in he and "ʁotsˈa" in she
