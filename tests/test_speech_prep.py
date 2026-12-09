"""Hebrew TTS preprocessing: normalization, source-aware nikud, validation and fallbacks.
No network: the LLM, the Dicta model and the TTS HTTP endpoints are fakes."""

from __future__ import annotations

import json
from typing import Any, ClassVar

import httpx
import pytest

from linguasimple.clts.prompts import PromptRegistry
from linguasimple.core.gate import _mint_validated
from linguasimple.core.settings import (
    ElevenLabsConfig,
    HebrewSpeechConfig,
    ModelSpec,
    OpenAITTSConfig,
)
from linguasimple.core.types import Lang, OutcomeStatus
from linguasimple.hebrew.morphology import Analysis, Entity
from linguasimple.providers.tts import ElevenLabsTTS, OpenAITTS, RoutedTTS
from linguasimple.speech_prep.checks import normalization_issues
from linguasimple.speech_prep.nikud import (
    LLMDiacritizer,
    LocalDiacritizer,
    has_nikud,
    nikud_coverage,
    preserves_letters,
    restore_matres,
    strip_nikud,
    vowel_signature,
)
from linguasimple.speech_prep.prepare import SpeechPreparer, speech_text
from tests.conftest import ROOT, FakeLLM

BARBER_EN = "The barber read a book."
BARBER_HE = "הספר קרא ספר."
BARBER_SPOKEN = "הַסַּפָּר קָרָא סֵפֶר."


def validated(text: str, source: str = "", source_lang: Lang | None = None, lang=Lang.HE):
    return _mint_validated(text, lang, OutcomeStatus.VERIFIED, source, source_lang)


def preparer(
    answer: Any, mode: str = "full", analyzer=None, prompts: PromptRegistry | None = None, **kw
) -> tuple[SpeechPreparer, FakeLLM]:
    """A SpeechPreparer whose LLM answers with `answer` (a string, a callable, or an error)."""

    def respond(call: dict[str, Any]) -> dict[str, Any]:
        if isinstance(answer, Exception):
            raise answer
        return {"speech_text": answer(call) if callable(answer) else answer}

    llm = FakeLLM(respond)
    assert prompts is not None
    diacritizer = LLMDiacritizer(llm, prompts.get("speech", "v1"), ModelSpec(id="fake-mini"))
    config = HebrewSpeechConfig(diacritization=mode, **kw)  # type: ignore[arg-type]
    return SpeechPreparer(config, analyzer, diacritizer), llm


# --- Nikud utilities ------------------------------------------------------------------------


def test_strip_and_preserve() -> None:
    assert strip_nikud(BARBER_SPOKEN) == BARBER_HE
    assert has_nikud(BARBER_SPOKEN) and not has_nikud(BARBER_HE)
    assert preserves_letters(BARBER_HE, BARBER_SPOKEN)
    assert nikud_coverage(BARBER_SPOKEN) == 1.0
    assert nikud_coverage("הַסַּפָּר קרא ספר.") == pytest.approx(1 / 3)


@pytest.mark.parametrize(
    "vocalized",
    [
        "הַסַּפָּר קָרָא סֵפֶר",  # final period dropped
        "הַסַּפָּר קָרָא סְפָרִים.",  # a word changed
        "הַסַּפָּר קָרָא אֶת הַסֵּפֶר.",  # words added
        "הספר, קרא ספר.",  # punctuation added
    ],
)
def test_preserve_rejects_any_change_beyond_marks(vocalized: str) -> None:
    assert not preserves_letters(BARBER_HE, vocalized)


def test_vowel_signature_tells_homograph_readings_apart() -> None:
    readings = ["סֵפֶר", "סַפָּר", "סָפַר", "סִפֵּר"]
    assert len({vowel_signature(r) for r in readings}) == 4
    assert vowel_signature("סִפֵּר") == vowel_signature("סִ֫פֵר")  # dagesh and meteg ignored
    assert vowel_signature("שֶׁמֶן") != vowel_signature("שָׂמֵן")
    assert vowel_signature("אוּכַל") != vowel_signature("אוֹכַל")  # shuruk vs holam


