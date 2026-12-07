"""Pronunciation backends built on RenikudPlus (see speech_prep.g2p).

- RenikudDiacritizer:      nikud derived from RenikudPlus's per-letter readings (vowels,
                           dagesh for b/k/p, shin/sin), optionally with stress marks.
- DictaRenikudDiacritizer: Dicta (dictabert-large-char-menaked) vocalizes the sentence; then
                           RenikudPlus reads the same plain text and every word is compared.
                           Where they disagree (a homograph read differently, b/v, shin/sin,
                           a gendered form) the configured policy picks one, and the conflict is
                           reported. RenikudPlus also supplies stress, which Dicta does not mark.

Each model runs once per text: Dicta on the sentence, RenikudPlus on the same plain text. The
TTS engine gets nikud text only; the IPA stays in the report.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any

from linguasimple.speech_prep.g2p import (
    STRESS_NIKUD,
    Phone,
    RenikudG2P,
    _last_vowel,
    phones_to_nikud,
    reading_conflicts,
    to_ipa,
    word_to_nikud,
)
from linguasimple.speech_prep.nikud import (
    Diacritization,
    DiacritizationRequest,
    Diacritizer,
    preserves_letters,
    restore_matres,
)

log = logging.getLogger(__name__)
_HEBREW_LETTER = re.compile("[א-ת]")


class RenikudDiacritizer:
    name = "renikud"

    def __init__(self, g2p: RenikudG2P, stress_marks: str = "off") -> None:
        self.g2p = g2p
        self.stress_marks = stress_marks

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        result = self.g2p.analyze(request.text, request.speaker_gender, request.listener_gender)
        return Diacritization(
            text=phones_to_nikud(result, self.stress_marks),
            backend=self.name,
            model=result.model,
            mode="full",
            ipa=result.ipa,
        )


def add_stress_mark(word: str, letter_number: int) -> str:
    """Put the stress mark on the n-th Hebrew letter of a vocalized word (after its marks)."""
    out: list[str] = []
    seen = -1
    chars = unicodedata.normalize("NFD", word)
    for i, ch in enumerate(chars):
        out.append(ch)
        if _HEBREW_LETTER.match(ch):
            seen += 1
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if seen == letter_number and not ("֑" <= nxt <= "ׇ"):
            if STRESS_NIKUD not in chars:
                out.append(STRESS_NIKUD)
            out.append(chars[i + 1 :])
            break
    return unicodedata.normalize("NFC", "".join(out))


class DictaRenikudDiacritizer:
    name = "dicta_renikud"

    def __init__(
        self,
        dicta: Diacritizer,
        g2p: RenikudG2P,
        conflict_policy: str = "renikud",
        stress_marks: str = "off",
    ) -> None:
        self.dicta = dicta
        self.g2p = g2p
        self.conflict_policy = conflict_policy
        self.stress_marks = stress_marks

    def diacritize(self, request: DiacritizationRequest) -> Diacritization:
        plain = request.text
        dicta = self.dicta.diacritize(request)
        vocalized = restore_matres(plain, dicta.text) or dicta.text
        if not preserves_letters(plain, vocalized):
            return dicta  # rejected by the caller's letter check
        g2p = self.g2p.analyze(plain, request.speaker_gender, request.listener_gender)

        plain_tokens = list(re.finditer(r"\S+", plain))
        voc_tokens = re.findall(r"\S+", vocalized)
        voc_parts = re.split(r"(\S+)", vocalized)  # separators at even positions
        if len(plain_tokens) != len(voc_tokens):
            log.warning("token mismatch between Dicta and the input; RenikudPlus not applied")
            return dicta
        phones_at = {start: phones for start, _, phones in g2p.word_phones()}
        conflicts: list[dict[str, Any]] = []
        new_tokens: list[str] = []
        for m, word in zip(plain_tokens, voc_tokens, strict=True):
            phones = phones_at.get(m.start())
            if not phones:
                new_tokens.append(word)
                continue
            local = tuple(
                Phone(p.index - m.start(), p.letter, p.consonant, p.vowel, p.stressed)
                for p in phones
            )
            issues = reading_conflicts(word, local)
            if issues:
                renikud_word = word_to_nikud(m.group(), local, self.stress_marks)
                chosen = self.conflict_policy
                conflicts.append(
                    {
                        "word": m.group(),
                        "dicta": word,
                        "renikud": renikud_word,
                        "ipa": to_ipa(m.group(), local),
                        "issues": issues,
                        "chosen": chosen,
                    }
                )
                if chosen == "renikud":
                    new_tokens.append(renikud_word)
                    continue
            new_tokens.append(self._stress(word, local))
        for n, token in enumerate(new_tokens):
            voc_parts[2 * n + 1] = token
        text = unicodedata.normalize("NFC", "".join(voc_parts))
        if conflicts:
            log.info(
                "Dicta/RenikudPlus disagree on %d word(s): %s (policy: %s)",
                len(conflicts),
                ", ".join(c["word"] for c in conflicts),
                self.conflict_policy,
            )
        return Diacritization(
            text=text,
            backend=self.name,
            model=f"{dicta.model} + {g2p.model}",
            mode="full",
            calls=dicta.calls,
            ipa=g2p.ipa,
            conflicts=conflicts,
        )

    def _stress(self, word: str, phones: tuple[Phone, ...]) -> str:
        if self.stress_marks == "off":
            return word
        ordered = sorted(phones, key=lambda p: p.index)
        stressed = [n for n, p in enumerate(ordered) if p.stressed]
        if not stressed:
            return word
        if self.stress_marks == "non_final" and stressed[0] == _last_vowel(ordered):
            return word
        return add_stress_mark(word, stressed[0])  # phones = the word's Hebrew letters
