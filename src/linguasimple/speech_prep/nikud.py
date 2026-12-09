"""Hebrew diacritization (nikud) for TTS.

Two backends behind one protocol:
- LLMDiacritizer: source-aware. The model sees the source text (usually English), the Hebrew
  display text and the speech text, and vocalizes the speech text. Homographs are resolved by
  the source meaning and the Hebrew context: "The barber read a book" -> הַסַּפָּר קָרָא סֵפֶר.
- LocalDiacritizer: dicta-il/dictabert-large-char-menaked on this machine (no source text,
  full nikud only).

Whatever a backend returns must pass `preserves_letters`: with the marks removed it must be the
input exactly. Diacritization may add marks, never change, add or drop a character.
"""

from __future__ import annotations

import itertools
import logging
import os
import re
import threading
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal, Protocol

from linguasimple.clts.prompts import PromptSet
from linguasimple.core.settings import ModelSpec
from linguasimple.core.types import Lang, LLMCall
from linguasimple.hebrew.inflection import PREFIX
from linguasimple.hebrew.morphology import split_sentences
from linguasimple.providers.llm import LLMClient, string_fields

log = logging.getLogger(__name__)

Mode = Literal["selective", "full"]

# Hebrew points and cantillation. Not included: maqaf (05BE), paseq (05C0), sof pasuq (05C3)
# and nun hafukha (05C6), which are punctuation or letters, not marks.
_MARKS = re.compile("[֑-ׇֽֿׁׂׅׄ]")
_HEBREW_LETTER = re.compile("[א-ת]")


def strip_nikud(text: str) -> str:
    return _MARKS.sub("", unicodedata.normalize("NFD", text))


def has_nikud(text: str) -> bool:
    return bool(_MARKS.search(unicodedata.normalize("NFD", text)))


def has_hebrew(text: str) -> bool:
    return bool(_HEBREW_LETTER.search(text))


def preserves_letters(plain: str, vocalized: str) -> bool:
    """True when `vocalized` is `plain` plus Hebrew marks and nothing else."""
    return unicodedata.normalize("NFC", strip_nikud(vocalized)) == unicodedata.normalize(
        "NFC", strip_nikud(plain)
    )


_HOLAM, _QUBUTS, _DAGESH = "ֹ", "ֻ", "ּ"


def _clusters(text: str) -> list[list[str]]:
    """[base char, marks] per character (NFD), marks attached to the preceding base."""
    out: list[list[str]] = []
    for ch in unicodedata.normalize("NFD", text):
        if _MARKS.match(ch) and out:
            out[-1][1] += ch
        else:
            out.append([ch, ""])
    return out


def restore_matres(plain: str, vocalized: str) -> str | None:
    """Put back vowel letters (ו, י) that a diacritizer dropped by switching to the defective
    dictionary spelling (שולחן -> שֻׁלְחָן, חום -> חֹם), carrying the vowel onto the letter:
    holam + ו -> וֹ, qubuts + ו -> וּ (שׁוּלְחָן, חוֹם). Also moves holam/qubuts onto a bare
    ו that follows it. Returns None if the texts differ in any other way."""
    want = [c for c, _ in _clusters(strip_nikud(plain))]
    have = _clusters(vocalized)
    out: list[list[str]] = []
    j = 0
    for ch in want:
        if j < len(have) and have[j][0] == ch:
            out.append(list(have[j]))
            j += 1
        elif ch in "וי":
            out.append([ch, ""])  # dropped vowel letter
        else:
            return None
    if j != len(have):
        return None
    for prev, cur in itertools.pairwise(out):
        if cur[0] != "ו" or cur[1] or not _HEBREW_LETTER.match(prev[0]):
            continue
        if _HOLAM in prev[1]:
            prev[1], cur[1] = prev[1].replace(_HOLAM, ""), _HOLAM
        elif _QUBUTS in prev[1]:
            prev[1], cur[1] = prev[1].replace(_QUBUTS, ""), _DAGESH
    return unicodedata.normalize("NFC", "".join(c + m for c, m in out))


_SHEVA, _PATAH, _QAMATS, _HIRIQ, _TSERE = "ְ", "ַ", "ָ", "ִ", "ֵ"