def test_maqaf_is_punctuation_not_a_mark() -> None:
    assert not preserves_letters("בית ספר", "בֵּית־סֵפֶר")


# --- Normalization ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        # number gender follows the counted noun
        ("קחו 2 טבליות במשך 2 ימים.", "קחו שתי טבליות במשך שני ימים."),
        ("החום עלה ל-3 מעלות.", "החום עלה לשלוש מעלות."),
        ("קיבלתי 1 מעלה.", "קיבלתי מעלה אחת."),
        ("נשארו 3 ימים ו-3 שעות.", "נשארו שלושה ימים ושלוש שעות."),
        # currencies, units, percentages
        ("זה עולה $5 או 20€.", "זה עולה חמישה דולר או עשרים אירו."),
        ("המחיר $1.", "המחיר דולר אחד."),
        ("העלות היא 40 ש״ח.", "העלות היא ארבעים שקלים."),
        ("שקלו 5 kg ושתו 250 ml.", "שקלו חמישה קילוגרם ושתו מאתיים וחמישים מיליליטר."),
        ("החום הוא 37°C.", "החום הוא שלושים ושבע מעלות צלזיוס."),
        ("במהירות 90 km/h.", "במהירות תשעים קילומטר לשעה."),
        ("ההנחה היא 15%.", "ההנחה היא חמישה עשר אחוז."),
        # dates and times
        ("התור ב-12/01/2027 בשעה 9:30.", "התור בשנים עשר בינואר אלפיים עשרים ושבע בשעה תשע וחצי."),
    ],
)
def test_normalization(text: str, spoken: str) -> None:
    assert speech_text(text, Lang.HE) == spoken
    assert normalization_issues(text, spoken) == []


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("יש לעשות MRI.", "יש לעשות אֶם אָר אַיי."),
        ("בדיקת MRI ו-CT.", "בדיקת אֶם אָר אַיי וסִי טִי."),
        ("NASA שלחה לוויין.", "NASA שלחה לוויין."),  # read as a word
        ('שירת בצה"ל.', "שירת בצַהַל."),
        ("פנה לד״ר כהן.", "פנה לדוקטור כהן."),
    ],
)
def test_acronyms(text: str, spoken: str) -> None:
    assert speech_text(text, Lang.HE, latin_acronyms="spell") == spoken
    assert normalization_issues(text, spoken) == []


def test_latin_acronyms_can_be_kept() -> None:
    assert speech_text("יש לעשות MRI.", Lang.HE, latin_acronyms="keep") == "יש לעשות MRI."


def test_normalization_check_catches_lost_words_and_new_digits() -> None:
    display = "מטופלים מעל גיל 65 לא צריכים לקחת יותר מ-2 טבליות."
    assert normalization_issues(display, "מטופלים מעל גיל שישים וחמש צריכים לקחת טבליות.") == [
        "words lost in normalization: יותר לא"
    ]
    assert normalization_issues("נשארו 3 ימים.", "נשארו 4 ימים.")[0].startswith("digits added")


def test_english_is_left_to_the_engine() -> None:
    assert speech_text("Take 2 tablets ($5) at 10:30.", Lang.EN) == "Take 2 tablets ($5) at 10:30."


# --- Source-aware diacritization -------------------------------------------------------------


def test_homograph_resolved_from_the_english_source(prompts: PromptRegistry) -> None:
    speech, llm = preparer(BARBER_SPOKEN, prompts=prompts)
    speakable = speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN))
    assert speakable.speech_text == BARBER_SPOKEN
    assert speakable.display_text == BARBER_HE  # never modified
    call = llm.calls[0]
    assert call["purpose"] == "speech.diacritize.full"
    assert BARBER_EN in call["user"] and BARBER_HE in call["user"]
    assert call["schema"]["required"] == ["speech_text"]  # no reasoning field
    report = speakable.report
    assert report.diacritization == "full" and report.backend == "llm"
    assert report.model == "fake-mini" and report.validation_failures == []
    assert "diacritize" in report.latency_s and len(report.calls) == 1


