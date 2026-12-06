import math
from pathlib import Path

import numpy as np
import pytest

from linguasimple.core.types import Lang
from linguasimple.evaluation.asr_eval import Row, summarize, wav_bytes
from linguasimple.evaluation.asr_metrics import (
    add_noise,
    char_errors,
    edit_distance,
    normalize,
    numeral_recall,
    word_errors,
    words,
)
from linguasimple.evaluation.datasets import own_recordings
from linguasimple.providers.asr import FasterWhisperASR, RoutedASR, Transcript


@pytest.mark.parametrize(
    ("text", "normalized"),
    [
        ("שָׁלוֹם, עוֹלָם!", "שלום עולם"),
        ('צה"ל ו־צה״ל', "צהל וצהל"),
        ("Hello, World", "hello world"),
        ("גיל 65", "גיל שישים וחמש"),
        ("ב-2024", "באלפיים עשרים וארבע"),
        ("ב-1.1.11 ו-3.5 ו-1,250", "באחת אחת אחת עשרה ושלוש נקודה חמש ואלף מאתיים וחמישים"),
        ("מ־3", "משלוש"),
        ("Room 65", "room 65"),  # digits stay digits in English
    ],
)
def test_normalize(text: str, normalized: str) -> None:
    assert normalize(text) == normalized


def test_edit_distance() -> None:
    assert edit_distance("abc", "abc") == 0
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance([], ["a", "b"]) == 2


def test_wer_ignores_formatting_and_number_gender() -> None:
    assert word_errors("מטופלים מעל גיל 65.", "מטופלים מעל גיל שישים וחמש").errors == 0
    assert word_errors("קחו שלושה כדורים", "קחו שלוש כדורים").errors == 0
    w = word_errors("קחו שתי טבליות ביום", "קחו שתי תבליות ביום")
    assert (w.errors, w.total) == (1, 4)
    assert char_errors("קחו שתי טבליות ביום", "קחו שתי תבליות ביום").errors == 1


def test_number_gender_ignored_after_prefixes() -> None:
    assert word_errors("זכה במקום השישה והאחד", "זכה במקום השש והאחת").errors == 0


def test_unquote_csv() -> None:
    from linguasimple.evaluation.datasets import unquote_csv

    assert unquote_csv('"נשיא ארה""ב אמר ""כן"""') == 'נשיא ארה"ב אמר "כן"'
    assert unquote_csv("plain text") == "plain text"
    assert words('"נשיא ארה""ב"'[1:-1].replace('""', '"')) == ["נשיא", "ארהב"]


def test_numeral_recall() -> None:
    r = numeral_recall("בשעה 9 עם 2 טבליות", "בשעה תשע עם טבליות")
    assert (r.errors, r.total) == (1, 2)  # 9 found as a word, 2 missed
    assert numeral_recall("no numbers", "none").total == 0


@pytest.mark.parametrize(
    ("reference", "hypothesis", "missed"),
    [
        ("נפגשנו ב-6:30 בבוקר", "נפגשנו בשש וחצי בבוקר", 0),
        ("נפגשנו ב-6:30 בבוקר", "נפגשנו ב-6:30 בבוקר", 0),
        ("נפגשנו ב-6:30 בבוקר", "נפגשנו בשש בבוקר", 1),
        ("at 23:35 the train left", "at 1135 the train left", 1),
        ("at 18:15 we met", "at six fifteen we met", 0),
        ("at 18:15 we met", "at quarter past six we met", 0),
    ],
)
def test_numeral_recall_times(reference: str, hypothesis: str, missed: int) -> None:
    r = numeral_recall(reference, hypothesis)
    assert (r.errors, r.total) == (missed, 1)


def test_add_noise_hits_target_snr() -> None:
    t = np.linspace(0, 1, 16_000, dtype=np.float32)
    clean = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    noisy = add_noise(clean, 10.0, seed=1)
    snr = 10 * math.log10(np.mean(clean**2) / np.mean((noisy - clean) ** 2))
    assert snr == pytest.approx(10.0, abs=0.3)
    assert np.array_equal(noisy, add_noise(clean, 10.0, seed=1))  # reproducible


