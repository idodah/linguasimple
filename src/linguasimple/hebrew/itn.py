"""Inverse text normalization (ITN) for Hebrew transcripts: spoken number words -> written form.

Speech recognizers write what they hear, so a transcript may say "מאה עשרים ושניים שקל",
"בשבע וחצי" or "שלושה באפריל" where a written text has "122 ₪", "ב-7:30" and "3 באפריל". This is
the reverse of the speech normalization in hebrew/numbers.py, and it follows Hebrew writing
style rather than turning every number into digits:

- 0-10 stay words ("שני ילדים", "פעם אחת", "אחד הדברים"), as in edited Hebrew text, unless
  the context is numeric: a percent, money, a clock time, a date, a decimal, a range with a
  larger number, or a digit sequence (phone numbers).
- 11 and above become digits, with a prefix joined by a hyphen (בשלושים -> ב-30,
  "המאה העשרים" -> "המאה ה-20"). מאה, אלף and מיליון alone stay words (המאה = the century,
  "אלף תודות").
- Gender and construct forms are all read: שלוש / שלושה / שלושת, שתיים / שניים / שתי / שני,
  "שתים עשרה" / "שנים עשר".

Output formats: 2026 (no separator below 10,000), 25,000, "3 מיליון", 20%, "122 ₪",
"7.90 ₪", ב-7:30, "3 באפריל", 2.5, 054-1234567.
"""

from __future__ import annotations

import dataclasses
import itertools
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from linguasimple.core.types import Lang

if TYPE_CHECKING:
    from linguasimple.providers.asr import Transcript

log = logging.getLogger(__name__)

_UNITS = {
    "אפס": 0,
    "אחד": 1, "אחת": 1,
    "שתיים": 2, "שניים": 2, "שתי": 2, "שני": 2,
    "שלוש": 3, "שלושה": 3, "שלושת": 3,
    "ארבע": 4, "ארבעה": 4, "ארבעת": 4,
    "חמש": 5, "חמישה": 5, "חמשת": 5,
    "שש": 6, "שישה": 6, "ששת": 6,
    "שבע": 7, "שבעה": 7, "שבעת": 7,
    "שמונה": 8, "שמונת": 8,
    "תשע": 9, "תשעה": 9, "תשעת": 9,
}  # fmt: skip
_TEEN_TWO = {"שתים": 2, "שנים": 2}  # only before עשרה / עשר: "שתים עשרה", "שנים עשר"
_TEN = {"עשר": 10, "עשרה": 10, "עשרת": 10}
_TENS = {"עשרים": 20, "שלושים": 30, "ארבעים": 40, "חמישים": 50, "שישים": 60, "שבעים": 70,
         "שמונים": 80, "תשעים": 90}  # fmt: skip
_HUNDREDS = {"מאה": 100, "מאתיים": 200}
_SCALES = {"מיליון": 10**6, "מליון": 10**6, "מיליארד": 10**9}
_STANDALONE_WORDS = {"מאה", "אלף", "מיליון", "מליון", "מיליארד", "אפס"}  # kept as words alone
_NUMBER_WORDS = (
    set(_UNITS) | set(_TEN) | set(_TENS) | set(_HUNDREDS) | set(_SCALES)
    | {"מאות", "אלף", "אלפיים", "אלפים", "נקודה"}
)  # fmt: skip

_PREFIXES = re.compile("^(?:ו?(?:כש|מש|לכש|ש|ה|ב|ל|מ|כ)?ה?|ו)$")
_MONTHS = {"ינואר", "פברואר", "מרץ", "מרס", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר",
           "אוקטובר", "נובמבר", "דצמבר", "תשרי", "חשוון", "חשון", "כסלו", "טבת", "שבט", "אדר",
           "ניסן", "אייר", "סיוון", "סיון", "תמוז", "אב", "אלול"}  # fmt: skip
_PERCENT = {"אחוז", "אחוזים"}
_SHEKEL = {"שקל", "שקלים", 'ש"ח', "ש״ח"}
_CURRENCY = {"דולר", "דולרים", "יורו", "אירו", "סנט"}
_AGOROT = {"אגורות", "אגורה", "אג'"}
_DAY_PARTS = {"בבוקר", "בערב", "בלילה", "בצהריים", "בצהרים", 'אחה"צ', "אחר"}
_CLOCK_CUES = {"בשעה", "שעה", "השעה", "עד", "מ", "משעה", "לשעה"}
_HALF = {"וחצי": 30, "ורבע": 15}
_RANGE_WORDS = {"עד", "או", "-", "–"}

