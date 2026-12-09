"""Hebrew morphology and syntax with DictaBERT-joint.

One analysis per text gives, for every token: prefix segmentation, part of speech, gender /
number / person features, lemma, dependency head and relation, plus named entities. It feeds:
- number verbalization: "2" counts "טבליות" (feminine) -> שתי; "65" belongs to "גיל" -> label
- the agreement check: subject-verb and noun-adjective gender/number mismatches
- Hebrew simplicity features for evaluation

torch and transformers are an optional extra (`uv sync --extra morph`). Nothing here imports
them at module level, so the app runs without them and falls back to rule-based processing.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal, Protocol

log = logging.getLogger(__name__)

Gender = Literal["m", "f"]


@dataclass(frozen=True)
class Token:
    text: str
    start: int  # character offsets in the analyzed text
    end: int
    pos: str
    feats: dict[str, str]
    lemma: str
    dep_func: str
    head: int  # index into Analysis.tokens; -1 for a sentence root
    sentence: int
    segments: tuple[str, ...] = ()

    @property
    def gender(self) -> Gender | None:
        return {"Masc": "m", "Fem": "f"}.get(self.feats.get("Gender", ""))  # type: ignore[return-value]


@dataclass(frozen=True)
class Entity:
    text: str
    label: str
    start: int
    end: int


@dataclass(frozen=True)
class Analysis:
    text: str
    tokens: tuple[Token, ...]
    entities: tuple[Entity, ...] = ()

    def children(self, index: int) -> list[int]:
        return [i for i, t in enumerate(self.tokens) if t.head == index]

    def depth(self, index: int) -> int:
        depth, seen = 0, set()
        while self.tokens[index].head >= 0 and index not in seen:
            seen.add(index)
            index = self.tokens[index].head
            depth += 1
        return depth


class MorphAnalyzer(Protocol):
    def analyze(self, text: str) -> Analysis: ...


# --- Parsing DictaBERT output ---------------------------------------------------------------

_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")


def split_sentences(text: str) -> list[tuple[int, str]]:
    """(start offset, sentence) pairs covering the non-blank parts of text."""
    out = []
    for m in _SENTENCE.finditer(text):
        chunk = m.group(0)
        stripped = chunk.lstrip()
        if stripped.strip():
            out.append((m.start() + len(chunk) - len(stripped), stripped.rstrip()))
    return out


def analysis_from_dicta(text: str, sentences: Sequence[tuple[int, dict[str, Any]]]) -> Analysis:
    """Merge per-sentence DictaBERT 'json' outputs into one Analysis with global offsets."""
    tokens: list[Token] = []
    entities: list[Entity] = []
    for s_index, (base, out) in enumerate(sentences):
        first = len(tokens)
        for raw in out["tokens"]:
            syntax, morph = raw["syntax"], raw["morph"]
            head = syntax.get("dep_head_idx", -1)
            tokens.append(
                Token(
                    text=raw["token"],
                    start=base + raw["offsets"]["start"],
                    end=base + raw["offsets"]["end"],
                    pos=morph.get("pos", ""),
                    feats=dict(morph.get("feats") or {}),
                    lemma=raw.get("lex", raw["token"]),
                    dep_func=syntax.get("dep_func", ""),
                    head=first + head if head is not None and head >= 0 else -1,
                    sentence=s_index,
                    segments=tuple(raw.get("seg") or ()),
                )
            )
        for e in out.get("ner_entities") or []:
            entities.append(Entity(e["phrase"], e["label"], base + e["start"], base + e["end"]))
    return Analysis(text=text, tokens=tuple(tokens), entities=tuple(entities))


# --- Uses -------------------------------------------------------------------------------------

LABEL = "label"
_DIGIT = re.compile(r"\d")


def counted_genders(analysis: Analysis) -> dict[int, str]:
    """For each number written in digits: the gender of the noun it counts, or 'label' when it
    counts nothing (an age, a year, a page). Keyed by the offset of the number's first digit."""
    hints: dict[int, str] = {}
    for token in analysis.tokens:
        digit = _DIGIT.search(token.text)
        if digit is None:
            continue
        offset = token.start + digit.start()
        if token.dep_func == "nummod" and token.head >= 0:
            gender = analysis.tokens[token.head].gender
            if gender is not None:
                hints[offset] = gender
        elif token.dep_func:
            hints[offset] = LABEL
    return hints


