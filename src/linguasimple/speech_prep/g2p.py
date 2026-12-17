"""Hebrew grapheme-to-phoneme with notmax123/RenikudPlus (ONNX, Apache-2.0).

RenikudPlus reads unvocalized Hebrew and predicts, for every letter, a consonant (b or v, k or
χ, ʃ or s, silent, ...), a vowel (a e i o u or none) and whether the syllable is stressed. Its
own wrapper joins these into IPA. It can condition on the speaker's and the listener's gender.

No TTS engine used here accepts IPA (Gemini, OpenAI and ElevenLabs take plain text), so the IPA
is never sent to TTS. The per-letter predictions are turned into what the engines do read:
nikud (dagesh for b/k/p, shin/sin dots, vowel points) and optionally a stress mark. They are
also compared with Dicta's nikud to find words the two models read differently.

Input must be unvocalized: the model was trained on plain letters and turns nikud into noise
(tested: the marks come back inside the IPA). Callers strip nikud and merge explicit nikud back.

The model's wrapper (renikud_onnx.py) is code from the model repository. It is downloaded at a
pinned, reviewed revision (it imports only numpy and onnxruntime; no network or file writes).
"""

from __future__ import annotations

import importlib.util
import logging
import os
import re
import threading
import time
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from types import ModuleType
from typing import Any

from linguasimple.core.settings import RenikudConfig

log = logging.getLogger(__name__)

GENDER_IDS = {"unknown": 0, "male": 1, "female": 2}
STRESS_MARK = "ˈ"
_HEBREW_LETTER = re.compile("[א-ת]")
_GERESH_CHARS = ("'", '"')


@dataclass(frozen=True)
class Phone:
    """RenikudPlus's reading of one Hebrew letter."""

    index: int  # position of the letter in the analyzed text
    letter: str
    consonant: str  # IPA ("b", "v", "ʃ", "ts", ...); "" = silent letter
    vowel: str  # a e i o u; "" = no vowel
    stressed: bool


@dataclass(frozen=True)
class G2PResult:
    text: str  # the (unvocalized) text analyzed
    phones: tuple[Phone, ...]
    ipa: str
    model: str
    latency_s: float

    def word_phones(self) -> list[tuple[int, int, tuple[Phone, ...]]]:
        """(start, end, phones) for every whitespace-separated token with Hebrew letters."""
        out = []
        for m in re.finditer(r"\S+", self.text):
            phones = tuple(p for p in self.phones if m.start() <= p.index < m.end())
            if phones:
                out.append((m.start(), m.end(), phones))
        return out