def test_model_vocalizes_the_normalized_text(prompts: PromptRegistry) -> None:
    seen: list[str] = []

    def answer(call: dict[str, Any]) -> str:
        seen.append(call["user"])
        return "קְחוּ שְׁתֵּי טַבְלִיּוֹת."

    speech, _ = preparer(answer, prompts=prompts)
    speakable = speech.prepare(validated("קחו 2 טבליות.", "Take 2 tablets.", Lang.EN))
    assert '<speech lang="Hebrew">\nקחו שתי טבליות.\n</speech>' in seen[0]
    assert speakable.speech_text == "קְחוּ שְׁתֵּי טַבְלִיּוֹת."
    assert speakable.display_text == "קחו 2 טבליות."


def test_selective_mode_asks_for_ambiguous_words_only(prompts: PromptRegistry) -> None:
    speech, llm = preparer("הַסַּפָּר קרא סֵפֶר.", mode="selective", prompts=prompts)
    speakable = speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN))
    assert "Vocalize only the words" in llm.calls[0]["system"]
    assert llm.calls[0]["purpose"] == "speech.diacritize.selective"
    assert speakable.report.diacritization == "selective"
    assert speakable.report.nikud_coverage == pytest.approx(0.667, abs=0.001)


def test_named_entities_from_dictabert_are_passed_as_hints(prompts: PromptRegistry) -> None:
    class Analyzer:
        def analyze(self, text: str) -> Analysis:
            start = text.find("אפרים")
            entity = Entity("אפרים קישון", "PER", start, start + 11) if start >= 0 else None
            return Analysis(text=text, tokens=(), entities=(entity,) if entity else ())

    display = "אפרים קישון כתב ספר."
    vocalized = "אֶפְרַיִם קִישׁוֹן כָּתַב סֵפֶר."
    speech, llm = preparer(vocalized, analyzer=Analyzer(), prompts=prompts)
    speakable = speech.prepare(validated(display, "Ephraim Kishon wrote a book.", Lang.EN))
    assert "Names in DISPLAY: אפרים קישון" in llm.calls[0]["user"]
    assert "Ephraim Kishon" in llm.calls[0]["user"]
    assert speakable.speech_text == vocalized


def test_monolingual_hebrew_request_has_no_source_block(prompts: PromptRegistry) -> None:
    speech, llm = preparer(BARBER_SPOKEN, prompts=prompts)
    speech.prepare(validated(BARBER_HE))
    assert "<source" not in llm.calls[0]["user"]


# --- Validation failures and fallbacks -------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "failure"),
    [
        ("הַסַּפָּר קָרָא סְפָרִים.", "diacritization changed the text"),  # word changed
        ("", "diacritization changed the text"),  # empty answer
        (RuntimeError("timeout"), "diacritization error: timeout"),  # API failure
    ],
)
def test_bad_diacritization_falls_back_to_plain_text(
    prompts: PromptRegistry, answer: Any, failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    speech, _ = preparer(answer, prompts=prompts)
    speakable = speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN))
    assert speakable.speech_text == BARBER_HE and speakable.display_text == BARBER_HE
    assert speakable.report.diacritization == "off"
    assert speakable.report.validation_failures[0].startswith(failure)
    assert speakable.report.fallback is not None
    assert "speech prep validation failed" in caplog.text


def test_failed_normalization_check_speaks_the_original(
    prompts: PromptRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    import linguasimple.speech_prep.prepare as prepare

    monkeypatch.setattr(
        prepare, "verbalize_numbers", lambda text, counted=None, preceding=None: "שבור"
    )
    speech, _ = preparer(lambda call: "קְחוּ 2 טַבְלִיּוֹת.", prompts=prompts)
    speakable = speech.prepare(validated("קחו 2 טבליות.", "Take 2 tablets.", Lang.EN))
    assert speakable.report.normalized is False
    assert "words lost" in speakable.report.validation_failures[0]
    assert speakable.speech_text == "קְחוּ 2 טַבְלִיּוֹת."  # original text, still vocalized


def test_long_texts_skip_nikud(prompts: PromptRegistry) -> None:
    speech, llm = preparer(BARBER_SPOKEN, prompts=prompts, max_chars=5)
    speakable = speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN))
    assert llm.calls == [] and speakable.speech_text == BARBER_HE
    assert "longer than 5" in (speakable.report.fallback or "")


