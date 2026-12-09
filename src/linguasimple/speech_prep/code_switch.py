"""Code-switching in speech: words of the other language, spoken by this language's voice.

Rewrites the speech text only (the display text is never changed), from the dictionary
configs/hebrew/code_switching.yaml:
- Hebrew answers: a listed English word, with a Hebrew prefix attached by a hyphen, a maqaf or
  directly (ב-WhatsApp, לZoom, ה-app), becomes a vocalized Hebrew transliteration, and the prefix
  gets its vowel (nikud.prefix_vowels): בְּוַוטְסְאַפּ. A Hebrew voice then reads the sentence in one
  accent. Unlisted English words stay as written.
- English answers: a listed Hebrew term becomes its romanization ("ביטוח לאומי" -> Bituakh
  Leumi). Unlisted Hebrew words are romanized from RenikudPlus's reading when a romanizer is
  given (romanize_g2p), else stay as written.
Longer entries match first (Google Maps before Google). Every rewrite is reported.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from linguasimple.hebrew.inflection import PREFIX
from linguasimple.speech_prep.nikud import prefix_vowels, strip_nikud

_HEBREW_RUN = re.compile("[א-ת][א-ת\"'״׳]*(?:\\s+[א-ת][א-ת\"'״׳]*)*")
_HEBREW_TOKEN = re.compile("[א-ת][א-ת\"'״׳]*")


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


@dataclass(frozen=True)
class Loanword:
    forms: tuple[str, ...]  # written forms in the other script (Latin, or Hebrew)
    say: str  # how this language's voice should say it
    spellings: tuple[str, ...] = ()  # Hebrew spellings of an English word (ASR scoring)

    @property
    def key(self) -> str:
        return self.forms[0].lower()


class CodeSwitchLexicon:
    def __init__(self, english_in_hebrew: list[Loanword], hebrew_in_english: list[Loanword]):
        self.english_in_hebrew = english_in_hebrew
        self.hebrew_in_english = hebrew_in_english
        latin = sorted(
            ((f, w) for w in english_in_hebrew for f in w.forms), key=lambda x: -len(x[0])
        )
        self._latin = {f.lower(): w for f, w in latin}
        alternation = "|".join(re.escape(f) for f, _ in latin) or "(?!)"
        # An optional Hebrew prefix, joined by a hyphen, a maqaf or nothing; never inside a word.
        self._latin_pattern = re.compile(
            rf"(?<![א-תA-Za-z0-9])(?:(?P<prefix>[ובכלמהש]{{1,4}})[-־]?)?"
            rf"(?P<word>{alternation})(?![A-Za-z0-9])",
            re.IGNORECASE,
        )
        hebrew = sorted(
            ((_nfc(f), w) for w in hebrew_in_english for f in w.forms), key=lambda x: -len(x[0])
        )
        self._hebrew = dict(hebrew)
        alternation = "|".join(re.escape(f) for f, _ in hebrew) or "(?!)"
        self._hebrew_pattern = re.compile(rf"(?<![א-ת])(?:{alternation})(?![א-ת])")

    @classmethod
    def load(cls, path: Path) -> CodeSwitchLexicon:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

        def entries(key: str, script: str) -> list[Loanword]:
            out = []
            for item in data.get(key) or []:
                forms = tuple(str(f) for f in item[script])
                say = _nfc(str(item["say"]))
                if not forms or not say:
                    raise ValueError(f"{path}: {key} entry needs {script} and say: {item}")
                out.append(
                    Loanword(
                        forms,
                        say,
                        tuple(_nfc(str(h)) for h in item.get("hebrew", ()))
                        if script == "latin"
                        else (),
                    )
                )
            return out

        return cls(entries("english_in_hebrew", "latin"), entries("hebrew_in_english", "hebrew"))

    def for_hebrew_voice(self, text: str) -> tuple[str, list[dict[str, Any]]]:
        """Listed English words in Hebrew text -> vocalized Hebrew transliterations."""
        changes: list[dict[str, Any]] = []

        def replace(m: re.Match[str]) -> str:
            prefix = m.group("prefix") or ""
            if prefix and not PREFIX.match(prefix):
                return m.group(0)
            word = self._latin[m.group("word").lower()]
            spoken = _nfc(prefix_vowels(prefix, word.say) + word.say) if prefix else word.say
            changes.append({"word": m.group(0), "say": spoken, "direction": "en->he"})
            return spoken

        return self._latin_pattern.sub(replace, text), changes

    def for_english_voice(
        self, text: str, romanize: Callable[[str], str | None] | None = None
    ) -> tuple[str, list[dict[str, Any]]]:
        """Listed Hebrew terms in English text -> romanizations; unlisted Hebrew words through
        `romanize` if given."""
        changes: list[dict[str, Any]] = []
        text = _nfc(strip_nikud(text)) if re.search("[א-ת]", text) else text

        def listed(m: re.Match[str]) -> str:
            say = self._hebrew[m.group(0)].say
            changes.append({"word": m.group(0), "say": say, "direction": "he->en"})
            return say

        text = self._hebrew_pattern.sub(listed, text)
        if romanize is None:
            return text, changes

        def unlisted(m: re.Match[str]) -> str:
            say = romanize(m.group(0))
            if not say:
                return m.group(0)
            changes.append({"word": m.group(0), "say": say, "direction": "he->en (g2p)"})
            return say

        return _HEBREW_RUN.sub(unlisted, text), changes

    def spellings(self) -> dict[str, str]:
        """Every written form (Latin lowercased, Hebrew spellings) -> one key per word, so an ASR
        transcript in either script scores the same (לינק = link)."""
        out: dict[str, str] = {}
        for w in self.english_in_hebrew:
            for form in (*w.forms, *w.spellings):
                out.setdefault(form.lower(), w.key)
        return out


# RenikudPlus IPA consonants -> English-readable Latin (kh for χ, so an English voice does not
# say "ch" as in "chair"; tz for ts).
_LATIN_FOR_IPA = {
    "ʁ": "r", "χ": "kh", "ʃ": "sh", "ts": "tz", "ʔ": "", "j": "y", "ɡ": "g", "ʒ": "zh",
    "dʒ": "j", "tʃ": "ch",
}  # fmt: skip


def romanize_g2p(g2p: Any) -> Callable[[str], str | None]:
    """A romanizer built on RenikudPlus (speech_prep.g2p.RenikudG2P): consonant + vowel per
    letter, silent letters dropped, words kept apart."""

    def romanize(hebrew: str) -> str | None:
        plain = _nfc(strip_nikud(hebrew)).replace('"', "").replace("״", "")
        try:
            result = g2p.analyze(plain)
        except Exception:
            return None
        words = []
        for _, _, phones in result.word_phones():
            letters = sorted(phones, key=lambda p: p.index)
            words.append(
                "".join(_LATIN_FOR_IPA.get(p.consonant, p.consonant) + p.vowel for p in letters)
            )
        return " ".join(w for w in words if w) or None

    return romanize