def preceding_genders(analysis: Analysis) -> dict[int, str]:
    """For each number written in digits: the gender of the noun right before it in the same
    sentence ("בקומה ה-4": feminine, so the ordinal is הרביעית). Keyed like counted_genders."""
    hints: dict[int, str] = {}
    for i, token in enumerate(analysis.tokens):
        digit = _DIGIT.search(token.text)
        if digit is None or i == 0:
            continue
        before = analysis.tokens[i - 1]
        if before.sentence == token.sentence and before.pos == "NOUN" and before.gender:
            hints[token.start + digit.start()] = before.gender
    return hints


@dataclass
class AgreementError:
    dependent: Token
    head: Token
    relation: Literal["subject-verb", "noun-adjective"]
    features: list[str] = field(default_factory=list)

    def message(self) -> str:
        names = {"Gender": "gender", "Number": "number"}
        what = " and ".join(names[f] for f in self.features)
        a = f"'{self.dependent.text}' ({_describe(self.dependent)})"
        b = f"'{self.head.text}' ({_describe(self.head)})"
        if self.relation == "subject-verb":
            return f"Hebrew agreement: subject {a} and its predicate {b} differ in {what}."
        return f"Hebrew agreement: adjective {a} and noun {b} differ in {what}."


def _describe(token: Token) -> str:
    words = {"Masc": "masculine", "Fem": "feminine", "Sing": "singular", "Plur": "plural"}
    parts = [words.get(token.feats.get(f, ""), "") for f in ("Gender", "Number")]
    return " ".join(p for p in parts if p) or "unmarked"


def _mismatch(a: Token, b: Token) -> list[str]:
    differ = []
    for feat in ("Gender", "Number"):
        x, y = a.feats.get(feat), b.feats.get(feat)
        # "Fem,Masc" marks forms valid for both genders: never a mismatch.
        if x and y and x != y and "," not in x + y:
            differ.append(feat)
    return differ


def agreement_errors(analysis: Analysis) -> list[AgreementError]:
    errors: list[AgreementError] = []
    for i, token in enumerate(analysis.tokens):
        if token.head < 0:
            continue
        head = analysis.tokens[token.head]
        if token.dep_func in ("nsubj", "nsubj:pass") and head.pos in ("VERB", "AUX", "ADJ"):
            # Coordinated subjects ("דני ורותי הלכו") are plural as a whole: skip.
            if any(analysis.tokens[c].dep_func == "conj" for c in analysis.children(i)):
                continue
            if token.pos not in ("NOUN", "PROPN", "PRON"):
                continue
            if differ := _mismatch(token, head):
                errors.append(AgreementError(token, head, "subject-verb", differ))
        elif token.dep_func == "amod" and token.pos == "ADJ" and head.pos == "NOUN":
            # Coordinated nouns share a plural adjective ("האופי והזהות הילידיים"): skip.
            if any(analysis.tokens[c].dep_func == "conj" for c in analysis.children(token.head)):
                continue
            if differ := _mismatch(token, head):
                errors.append(AgreementError(token, head, "noun-adjective", differ))
    return errors


def simplicity_features(analysis: Analysis) -> dict[str, float]:
    """Language-specific complexity signals for Hebrew outputs (used in evaluation)."""
    words = [i for i, t in enumerate(analysis.tokens) if t.pos != "PUNCT"]
    sentences = len({analysis.tokens[i].sentence for i in words}) or 1
    depths = [analysis.depth(i) for i in words] or [0]
    lemmas = {analysis.tokens[i].lemma for i in words}
    return {
        "sentences": sentences,
        "words": len(words),
        "words_per_sentence": round(len(words) / sentences, 2),
        "mean_dependency_depth": round(sum(depths) / len(depths), 2),
        "max_dependency_depth": max(depths),
        "distinct_lemma_ratio": round(len(lemmas) / max(len(words), 1), 3),
    }


# --- The DictaBERT analyzer -------------------------------------------------------------------