_MEASURES = {"מטר", "מטרים", "קילומטר", "קילומטרים", 'ק"מ', "סנטימטר", "סנטימטרים", 'ס"מ',
             'מ"מ', "מילימטר", "קילו", "קילוגרם", 'ק"ג', "גרם", "ליטר", "ליטרים", 'מ"ל',
             "אינץ'", "אינצ'ים", "מעלות", "מגה", "ג'יגה", "קמ\"ש", 'מ"ר', "דונם"}  # fmt: skip
_HOURS = {"אחת": 1, "שתיים": 2, "שלוש": 3, "ארבע": 4, "חמש": 5, "שש": 6, "שבע": 7, "שמונה": 8,
          "תשע": 9, "עשר": 10, "אחת עשרה": 11, "שתים עשרה": 12}  # fmt: skip
_TO_MINUTES = {"רבע": 15, "עשרה": 10, "עשר": 10, "עשרים": 20, "חמישה": 5, "חמש": 5}
_MINUTES_TO = re.compile(
    "(?<![א-ת])(?P<p>ו?(?:ב|עד|מ)?)(?P<m>רבע|עשרים|עשרה|עשר|חמישה|חמש) ל(?P<h>"
    + "|".join(sorted(_HOURS, key=len, reverse=True))
    + ")(?![א-ת])"
)
_TOKEN = re.compile(r"[א-ת][א-ת\"״׳'-]*[א-ת]|[א-ת]|[-–]|\S")


@dataclass
class _Tok:
    text: str
    start: int
    end: int
    prefix: str = ""
    stem: str = ""


@dataclass
class _Span:
    first: int  # token indexes, end exclusive
    last: int
    value: float
    prefix: str  # of the first token
    digits: str = ""  # written form of the number (no prefix or unit)
    convert: bool = False
    suffix: str = ""  # appended after the digits (%, ₪, ...)
    end: int = 0  # token index after any unit word consumed
    sequence: bool = False  # part of a digit sequence


def _split(word: str) -> tuple[str, str] | None:
    """(prefix, number word) of a token, preferring the whole word (שמונה, not ש+מונה)."""
    if word in _NUMBER_WORDS or word in _TEEN_TWO:
        return "", word
    for i in range(1, min(4, len(word) - 1)):
        prefix, stem = word[:i], word[i:]
        if _PREFIXES.match(prefix) and (stem in _NUMBER_WORDS or stem in _TEEN_TWO):
            return prefix, stem
    return None


def _tokens(text: str) -> list[_Tok]:
    out = []
    for m in _TOKEN.finditer(text):
        tok = _Tok(m.group(), m.start(), m.end())
        tok.prefix, tok.stem = _split(m.group()) or ("", "")
        out.append(tok)
    return out


def _joined(tokens: list[_Tok], text: str, a: int, b: int) -> bool:
    """Tokens a and b are adjacent words (only whitespace between them)."""
    return b < len(tokens) and not text[tokens[a].end : tokens[b].start].strip()