def prefix_vowels(prefix: str, nikud: str) -> str:
    """Standard vowels for a prefix written before a vocalized word `nikud`: ו וְ (וּ before
    ב מ פ or a sheva), ש שֶׁ, כש כְּשֶׁ, ב/כ/ל with sheva (hiriq before a sheva),
    מ מִ (מֵ before a guttural), the article הַ (הָ before א ע ר).
    Definiteness after ב/כ/ל is not guessed (sheva)."""
    first, marks = _clusters(nikud)[0]
    m = PREFIX.match(prefix)
    assert m is not None
    vav, sub, prep = m.groups()
    out = ""
    if vav:
        out += "ו" + ("ּ" if first in "במפ" or _SHEVA in marks else _SHEVA)
    if sub:
        out += "כְּשֶׁ" if sub == "כש" else "שֶׁ"
    if prep in ("ה", "מה"):
        if prep == "מה":
            out += "מֵ"
        out += "ה" + (_QAMATS if first in "אער" else _PATAH)
    elif prep == "מ":
        out += "מ" + (_TSERE if first in "אהחער" else _HIRIQ)
    elif prep:
        out += prep + ("ּ" if prep in "בכ" else "") + (_HIRIQ if _SHEVA in marks else _SHEVA)
    return unicodedata.normalize("NFC", out)


_IGNORED_MARKS = re.compile("[֑-ֽ֯]")  # cantillation, stress, meteg


def merge_given_nikud(given: str, predicted: str) -> tuple[str, int]:
    """Respect nikud that was already in the text, letter by letter: a letter without given
    marks takes the prediction; a letter with given marks keeps them, unless the prediction
    contains every one of them (then the fuller prediction is used). So a fully vocalized word
    stays as written, a partly vocalized word is completed around its given marks, and a
    prefix in front of a vocalized word (ה + רַמַטְכָּל) still gets nikud.
    Returns the merged text and the number of words where given marks overrode the model.
    Both texts must have the same letters; otherwise the prediction is returned unchanged."""
    g_clusters, p_clusters = _clusters(given), _clusters(predicted)
    if [c for c, _ in g_clusters] != [c for c, _ in p_clusters]:
        return predicted, 0
    out: list[str] = []
    overridden_words: set[int] = set()
    word = 0
    for (char, g_marks), (_, p_marks) in zip(g_clusters, p_clusters, strict=True):
        if char.isspace():
            word += 1
        g_reading = {_SAME_SOUND.get(m, m) for m in _IGNORED_MARKS.sub("", g_marks)}
        p_reading = {_SAME_SOUND.get(m, m) for m in _IGNORED_MARKS.sub("", p_marks)}
        if not g_marks or g_reading <= p_reading:
            out.append(char + p_marks)
        else:
            out.append(char + g_marks)
            overridden_words.add(word)
    return unicodedata.normalize("NFC", "".join(out)), len(overridden_words)


def fully_vocalized(text: str) -> bool:
    """Every Hebrew word carries nikud (one-letter words excepted)."""
    words = [w for w in re.findall(r"[א-ת֑-ׇ]+", text) if len(strip_nikud(w)) > 1]
    return bool(words) and all(has_nikud(w) for w in words)


def nikud_coverage(text: str) -> float:
    """Share of Hebrew words that carry at least one mark."""
    words = [w for w in re.findall(r"[א-ת֑-ׇ]+", text) if has_hebrew(w)]
    return sum(has_nikud(w) for w in words) / len(words) if words else 0.0


# For comparing readings: variants that sound the same map to one mark.
_SAME_SOUND = {
    "ֱ": "ֶ",  # hataf segol -> segol
    "ֲ": "ַ",  # hataf patah -> patah
    "ֳ": "ָ",  # hataf qamats -> qamats
    "ׇ": "ָ",  # qamats qatan -> qamats (same glyph; o vs a is not marked apart)
    "ֺ": "ֹ",  # holam haser for vav -> holam
}
_VOWELS = set("ִֵֶַָֹֻׁׂ")  # + shin/sin dots


def vowel_signature(word: str) -> tuple[str, ...]:
    """Per letter, the marks that decide the reading: vowels, shin/sin dot, and dagesh in vav
    (shuruk). Sheva, other dagesh, meteg and cantillation are ignored, so correct spellings
    that differ only in those compare equal."""
    letters: list[str] = []
    for ch in unicodedata.normalize("NFD", word):
        if _HEBREW_LETTER.match(ch):
            letters.append(ch)
        elif letters and ch == "ּ" and letters[-1][0] == "ו":
            letters[-1] += ch
        elif letters and (mark := _SAME_SOUND.get(ch, ch)) in _VOWELS:
            letters[-1] += mark
    return tuple("".join(sorted(x[1:])) for x in letters)