def test_off_and_english_make_no_call(prompts: PromptRegistry) -> None:
    speech, llm = preparer(BARBER_SPOKEN, mode="off", prompts=prompts)
    assert speech.prepare(validated(BARBER_HE)).speech_text == BARBER_HE
    speech, llm2 = preparer(BARBER_SPOKEN, prompts=prompts)
    english = speech.prepare(validated("The barber read a book.", lang=Lang.EN))
    assert english.speech_text == "The barber read a book."
    assert llm.calls == [] and llm2.calls == []


@pytest.mark.parametrize(
    ("plain", "vocalized", "repaired"),
    [
        ("השולחן", "הַשֻּׁלְחָן", "הַשּׁוּלְחָן"),  # dictionary spelling: qubuts -> shuruk
        ("החום", "הַחֹם", "הַחוֹם"),  # holam -> holam male
        ("סיפר", "סִפֵּר", "סִיפֵּר"),  # dropped yod comes back bare
        ("השולחן", "הַשֻּׁו*לְחָן".replace("*", ""), "הַשּׁוּלְחָן"),  # Dicta's matres form
        ("הספר", "הַסֵּפֶר", "הַסֵּפֶר"),  # nothing to repair
    ],
)
def test_restore_matres(plain: str, vocalized: str, repaired: str) -> None:
    import unicodedata

    result = restore_matres(plain, vocalized)
    assert result is not None and result == unicodedata.normalize("NFC", repaired)
    assert preserves_letters(plain, result)


@pytest.mark.parametrize("vocalized", ["הַסַּפָּרִים", "סְפָר", "הַסֵּפֶר!"])
def test_restore_matres_rejects_other_changes(vocalized: str) -> None:
    assert restore_matres("הספר", vocalized) is None


def test_dictionary_spelling_from_the_model_is_repaired_not_dropped(
    prompts: PromptRegistry,
) -> None:
    speech, _ = preparer("הַסֵּפֶר עַל הַשֻּׁלְחָן.", prompts=prompts)
    speakable = speech.prepare(validated("הספר על השולחן.", "The book is on the table.", Lang.EN))
    assert speakable.report.validation_failures == []
    assert strip_nikud(speakable.speech_text) == "הספר על השולחן."
    assert "שּׁוּלְחָן" in speakable.speech_text


def test_source_awareness_can_be_switched_off(prompts: PromptRegistry) -> None:
    speech, llm = preparer(BARBER_SPOKEN, prompts=prompts, source_aware=False)
    speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN))
    assert "<source" not in llm.calls[0]["user"] and BARBER_EN not in llm.calls[0]["user"]


def test_normalization_can_be_switched_off(prompts: PromptRegistry) -> None:
    speech, _ = preparer(BARBER_SPOKEN, mode="off", prompts=prompts, normalize=False)
    speakable = speech.prepare(validated("**קחו 2 טבליות.**"))
    assert speakable.speech_text == "קחו 2 טבליות."  # markup removed only
    assert speakable.report.normalized is False and speakable.report.fallback is None


def test_prepared_text_is_reused(prompts: PromptRegistry) -> None:
    speech, llm = preparer(BARBER_SPOKEN, prompts=prompts)
    item = validated(BARBER_HE, BARBER_EN, Lang.EN)
    assert speech.prepare(item) is speech.prepare(item)
    assert len(llm.calls) == 1


# --- Local Dicta backend ---------------------------------------------------------------------