def _load_module(path: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location("renikud_onnx", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RenikudG2P:
    """Loaded lazily on first use, once per process; results memoized per (text, genders)."""

    name = "renikud"

    def __init__(self, config: RenikudConfig | None = None, memo_size: int = 256) -> None:
        self.config = config or RenikudConfig()
        self.model_id = f"{self.config.repo}@{self.config.revision[:7]}/{self.config.model_file}"
        self._lock = threading.Lock()
        self._g2p: Any = None
        self._module: ModuleType | None = None
        self._memo: OrderedDict[tuple[str, int, int], G2PResult] = OrderedDict()
        self._memo_size = memo_size

    def load(self) -> Any:
        with self._lock:
            if self._g2p is None:
                os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
                from huggingface_hub import hf_hub_download

                start = time.perf_counter()
                c = self.config
                wrapper = hf_hub_download(c.repo, c.wrapper_file, revision=c.revision)
                model = hf_hub_download(c.repo, c.model_file, revision=c.revision)
                self._module = _load_module(wrapper)
                self._g2p = self._module.G2P(model)
                log.info(
                    "RenikudPlus loaded: %s (gender inputs: %s) in %.1f s",
                    self.model_id,
                    self._g2p.supports_gender,
                    time.perf_counter() - start,
                )
            return self._g2p

    def clear_cache(self) -> None:
        with self._lock:
            self._memo.clear()

    @property
    def supports_gender(self) -> bool:
        return bool(self.load().supports_gender)

    def analyze(self, text: str, speaker: str = "unknown", listener: str = "unknown") -> G2PResult:
        """Per-letter readings of `text`, which must carry no nikud."""
        key = (text, GENDER_IDS[speaker], GENDER_IDS[listener])
        with self._lock:
            if (hit := self._memo.get(key)) is not None:
                self._memo.move_to_end(key)
                return hit
        g2p = self.load()
        start = time.perf_counter()
        phones: list[Phone] = []
        ipa: list[str] = []
        offset = 0
        assert self._module is not None
        for window in self._module.split_for_decode(text, limit=self._module.SAFE_CHUNK_CHARS):
            with self._lock:  # one ONNX run at a time (the session is shared)
                window_phones = self._decode(g2p, window, key[1], key[2])
            phones += [
                Phone(p.index + offset, p.letter, p.consonant, p.vowel, p.stressed)
                for p in window_phones
            ]
            ipa.append(to_ipa(window, window_phones))
            offset += len(window)
        result = G2PResult(
            text, tuple(phones), "".join(ipa), self.model_id, time.perf_counter() - start
        )
        with self._lock:
            self._memo[key] = result
            while len(self._memo) > self._memo_size:
                self._memo.popitem(last=False)
        return result

    def _decode(self, g2p: Any, text: str, speaker: int, listener: int) -> list[Phone]:
        """One ONNX run, decoded like the wrapper's G2P._phonemize_window (pinned revision),
        but keeping the per-letter predictions instead of only the joined IPA string."""
        import numpy as np  # pyright: ignore[reportMissingImports]

        module = self._module
        assert module is not None
        # The wrapper's grapheme normalization maps one character to one character (geresh
        # and gershayim variants to ' and "), so offsets stay aligned with `text`.
        model_text = module.normalize_graphemes(text)
        if len(model_text) != len(text):
            raise ValueError("grapheme normalization changed the text length")
        unk = g2p._vocab.get("[UNK]", 0)
        ids = [g2p._cls_id, *(g2p._vocab.get(c, unk) for c in model_text), g2p._sep_id]
        offsets = [(0, 0), *((i, i + 1) for i in range(len(model_text))), (0, 0)]
        feeds = {
            "input_ids": np.array([ids], dtype=np.int64),
            "attention_mask": np.ones((1, len(ids)), dtype=np.int64),
        }
        if g2p.supports_gender:
            feeds["speaker"] = np.array([speaker], dtype=np.int64)
            feeds["target_speaker"] = np.array([listener], dtype=np.int64)
        cons_logits, vowel_logits, stress_logits = g2p._session.run(
            ["consonant_logits", "vowel_logits", "stress_logits"], feeds
        )
        if g2p.exact_map_default:
            cons_pred, vowel_pred, stressed = g2p._exact_map(
                offsets,
                model_text,
                cons_logits[0].astype(np.float32),
                vowel_logits[0].astype(np.float32),
                stress_logits[0].astype(np.float32),
            )
        else:
            cons_pred = cons_logits[0].argmax(-1)
            vowel_pred = vowel_logits[0].argmax(-1)
            stressed = g2p._best_stress_per_word(offsets, model_text, stress_logits[0], vowel_pred)

        phones = []
        for tok, (start, end) in enumerate(offsets):
            if end - start != 1 or not _HEBREW_LETTER.match(model_text[start]):
                continue
            char = model_text[start]
            cid = int(cons_pred[tok])
            allowed = g2p._letter_constraints.get(char)
            if allowed is not None and cid not in allowed:
                cid = max(allowed, key=lambda x: cons_logits[0][tok, x])
            consonant = g2p._consonant_vocab.get(cid, "∅")
            if char in g2p._geresh_map and end < len(model_text) and model_text[end] == "'":
                consonant = g2p._geresh_map[char]
            vowel = g2p._vowel_vocab.get(int(vowel_pred[tok]), "∅")
            phones.append(
                Phone(
                    index=start,
                    letter=char,
                    consonant="" if consonant == "∅" else consonant,
                    vowel="" if vowel == "∅" else vowel,
                    stressed=tok in stressed and vowel != "∅",
                )
            )
        return phones


def to_ipa(text: str, phones: list[Phone] | tuple[Phone, ...]) -> str:
    """IPA as the wrapper writes it: [consonant][ˈ][vowel] per letter, other characters
    passed through, geresh marks dropped, furtive patah (word-final ח with a) as "aχ"."""
    by_index = {p.index: p for p in phones}
    out: list[str] = []
    for i, ch in enumerate(text):
        p = by_index.get(i)
        if p is None:
            if ch not in _GERESH_CHARS and ch not in "׳״":
                out.append(ch)
            continue
        word_final = i + 1 >= len(text) or not text[i + 1].isalpha()
        stress = STRESS_MARK if p.stressed else ""
        if p.letter == "ח" and word_final and p.vowel == "a":
            out.append(stress + "aχ")
        else:
            out.append(p.consonant + stress + p.vowel)
    return "".join(out)


# --- Phones <-> nikud ------------------------------------------------------------------------

SHEVA, HATAF_SEGOL, HATAF_PATAH, HATAF_QAMATS = "ְ", "ֱ", "ֲ", "ֳ"
HIRIQ, TSERE, SEGOL, PATAH, QAMATS = "ִ", "ֵ", "ֶ", "ַ", "ָ"
HOLAM, HOLAM_HASER, QUBUTS, DAGESH = "ֹ", "ֺ", "ֻ", "ּ"
METEG, SHIN_DOT, SIN_DOT, QAMATS_QATAN = "ֽ", "ׁ", "ׂ", "ׇ"
STRESS_NIKUD = "֫"  # ole: the stress mark of Phonikud-style vocalization

_VOWEL_TO_NIKUD = {"a": PATAH, "e": SEGOL, "i": HIRIQ, "o": HOLAM, "u": QUBUTS}
_HARD = {"ב": "b", "כ": "k", "ך": "k", "פ": "p", "ף": "p"}  # dagesh = the plosive


def _last_vowel(phones: tuple[Phone, ...] | list[Phone]) -> int | None:
    vowels = [i for i, p in enumerate(phones) if p.vowel]
    return vowels[-1] if vowels else None


def word_to_nikud(word: str, phones: tuple[Phone, ...], stress_marks: str = "off") -> str:
    """Vocalize one token (`word`, offsets relative to the token) from RenikudPlus phones.

    Vowels: a -> patah, e -> segol, i -> hiriq, o -> holam, u -> qubuts (Israeli Hebrew does not
    distinguish patah/qamats or segol/tsere). A silent ו after o/u becomes holam male / shuruk.
    Dagesh marks b/k/p, the dot marks shin or sin, sheva marks a vowelless consonant inside the
    word. Stress (U+05AB) by `stress_marks`: off | non_final | all."""
    marks: dict[int, str] = {}
    by_index = {p.index: p for p in phones}
    ordered = sorted(phones, key=lambda p: p.index)
    last_letter = ordered[-1].index if ordered else -1
    last_vowel = _last_vowel(ordered)
    for n, p in enumerate(ordered):
        m = ""
        if p.letter in _HARD and p.consonant == _HARD[p.letter]:
            m += DAGESH
        if p.letter == "ש":
            m += SHIN_DOT if p.consonant == "ʃ" else SIN_DOT if p.consonant == "s" else ""
        prev = by_index.get(p.index - 1)
        silent_vav = p.letter == "ו" and not p.consonant
        if silent_vav and p.vowel == "u":
            m += DAGESH  # shuruk
        elif silent_vav and p.vowel == "o":
            m += HOLAM  # holam male
        elif silent_vav and not p.vowel and prev is not None and prev.vowel in ("o", "u"):
            # mater after o/u: the vowel moves onto the ו
            marks[prev.index] = marks.get(prev.index, "").replace(_VOWEL_TO_NIKUD[prev.vowel], "")
            m += HOLAM if prev.vowel == "o" else DAGESH
        elif p.vowel:
            m += _VOWEL_TO_NIKUD[p.vowel]
        elif p.consonant and p.index != last_letter and p.letter not in "אהע":
            m += SHEVA  # a consonant without a vowel inside the word
        if p.stressed and stress_marks != "off":
            final = last_vowel is not None and n == last_vowel
            if stress_marks == "all" or not final:
                m += STRESS_NIKUD
        marks[p.index] = marks.get(p.index, "") + m
    out = "".join(ch + marks.get(i, "") for i, ch in enumerate(word))
    return unicodedata.normalize("NFC", out)


def strip_stress_marks(text: str) -> str:
    """`text` without stress marks (U+05AB); every other mark is kept."""
    return text.replace(STRESS_NIKUD, "")


def phones_to_nikud(result: G2PResult, stress_marks: str = "off") -> str:
    """The analyzed text with nikud derived from RenikudPlus (letters unchanged)."""
    pieces: list[str] = []
    pos = 0
    for start, end, phones in result.word_phones():
        local = tuple(
            Phone(p.index - start, p.letter, p.consonant, p.vowel, p.stressed) for p in phones
        )
        pieces.append(result.text[pos:start])
        pieces.append(word_to_nikud(result.text[start:end], local, stress_marks))
        pos = end
    pieces.append(result.text[pos:])
    return unicodedata.normalize("NFC", "".join(pieces))


# Reading classes from nikud, for comparing a vocalized word with RenikudPlus phones.
_NIKUD_VOWELS: dict[str, frozenset[str]] = {
    PATAH: frozenset("a"),
    QAMATS: frozenset("ao"),  # qamats gadol or qatan: same glyph
    HATAF_PATAH: frozenset("a"),
    HATAF_QAMATS: frozenset("o"),
    QAMATS_QATAN: frozenset("o"),
    SEGOL: frozenset("e"),
    TSERE: frozenset("e"),
    HATAF_SEGOL: frozenset("e"),
    HIRIQ: frozenset("i"),
    HOLAM: frozenset("o"),
    HOLAM_HASER: frozenset("o"),
    QUBUTS: frozenset("u"),
    SHEVA: frozenset({"", "e"}),  # silent or vocal sheva
}


@dataclass(frozen=True)
class LetterReading:
    letter: str
    vowels: frozenset[str] | None  # None = no vowel mark (unknown or none)
    hard: bool | None  # b/k/p letters: dagesh present
    shin: str | None  # "ʃ" / "s" / None


def nikud_readings(word: str) -> list[LetterReading]:
    """Per Hebrew letter: which vowels, plosive/fricative and shin/sin its nikud allows. A mater
    ו carrying holam/shuruk gives its vowel to the letter before it, as RenikudPlus does."""
    letters: list[list[Any]] = []
    for ch in unicodedata.normalize("NFD", word):
        if _HEBREW_LETTER.match(ch):
            letters.append([ch, ""])
        elif letters and "֑" <= ch <= "ׇ":
            letters[-1][1] += ch
    out: list[LetterReading] = []
    for letter, marks in letters:
        vowels: set[str] = set()
        for mark in marks:
            vowels |= _NIKUD_VOWELS.get(mark, frozenset())
        shin = "ʃ" if SHIN_DOT in marks else "s" if SIN_DOT in marks else None
        hard = (DAGESH in marks) if letter in _HARD else None
        reading = LetterReading(letter, frozenset(vowels) if vowels else None, hard, shin)
        if letter == "ו":
            vav_vowel = None
            if (HOLAM in marks or HOLAM_HASER in marks) and vowels == {"o"}:
                vav_vowel = "o"  # holam male
            elif DAGESH in marks and not vowels:
                vav_vowel = "u"  # shuruk (a vowelless ו with dagesh)
            prev = out[-1] if out else None
            if vav_vowel and prev is not None and prev.vowels is None:
                # the mater carries the vowel of the letter before it
                out[-1] = LetterReading(prev.letter, frozenset(vav_vowel), prev.hard, prev.shin)
                reading = LetterReading(letter, frozenset({""}), None, None)
            elif vav_vowel:
                reading = LetterReading(letter, frozenset(vav_vowel), None, None)
        out.append(reading)
    return out


def _phone_readings(phones: tuple[Phone, ...]) -> list[Phone]:
    """Phones with a mater ו's o/u moved to the letter before it (comparable to nikud)."""
    out = list(phones)
    for n in range(1, len(out)):
        p = out[n]
        if p.letter == "ו" and not p.consonant and p.vowel in ("o", "u") and not out[n - 1].vowel:
            prev = out[n - 1]
            out[n - 1] = Phone(prev.index, prev.letter, prev.consonant, p.vowel, p.stressed)
            out[n] = Phone(p.index, p.letter, "", "", False)
    return out


def readings_match(predicted: str, gold: str) -> bool:
    """Do two vocalizations of the same letters sound the same in Israeli Hebrew? Compares,
    per letter, the vowel (patah = qamats, segol = tsere, sheva = none or e), b/k/p versus
    v/χ/f, and shin versus sin. A letter without marks reads as having no vowel."""
    a, b = nikud_readings(predicted), nikud_readings(gold)
    if [x.letter for x in a] != [x.letter for x in b]:
        return False
    for p, g in zip(a, b, strict=True):
        if not (p.vowels or frozenset({""})) & (g.vowels or frozenset({""})):
            return False
        if g.hard is not None and bool(p.hard) != g.hard:
            return False
        if g.shin is not None and p.shin != g.shin:
            return False
    return True


def stress_from_end(ipa_word: str) -> int | None:
    """Stressed syllable counted from the end (1 = final, 2 = penultimate), from IPA with ˈ."""
    if STRESS_MARK not in ipa_word:
        return None
    return len(re.findall("[aeiou]", ipa_word.split(STRESS_MARK, 1)[1])) or None


def reading_conflicts(word: str, phones: tuple[Phone, ...]) -> list[str]:
    """Where the nikud of `word` and RenikudPlus disagree: vowel, b/k/p, shin/sin. Letters
    without a vowel mark are not compared (nikud is often partial)."""
    nikud = nikud_readings(word)
    ren = _phone_readings(phones)
    if len(nikud) != len(ren):
        return ["letter count differs"]
    issues = []
    for n, (a, b) in enumerate(zip(nikud, ren, strict=True)):
        if a.vowels is not None and b.vowel not in a.vowels:
            allowed = "/".join(sorted(a.vowels)) or "-"
            issues.append(f"{n}:{a.letter} vowel {allowed}≠{b.vowel or '-'}")
        bkp = b.consonant in ("b", "v", "k", "χ", "p", "f")
        if a.hard is not None and bkp and a.hard != (b.consonant in ("b", "k", "p")):
            issues.append(f"{n}:{a.letter} {'hard' if a.hard else 'soft'}≠{b.consonant}")
        if a.shin is not None and b.consonant in ("ʃ", "s") and a.shin != b.consonant:
            issues.append(f"{n}:{a.letter} {a.shin}≠{b.consonant}")
    return issues