class _Parser:
    def __init__(self, tokens: list[_Tok], text: str) -> None:
        self.t = tokens
        self.text = text

    def stem(self, i: int, *, first: bool = False) -> str | None:
        """The number word at token i, if its prefix is allowed (inside a number: only ו)."""
        if i >= len(self.t) or not self.t[i].stem:
            return None
        if not first and self.t[i].prefix not in ("", "ו"):
            return None
        return self.t[i].stem

    def next_stem(self, i: int, *, with_vav: bool | None = None) -> str | None:
        if not _joined(self.t, self.text, i - 1, i):
            return None
        s = self.stem(i)
        if s is None or (with_vav is not None and (self.t[i].prefix == "ו") != with_vav):
            return None
        return s

    def group(self, i: int, *, first: bool) -> tuple[int, int]:
        """A number below 1000 starting at token i: (value, next index); value 0 if none."""
        value, j, stage = 0, i, 0  # stage: 1 after hundreds, 2 after tens, 3 after units
        s = self.stem(j, first=first) if first else self.next_stem(j)
        if s is None:
            return 0, i
        nxt = self.next_stem(j + 1, with_vav=False) if j + 1 < len(self.t) else None
        if s in _UNITS and 3 <= _UNITS[s] <= 9 and nxt == "מאות":
            value, j, stage = _UNITS[s] * 100, j + 2, 1
        elif s in _HUNDREDS:
            value, j, stage = _HUNDREDS[s], j + 1, 1
        s = self.stem(j, first=first and j == i) if j == i else self.next_stem(j)
        if s is not None and stage < 2:
            nxt = self.next_stem(j + 1, with_vav=False) if j + 1 < len(self.t) else None
            unit = _UNITS.get(s, _TEEN_TWO.get(s))
            if s in _TENS:
                value, j, stage = value + _TENS[s], j + 1, 2
            elif unit and nxt in ("עשר", "עשרה") and s not in ("שני", "שתי"):
                value, j, stage = value + 10 + unit, j + 2, 3
            elif s in _TEN and s != "עשרת":
                value, j, stage = value + 10, j + 1, 3
        s = self.stem(j, first=first and j == i) if j == i else self.next_stem(j)
        # after tens a unit needs ו (עשרים ושלוש); "עשרים שלושים" are two numbers
        unit_ok = s is not None and stage < 3 and s in _UNITS and s != "אפס"
        if unit_ok and s is not None and (stage != 2 or self.t[j].prefix == "ו"):
            value, j = value + _UNITS[s], j + 1
        if j == i and (s := self.stem(i, first=first) if first else None) == "אפס":
            return 0, i + 1
        return value, j

    def number(self, i: int) -> tuple[float, int] | None:
        """The whole number starting at token i: (value, next index)."""
        if i >= len(self.t) or not self.t[i].stem:
            return None
        total, j = 0, i
        g, j = self.group(i, first=True)
        start_stem = self.t[i].stem
        if j == i:
            if start_stem == "אלפיים":
                total, j = 2000, i + 1
            elif start_stem == "אלף":
                total, j = 1000, i + 1
            elif start_stem in _SCALES:
                total, j = _SCALES[start_stem], i + 1
            else:
                return None
            g = 0
        elif start_stem == "אפס" and j == i + 1:
            return 0, j
        last_scale = 10**12
        while j < len(self.t):
            s = self.next_stem(j)
            if s in _SCALES and _SCALES[s] < last_scale and g:
                total, g, j, last_scale = total + g * _SCALES[s], 0, j + 1, _SCALES[s]
            elif last_scale > 1000 and ((s == "אלף" and g) or (s == "אלפים" and 3 <= g <= 10)):
                total, g, j, last_scale = total + g * 1000, 0, j + 1, 1000
            elif s == "אלפיים" and last_scale > 1000 and not g:
                total, j, last_scale = total + 2000, j + 1, 1000
            elif not g and total and (more := self.group(j, first=False))[1] > j:
                g, j = more
            else:
                break
        return total + g, j