class DictaBertAnalyzer:
    """Loads DictaBERT-joint lazily on first use (about 10-30 s from the local cache)."""

    MODEL = "dicta-il/dictabert-joint"

    def __init__(self, revision: str) -> None:
        self._revision = revision
        self._lock = threading.Lock()
        self._model: Any = None
        self._tokenizer: Any = None
        self.analyze = lru_cache(maxsize=512)(self._analyze)  # type: ignore[method-assign]

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
            from transformers import AutoModel, AutoTokenizer  # pyright: ignore[reportMissingImports]

            self._tokenizer = AutoTokenizer.from_pretrained(self.MODEL, revision=self._revision)
            # trust_remote_code runs Dicta's model code, pinned to the reviewed revision.
            model = AutoModel.from_pretrained(
                self.MODEL, revision=self._revision, trust_remote_code=True
            )
            model.eval()
            self._model = model

    # --- Masked-LM scoring (hebrew.homophones), with the joint model's lexeme head -----------

    def known_word(self, word: str) -> bool:
        """A whole word in DictaBERT's vocabulary (one token, not split into pieces)."""
        self.load()
        return self._known(word)

    @lru_cache(maxsize=4096)  # noqa: B019  # one analyzer per process
    def _known(self, word: str) -> bool:
        pieces = self._tokenizer.tokenize(word)
        return len(pieces) == 1 and pieces[0] != self._tokenizer.unk_token

    def word_scores(self, left: str, words: Sequence[str], right: str) -> list[float]:
        return self.word_scores_many([(left, words, right)])[0]

    def word_scores_many(
        self, items: Sequence[tuple[str, Sequence[str], str]], batch: int = 64
    ) -> list[list[float]]:
        """For each (left context, spellings, right context): per spelling, the sum over its
        word pieces of log P(piece | sentence), each piece masked in turn with the rest of the
        sentence visible (pseudo-log-likelihood). Context is cut to 40 words on each side; all
        items run in batches of `batch` sequences."""
        import torch  # pyright: ignore[reportMissingImports]

        self.load()
        tok = self._tokenizer
        seqs: list[list[int]] = []
        targets: list[tuple[int, int, int, int]] = []  # (item, spelling, position, piece id)
        for i_item, (left, words, right) in enumerate(items):
            lt = tok.tokenize(" ".join(left.split()[-40:]))
            rt = tok.tokenize(" ".join(right.split()[:40]))
            for i_word, word in enumerate(words):
                pieces = tok.tokenize(word)
                for i in range(len(pieces)):
                    masked = [*pieces[:i], tok.mask_token, *pieces[i + 1 :]]
                    ids = [tok.cls_token, *lt, *masked, *rt, tok.sep_token]
                    seqs.append(tok.convert_tokens_to_ids(ids))
                    piece = tok.convert_tokens_to_ids(pieces[i])
                    targets.append((i_item, i_word, 1 + len(lt) + i, piece))
        scores = [[0.0] * len(words) for _, words, _ in items]
        for lo in range(0, len(seqs), batch):
            chunk, tgt = seqs[lo : lo + batch], targets[lo : lo + batch]
            width = max(len(x) for x in chunk)
            ids = torch.tensor([x + [tok.pad_token_id] * (width - len(x)) for x in chunk])
            mask = torch.tensor([[1] * len(x) + [0] * (width - len(x)) for x in chunk])
            with self._lock, torch.no_grad():
                hidden = self._model.bert(input_ids=ids, attention_mask=mask).last_hidden_state
                picked = hidden[torch.arange(len(tgt)), torch.tensor([t[2] for t in tgt])]
                logp = torch.log_softmax(self._model.cls(picked), dim=-1)
            for row, (i_item, i_word, _, piece) in enumerate(tgt):
                scores[i_item][i_word] += float(logp[row, piece])
        return scores

    def _analyze(self, text: str) -> Analysis:
        self.load()
        parts = split_sentences(text)
        if not parts:
            return Analysis(text=text, tokens=())
        with self._lock:
            outputs = self._model.predict(
                [s for _, s in parts], self._tokenizer, output_style="json"
            )
        return analysis_from_dicta(
            text, [(base, out) for (base, _), out in zip(parts, outputs, strict=True)]
        )


def load_analyzer(mode: str, revision: str) -> MorphAnalyzer | None:
    """The configured analyzer, or None (rule-based fallback) when off or not installed."""
    if mode == "off":
        return None
    try:
        import torch  # noqa: F401  # pyright: ignore[reportMissingImports]
        import transformers  # noqa: F401  # pyright: ignore[reportMissingImports]
    except ImportError:
        log.warning("DictaBERT disabled: install with `uv sync --extra morph`")
        return None
    return DictaBertAnalyzer(revision)