@dataclass(frozen=True)
class DiacritizationRequest:
    text: str  # the speech text (normalized, no nikud yet) to vocalize
    display_text: str  # the validated Hebrew text the user sees
    source_text: str = ""
    source_lang: Lang | None = None
    mode: Mode = "selective"
    entities: tuple[str, ...] = ()  # names found by DictaBERT, as pronunciation hints
    # Who speaks and who is addressed (RenikudPlus gender conditioning): unknown|male|female
    speaker_gender: str = "unknown"
    listener_gender: str = "unknown"


@dataclass
class Diacritization:
    text: str
    backend: str
    model: str
    mode: Mode
    calls: list[LLMCall] = field(default_factory=list)
    ipa: str = ""  # RenikudPlus backends: the IPA (report only; never sent to TTS)
    conflicts: list[dict[str, Any]] = field(default_factory=list)  # Dicta vs RenikudPlus


class Diacritizer(Protocol):
    name: str

    def diacritize(self, request: DiacritizationRequest) -> Diacritization: ...


class LLMDiacritizer:
    """One structured-output call to the configured OpenAI model (cached like every LLM call)."""

    name = "llm"

    def __init__(self, llm: LLMClient, prompts: PromptSet, model: ModelSpec) -> None:
        self._llm = llm
        self._prompts = prompts
        self._model = model

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        variables = {
            "mode": request.mode,
            "source_lang": request.source_lang.english_name if request.source_lang else "",
            "source": request.source_text,
            "display": request.display_text,
            "speech": request.text,
            "entities": list(request.entities),
        }
        response = self._llm.complete(
            model=self._model,
            system=self._prompts.render("diacritize_system", **variables),
            user=self._prompts.render("diacritize_user", **variables),
            json_schema=string_fields("speech_text"),
            purpose=f"speech.diacritize.{request.mode}",
        )
        text = str((response.data or {}).get("speech_text", ""))
        return Diacritization(
            text=unicodedata.normalize("NFC", text.strip()),
            backend=self.name,
            model=self._model.id,
            mode=request.mode,
            calls=[response.call],
        )


class LocalDiacritizer:
    """dicta-il/dictabert-large-char-menaked, loaded lazily (needs the `morph` extra)."""

    name = "local"

    def __init__(self, repo: str, revision: str) -> None:
        self._repo = repo
        self._revision = revision
        self._lock = threading.Lock()
        self._model: Any = None
        self._tokenizer: Any = None
        self._vocalize = lru_cache(maxsize=256)(self._vocalize_uncached)

    def clear_cache(self) -> None:
        self._vocalize.cache_clear()

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            from huggingface_hub import hf_hub_download  # pyright: ignore[reportMissingImports]
            from transformers import (  # pyright: ignore[reportMissingImports]
                AutoModel,
                PreTrainedTokenizerFast,
            )

            # The model is character-level (one token per letter), defined in tokenizer.json.
            # AutoTokenizer on transformers 5 rebuilds a word-level BertTokenizer from vocab.txt
            # instead, so every word becomes [UNK] and the output is garbage: load the file.
            self._tokenizer = PreTrainedTokenizerFast(
                tokenizer_file=hf_hub_download(
                    self._repo, "tokenizer.json", revision=self._revision
                ),
                model_max_length=2048,
                unk_token="[UNK]",
                cls_token="[CLS]",
                sep_token="[SEP]",
                pad_token="[PAD]",
                mask_token="[MASK]",
            )
            # trust_remote_code runs Dicta's model code, pinned to the reviewed revision.
            model = AutoModel.from_pretrained(
                self._repo, revision=self._revision, trust_remote_code=True
            )
            model.eval()
            self._model = model

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        if request.mode != "full":
            log.debug("local diacritizer supports full nikud only; using full")
        return Diacritization(
            text=self._vocalize(request.text),
            backend=self.name,
            model=f"{self._repo}@{self._revision[:7]}",
            mode="full",
        )

    def _vocalize_uncached(self, text: str) -> str:
        self.load()
        parts = split_sentences(text)
        if not parts:
            return text
        with self._lock:
            # '*' marks matres lectionis instead of deleting them; removing the '*' keeps
            # every letter of the input.
            outputs = self._model.predict(
                [s for _, s in parts], self._tokenizer, mark_matres_lectionis="*"
            )
        pieces: list[str] = []
        pos = 0
        for (start, sentence), out in zip(parts, outputs, strict=True):
            vocalized = out if "*" in sentence else out.replace("*", "")
            pieces.append(text[pos:start])
            pieces.append(vocalized)
            pos = start + len(sentence)
        pieces.append(text[pos:])
        return unicodedata.normalize("NFC", "".join(pieces))