def _fmt(value: float) -> str:
    if value != int(value):
        return f"{value:g}"
    n = int(value)
    for size, word in ((10**9, "מיליארד"), (10**6, "מיליון")):
        if n >= size and n % (size // 10) == 0:
            return f"{n / size:g} {word}"
    return f"{n:,}" if n >= 10_000 else str(n)


def _word(tokens: list[_Tok], i: int) -> str:
    return tokens[i].text if 0 <= i < len(tokens) else ""


Style = Literal["hebrew", "digits"]


def inverse_normalize(text: str, style: Style = "hebrew") -> str:
    """Hebrew number words in `text` written as numbers (see the module docstring).
    style "digits" writes every number as digits, 0-10 and מאה/אלף alone too (a baseline)."""
    return inverse_normalize_with_changes(text, style)[0]


def _minutes_to(text: str, changes: list[dict[str, str]]) -> str:
    """ "ברבע לשמונה" -> "ב-7:45", "בעשרה לתשע" -> "ב-8:50" (minutes before the hour)."""

    def repl(m: re.Match[str]) -> str:
        prefix, minutes = m.group("p"), _TO_MINUTES[m.group("m")]
        if minutes != 15 and "ב" not in prefix:
            return m.group()  # "עשרים לשמונה" without ב: not clearly a time
        hour = _HOURS[m.group("h")] - 1 or 12
        new = f"{prefix}-" * bool(prefix) + f"{hour}:{60 - minutes:02d}"
        changes.append({"heard": m.group(), "written": new})
        return new

    return _MINUTES_TO.sub(repl, text)


_BIDI = re.compile("[‎‏‪-‮⁦-⁩]")  # direction marks
_DIGIT_FRACTION = re.compile(
    r"(?P<before>(?:^|\s)(?P<cue>בשעה\s+|[ובלמה]{1,2}-)?)(?P<n>\d{1,2})\s+(?P<f>וחצי|ורבע)"
    r"(?=(?P<after>\s+[^\s.,!?]+)?)"
)


def _digit_fractions(text: str, changes: list[dict[str, str]]) -> str:
    """Recognizers that write digits may leave the fraction as a word: "בשעה 10 ורבע" ->
    "בשעה 10:15" (a time), "3 וחצי מיליון" -> "3.5 מיליון" (a quantity)."""

    def repl(m: re.Match[str]) -> str:
        n, half = int(m.group("n")), m.group("f") == "וחצי"
        after = (m.group("after") or "").strip()
        if after in (*_SCALES, *_PERCENT):
            new = f"{n + (0.5 if half else 0.25):g}"
        elif (m.group("cue") or after in _DAY_PARTS) and 0 < n <= 24:
            new = f"{n}:{30 if half else 15:02d}"
        else:
            return m.group()
        changes.append({"heard": f"{n} {m.group('f')}", "written": new})
        return f"{m.group('before')}{new}"

    return _DIGIT_FRACTION.sub(repl, text)


def inverse_normalize_with_changes(
    text: str, style: Style = "hebrew"
) -> tuple[str, list[dict[str, str]]]:
    changes: list[dict[str, str]] = []
    text = _BIDI.sub("", text)
    text = _digit_fractions(_minutes_to(text, changes), changes)
    tokens = _tokens(text)
    parser = _Parser(tokens, text)
    spans: list[_Span] = []
    i = 0
    while i < len(tokens):
        found = parser.number(i) if tokens[i].stem else None
        if found is None:
            i += 1
            continue
        value, j = found
        span = _Span(i, j, value, tokens[i].prefix, end=j)
        _decide(span, tokens, parser, text)
        span.convert = span.convert or style == "digits"
        spans.append(span)
        i = max(j, span.end)  # minutes, agorot, a decimal part belong to this number

    _sequences(spans, tokens, text)
    _ranges(spans, tokens, text)

    out, pos = [], 0
    for span in spans:
        if not span.convert:
            continue
        start, end = tokens[span.first].start, tokens[span.end - 1].end
        written = span.digits or _fmt(span.value)
        prefix = f"{span.prefix}-" if span.prefix else ""
        new = f"{prefix}{written}{span.suffix}"
        changes.append({"heard": text[start:end], "written": new})
        out += [text[pos:start], new]
        pos = end
    out.append(text[pos:])
    return "".join(out), changes


def _decide(span: _Span, tokens: list[_Tok], parser: _Parser, text: str) -> None:
    """Whether and how to write one number, from its value and the words around it."""
    j = span.last
    nxt = _word(tokens, j) if _joined(tokens, text, j - 1, j) else ""
    prev = _word(tokens, span.first - 1)
    single = span.last - span.first == 1
    value = span.value
    # decimal: "שתיים נקודה חמש" -> 2.5
    if nxt == "נקודה" and (frac := parser.number(j + 1)) is not None:
        frac_value, k = frac
        stems = [tokens[m].stem for m in range(j + 1, k)]
        if all(stem in _UNITS for stem in stems):  # "נקודה שתיים חמש" -> .25
            fraction = "".join(str(_UNITS[stem]) for stem in stems)
        else:
            fraction = str(int(frac_value))
        span.digits, span.end, span.convert = f"{_fmt(value)}.{fraction}", k, True
        j, span.last = k, k
        nxt = _word(tokens, j) if _joined(tokens, text, j - 1, j) else ""
    # clock time
    is_clock_cue = prev in _CLOCK_CUES or "ב" in span.prefix or span.prefix in ("מ", "עד", "ל")
    minutes = None
    after = j
    if nxt in _HALF:
        minutes, after = _HALF[nxt], j + 1
    elif nxt.startswith("ו") and (m := parser.number(j)) is not None and tokens[j].prefix == "ו":
        if 1 <= m[0] <= 59 and _word(tokens, m[1]) == "דקות":
            minutes, after = int(m[0]), m[1] + 1
        elif 5 <= m[0] <= 55 and m[0] % 5 == 0 and is_clock_cue and value <= 12:
            minutes, after = int(m[0]), m[1]
    day_part = _word(tokens, after) in _DAY_PARTS
    if minutes == 30 and _word(tokens, after) in (*_SCALES, *_PERCENT):
        # "X וחצי מיליון/אחוז" is a quantity, not a time, whatever the prefix
        value += 0.5
        span.value, span.end, j = value, after, after
        nxt = _word(tokens, j)
    elif 0 < value <= 24 and value == int(value) and not span.digits:
        if minutes is not None and (is_clock_cue or day_part or prev in _CLOCK_CUES):
            span.digits, span.end, span.convert = f"{int(value)}:{minutes:02d}", after, True
            return
        if minutes == 30 and value > 10:  # "עשרים וחצי" (not a time): 20.5
            span.digits, span.end, span.convert = f"{_fmt(value + 0.5)}", after, True
            return
        if prev in ("בשעה", "השעה", "שעה") or (day_part and "ב" in span.prefix):
            span.convert = True
            return
    if nxt in _SCALES and span.value < 1000:  # "3.5 מיליון"
        span.digits = f"{_fmt(value)} {nxt}"
        span.end, j = j + 1, j + 1
        nxt = _word(tokens, j) if _joined(tokens, text, j - 1, j) else ""
        span.convert = True
    if nxt in _PERCENT:
        span.suffix, span.end, span.convert = "%", j + 1, True
        return
    if nxt in _SHEKEL:
        k = j + 1
        if (
            (ag := parser.number(k)) is not None
            and tokens[k].prefix == "ו"
            and _word(tokens, ag[1]) in _AGOROT
        ):
            span.digits = f"{_fmt(value)}.{int(ag[0]):02d}"
            k = ag[1] + 1
        span.suffix, span.end, span.convert = " ₪", k, True
        return
    if nxt in _CURRENCY or nxt in _MEASURES:
        span.convert = True
        return
    if 1 <= value <= 31 and nxt[:1] == "ב" and nxt[1:] in _MONTHS:
        span.convert = True
        return
    if span.digits:
        return
    stem = tokens[span.first].stem
    if value >= 11 and not (single and stem in _STANDALONE_WORDS):
        span.convert = True


def _sequences(spans: list[_Span], tokens: list[_Tok], text: str) -> None:
    """Runs of digits read one by one (phone numbers, codes) are written as one number."""
    run: list[_Span] = []

    def flush() -> None:
        if not run:
            return
        starts_zero = tokens[run[0].first].stem == "אפס"
        if (len(run) >= 3 and starts_zero) or len(run) >= 5:
            digits = "".join(str(int(s.value)) for s in run)
            if len(digits) == 10 and digits.startswith("05"):
                digits = f"{digits[:3]}-{digits[3:]}"
            elif len(digits) == 9 and digits.startswith("0"):
                digits = f"{digits[:2]}-{digits[2:]}"
            head = run[0]
            head.digits, head.end, head.convert, head.sequence = digits, run[-1].end, True, True
            for s in run[1:]:
                s.convert, s.sequence = False, True
        run.clear()

    for span in spans:
        joined = bool(run) and not text[
            tokens[run[-1].end - 1].end : tokens[span.first].start
        ].strip(" ,-")
        simple = span.value == int(span.value) and span.value < 100 and not span.suffix
        simple = simple and not span.digits and (not run or not span.prefix)
        if simple and (not run or joined):
            run.append(span)
        else:
            flush()
            if simple:
                run.append(span)
    flush()


def _ranges(spans: list[_Span], tokens: list[_Tok], text: str) -> None:
    """ "בין חמישה לעשרים" -> "בין 5 ל-20": both ends of a range in the same form."""
    for a, b in itertools.pairwise(spans):
        if a.sequence or b.sequence:
            continue
        gap = text[tokens[a.end - 1].end : tokens[b.first].start].split()
        linked = (not gap and b.prefix in ("ל", "ו", "עד")) or (gap and gap[0] in _RANGE_WORDS)
        if linked and a.convert != b.convert and not a.digits and not b.digits:
            a.convert = b.convert = True


def itn_transcript(transcript: Transcript) -> Transcript:
    """A Hebrew transcript with number words written as numbers; the recognizer's text stays
    in `heard`. Other transcripts, and failures, pass through unchanged."""
    if not transcript.text.strip() or transcript.language not in (Lang.HE, None):
        return transcript
    if transcript.language is None and not re.search("[א-ת]", transcript.text):
        return transcript
    try:
        text, changes = inverse_normalize_with_changes(transcript.text)
    except Exception:  # never lose a transcript to the post-processing
        log.exception("inverse text normalization failed; keeping the transcript")
        return transcript
    if not changes:
        return transcript
    log.info("itn: %s", changes)
    return dataclasses.replace(
        transcript,
        text=text,
        heard=transcript.heard or transcript.text,
        numbers=tuple(changes),
    )