class FakeMenaked:
    """Mimics dictabert-large-char-menaked's predict(): '*' after kept matres lectionis."""

    OUT: ClassVar[dict[str, str]] = {
        "הספר קרא ספר.": "הַסֵּפֶר קָרָא סֵפֶר.",
        "הילדים לימדו.": "הַיְּלָדִים לִי*מְּדוּ.",
    }

    def predict(self, sentences, tokenizer, mark_matres_lectionis=None):
        assert mark_matres_lectionis == "*"
        return [self.OUT[s] for s in sentences]


def test_local_backend_keeps_letters_and_sentence_spacing() -> None:
    local = LocalDiacritizer("dicta-il/dictabert-large-char-menaked", "4dfc20b9")
    local._model, local._tokenizer = FakeMenaked(), object()
    speech = SpeechPreparer(HebrewSpeechConfig(diacritization="full", backend="local"), None, local)
    speakable = speech.prepare(validated("הספר קרא ספר.  הילדים לימדו."))
    assert speakable.speech_text == "הַסֵּפֶר קָרָא סֵפֶר. הַיְּלָדִים לִימְּדוּ."
    assert speakable.report.backend == "local" and speakable.report.diacritization == "full"
    assert speakable.report.model == "dicta-il/dictabert-large-char-menaked@4dfc20b"


def test_local_backend_without_the_source_misreads_the_homograph() -> None:
    """Why source-aware nikud exists: without the English, הספר is read as 'the book'."""
    local = LocalDiacritizer("repo", "rev")
    local._model, local._tokenizer = FakeMenaked(), object()
    speech = SpeechPreparer(HebrewSpeechConfig(diacritization="full"), None, local)
    spoken = speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN)).speech_text
    assert spoken.split()[0] != BARBER_SPOKEN.split()[0]


# --- TTS providers ---------------------------------------------------------------------------


def _elevenlabs(send_language_code: bool) -> tuple[ElevenLabsTTS, list[dict[str, Any]]]:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, content=b"mp3")

    config = ElevenLabsConfig(
        model_id="eleven_v3", voice_id="v", send_language_code=send_language_code
    )
    tts = ElevenLabsTTS("key", config)
    tts._http = httpx.Client(base_url=tts.BASE_URL, transport=httpx.MockTransport(handler))
    return tts, bodies


def test_elevenlabs_gets_speech_text_and_language_code(prompts: PromptRegistry) -> None:
    speech, _ = preparer(BARBER_SPOKEN, prompts=prompts)
    speakable = speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN))
    tts, bodies = _elevenlabs(send_language_code=True)
    tts.synthesize(speakable)
    assert bodies[0]["text"] == BARBER_SPOKEN and bodies[0]["language_code"] == "he"
    tts, bodies = _elevenlabs(send_language_code=False)
    tts.synthesize(speakable)
    assert "language_code" not in bodies[0]


class _OpenAIResponse:
    def read(self) -> bytes:
        return b"mp3"


class _OpenAISpeech:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.inputs: list[str] = []

    def create(self, **kwargs: Any) -> _OpenAIResponse:
        self.kwargs = kwargs
        self.inputs.append(kwargs["input"])
        return _OpenAIResponse()


class _OpenAIAudio:
    def __init__(self) -> None:
        self.speech = _OpenAISpeech()


class FakeOpenAIClient:
    def __init__(self) -> None:
        self.audio = _OpenAIAudio()


def test_openai_tts_is_told_about_nikud(prompts: PromptRegistry) -> None:
    client = FakeOpenAIClient()
    tts = OpenAITTS(client, OpenAITTSConfig(model="gpt-4o-mini-tts", voice="coral"))
    speech, _ = preparer(BARBER_SPOKEN, prompts=prompts)
    tts.synthesize(speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN)))
    kwargs = client.audio.speech.kwargs
    assert kwargs["input"] == BARBER_SPOKEN and "nikud" in kwargs["instructions"]