def test_wav_bytes_header() -> None:
    data = wav_bytes(np.zeros(1600, dtype=np.float32))
    assert data[:4] == b"RIFF" and len(data) == 44 + 3200


def _row(
    system: str, errors: int, words: int, lang: str = "he", detected: str | None = None
) -> Row:
    return Row("r", "fleurs", lang, f"u{errors}", [], system, "clean", "ref", "hyp", errors, words,
               errors, words * 4, 0, 0, 10.0, 5.0, False, 0.9, detected)  # fmt: skip


def test_summarize_rates_rtf_and_language_id() -> None:
    rows = [
        _row("ivrit", 1, 10, detected="he"),
        _row("ivrit", 3, 10, detected="he"),
        _row("api", 0, 10),
    ]
    by_system = {s["system"]: s for s in summarize(rows)}
    assert by_system["ivrit"]["wer"] == 0.2 and by_system["ivrit"]["n"] == 2
    assert by_system["ivrit"]["real_time_factor"] == 0.5
    assert by_system["ivrit"]["language_id_accuracy"] == 1.0
    assert by_system["api"]["language_id_accuracy"] is None


def test_own_recordings(tmp_path: Path) -> None:
    (tmp_path / "references.tsv").write_text(
        "file\tlanguage\ttext\ttags\nclip1.wav\the\tהתור ב-9:30\tnumbers, times\n", encoding="utf-8"
    )
    [utt] = own_recordings(tmp_path)
    assert (utt.id, utt.language, utt.tags) == ("own-clip1", Lang.HE, ("numbers", "times"))
    assert utt.audio == tmp_path / "clip1.wav"


# --- Routing ----------------------------------------------------------------------------------


class FakeASR:
    def __init__(self, name: str, text: str) -> None:
        self.name, self.text = name, text
        self.calls: list[Lang | None] = []

    def transcribe(self, audio, language=None) -> Transcript:  # type: ignore[no-untyped-def]
        self.calls.append(language)
        return Transcript(self.text, language, 0.9, self.name, 1.0, False)


def routed(hebrew_text: str) -> tuple[RoutedASR, FakeASR, FakeASR]:
    hebrew, api = FakeASR("ivrit", hebrew_text), FakeASR("api", "Hello there")
    return RoutedASR(hebrew, api), hebrew, api  # type: ignore[arg-type]


def test_hebrew_audio_stays_on_the_local_model() -> None:
    router, _, api = routed("שלום לכולם")
    t = router.transcribe(b"x")
    assert (t.model, t.language) == ("ivrit", Lang.HE) and api.calls == []


def test_english_audio_without_hint_is_retranscribed_by_the_api() -> None:
    router, hebrew, api = routed("Please translate this into simple Hebrew")
    assert router.transcribe(b"x").model == "api"
    assert hebrew.calls == [None] and api.calls == [None]


def test_language_hints_skip_the_detour() -> None:
    router, hebrew, _ = routed("שלום")
    assert router.transcribe(b"x", Lang.EN).model == "api" and hebrew.calls == []
    router.transcribe(b"x", Lang.HE)
    assert hebrew.calls == [Lang.HE]


def test_build_asr_falls_back_to_api_when_ivrit_is_off() -> None:
    from linguasimple.core.settings import load_config
    from linguasimple.orchestrator import build_asr

    config = load_config()
    api = FakeASR("api", "x")
    off = config.model_copy(update={"asr": config.asr.model_copy(update={"hebrew": "api"})})
    assert build_asr(off, api, None) is api  # type: ignore[arg-type]
    on = build_asr(config, api, None)  # type: ignore[arg-type]
    try:
        import faster_whisper  # noqa: F401  # pyright: ignore[reportMissingImports]
    except ImportError:
        assert on is api
    else:
        assert isinstance(on, RoutedASR) and isinstance(on.hebrew, FasterWhisperASR)
        assert on.hebrew.repo == "ivrit-ai/whisper-large-v3-turbo-ct2"
