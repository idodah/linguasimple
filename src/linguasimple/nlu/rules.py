"""Rule-based NLU baseline: keywords + simple text splitting, Hebrew and English.

Used as the comparison baseline for the LLM router (Day 5) and as a fallback when the LLM call
fails or returns a source text that is not actually in the message.
"""

from __future__ import annotations

import re

from linguasimple.core.types import Intent, IntentFrame, Lang

_SPLIT = re.compile(r"[:\n]")  # instruction: text   |   instruction \n text
_QUOTED = re.compile(r"[\"“”״'](.{8,}?)[\"“”״']", re.DOTALL)


def _has(message: str, *words: str) -> bool:
    lowered = message.lower()
    return any(w in lowered for w in words)


def split_instruction(message: str) -> tuple[str, str | None]:
    """'Translate into simple Hebrew: <text>' -> ('Translate into simple Hebrew', '<text>')."""
    if quoted := _QUOTED.search(message):
        return message.replace(quoted.group(0), " ").strip(), quoted.group(1).strip()
    parts = _SPLIT.split(message, maxsplit=1)
    if len(parts) == 2 and len(parts[1].strip()) > 15:
        return parts[0].strip(), parts[1].strip()
    return message.strip(), None


def target_language(instruction: str) -> Lang | None:
    if _has(instruction, "hebrew", "עברית", "לעברית"):
        return Lang.HE
    if _has(instruction, "english", "אנגלית", "לאנגלית"):
        return Lang.EN
    return None


def rule_nlu(
    message: str, has_attached_text: bool = False, has_previous: bool = False
) -> IntentFrame:
    instruction, text = split_instruction(message)
    previous = has_previous and text is None and not has_attached_text
    target = target_language(instruction)

    def frame(intent: Intent, **kwargs: object) -> IntentFrame:
        return IntentFrame(intent=intent, method="rules", target_language=target, **kwargs)  # type: ignore[arg-type]

    if _has(instruction, "slower", "slowly", "לאט", "יותר לאט"):
        return frame(Intent.CHANGE_SPEAKING_SPEED, speed_change="slower", uses_previous_output=True)
    if _has(instruction, "faster", "quicker", "מהר"):
        return frame(Intent.CHANGE_SPEAKING_SPEED, speed_change="faster", uses_previous_output=True)
    if _has(instruction, "again", "repeat", "שוב", "עוד פעם", "תחזור"):
        return frame(Intent.REPEAT_AUDIO, uses_previous_output=True)
    if previous and _has(instruction, "simpler", "easier", "פשוט יותר", "יותר פשוט", "קל יותר"):
        return frame(
            Intent.CHANGE_SIMPLIFICATION_LEVEL, level_change="simpler", uses_previous_output=True
        )
    if previous and _has(instruction, "less simple", "more detail", "פחות פשוט", "יותר מפורט"):
        return frame(
            Intent.CHANGE_SIMPLIFICATION_LEVEL,
            level_change="less_simple",
            uses_previous_output=True,
        )
    if _has(
        instruction, "another version", "different version", "regenerate", "גרסה אחרת", "נסח מחדש"
    ):
        return frame(Intent.REGENERATE_RESPONSE, uses_previous_output=True)
    if term := _term(message):  # the full message: the term may be the quoted part
        return frame(Intent.EXPLAIN_TERM, term=term)

    simple = _has(instruction, "simpl", "easy", "plain", "פשוט", "קלה להבנה", "בקלות", "להבין")
    translate = target is not None or _has(instruction, "translat", "תרגם", "תתרגם", "תרגום")
    no_translation = _has(instruction, "without translat", "בלי לתרגם", "ללא תרגום")
    if simple and (no_translation or not translate):
        intent = Intent.SIMPLIFY
    elif translate and simple:
        intent = Intent.TRANSLATE_AND_SIMPLIFY
    elif translate:
        intent = Intent.TRANSLATE
    else:
        return frame(Intent.UNKNOWN, source_text=text)
    return frame(intent, source_text=text, uses_previous_output=previous)


_EN_ASK = r"(?:what is|what's|what are|explain(?: the term)?|define)"
_HE_ASK = (
    r"(?:מה זה|מה זאת אומרת|מה פירוש|מה הפירוש של|תסביר(?: לי)? את המונח"
    r"|הסבר את המונח|מה המשמעות של)"
)
_TERM_PATTERNS = [
    re.compile(r"what (?:does|do) [\"']?(?P<t>.+?)[\"']? mean", re.I),
    re.compile(_EN_ASK + r" [\"']?(?P<t>[^?\"']+)", re.I),
    re.compile(_HE_ASK + r" [\"״']?(?P<t>[^?\"״']+)"),
]


def _term(instruction: str) -> str | None:
    for pattern in _TERM_PATTERNS:
        if m := pattern.search(instruction):
            term = m.group("t").strip(" ?.!")
            if 0 < len(term.split()) <= 4:
                return term
    return None