def test_hebrew_is_spoken_by_openai_and_english_by_elevenlabs(prompts: PromptRegistry) -> None:
    from linguasimple.core.settings import Secrets, load_config
    from linguasimple.orchestrator import build_tts

    config = load_config()
    assert config.tts.preferred_provider == "elevenlabs"
    # Hebrew on OpenAI (the configured fallback for Gemini) still routes as before.
    config.tts.hebrew_provider, config.tts.hebrew_fallback = "openai", None
    secrets = Secrets(openai_api_key="o", elevenlabs_api_key="e")  # type: ignore[arg-type]
    client = FakeOpenAIClient()
    tts = build_tts(config, secrets, client, None)
    assert isinstance(tts, RoutedTTS) and isinstance(tts.default, ElevenLabsTTS)
    eleven, bodies = _elevenlabs(send_language_code=True)
    tts.default = eleven

    speech, _ = preparer(BARBER_SPOKEN, prompts=prompts)
    hebrew = tts.synthesize(speech.prepare(validated(BARBER_HE, BARBER_EN, Lang.EN)))
    english = tts.synthesize(speech.prepare(validated("Take two tablets.", lang=Lang.EN)))
    assert hebrew.provider == "openai" and client.audio.speech.inputs == [BARBER_SPOKEN]
    assert english.provider == "elevenlabs" and [b["text"] for b in bodies] == ["Take two tablets."]


def test_hebrew_provider_unset_or_without_elevenlabs_key_uses_one_provider() -> None:
    from linguasimple.core.settings import Secrets, load_config
    from linguasimple.orchestrator import build_tts

    config = load_config()
    both = Secrets(openai_api_key="o", elevenlabs_api_key="e")  # type: ignore[arg-type]
    config.tts.hebrew_provider = None
    assert isinstance(build_tts(config, both, FakeOpenAIClient(), None), ElevenLabsTTS)
    config.tts.hebrew_provider = "openai"
    openai_only = Secrets(openai_api_key="o", elevenlabs_api_key=None)  # type: ignore[arg-type]
    assert isinstance(build_tts(config, openai_only, FakeOpenAIClient(), None), OpenAITTS)


# --- Evaluation data and scoring --------------------------------------------------------------


def test_eval_cases_are_consistent() -> None:
    from linguasimple.evaluation.tts_prep_eval import load_cases

    cases = load_cases(ROOT / "eval_data" / "tts_prep" / "cases.jsonl")
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        for plain, gold in case.get("targets", {}).items():
            assert strip_nikud(gold) == plain, case["id"]
            assert plain in case["display"], case["id"]
        assert "targets" in case or "speech_plain" in case or "manual_only" in case, case["id"]
        if expected := case.get("speech_plain"):
            spoken = speech_text(case["display"], Lang.HE, latin_acronyms="spell")
            matches = strip_nikud(spoken) == strip_nikud(expected)
            # known gaps stay in the challenge set; when one is fixed, drop its marker
            assert matches != bool(case.get("known_gap")), case["id"]
            assert normalization_issues(case["display"], spoken) == [], case["id"]


def test_eval_scoring() -> None:
    from linguasimple.evaluation.tts_prep_eval import summarize, target_hits

    targets = {"הספר": "הַסַּפָּר", "ספר": "סֵפֶר"}
    assert target_hits(BARBER_SPOKEN, targets) == {"הספר": True, "ספר": True}
    assert target_hits("הַסֵּפֶר קרא ספר.", targets) == {"הספר": False, "ספר": False}
    rows = [
        {"condition": "full", "target_hits": {"a": True, "b": False}, "failures": [],
         "fallback": None, "coverage": 1.0, "seconds": 0.5, "calls": []},
        {"condition": "full", "normalization_ok": True, "failures": ["x"], "fallback": "y",
         "coverage": 0.0, "seconds": 0.5, "calls": []},
    ]  # fmt: skip
    (row,) = summarize(rows, ["full"])
    assert row["reading_accuracy"] == 0.5 and row["normalization"] == 1.0
    assert row["letters_kept"] == 0.5 and row["fallbacks"] == 1
