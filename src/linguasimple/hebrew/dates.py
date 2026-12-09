"""Hebrew dates and times for TTS.

- 31/03/2027, 31.3.27      -> שלושים ואחד במרץ אלפיים עשרים ושבע
- 31 במרץ (2027)           -> שלושים ואחד במרץ (the year is read by the number verbalizer)
- 2027-03-31               -> שלושים ואחד במרץ אלפיים עשרים ושבע
- 10:30, 14:15, 08:00      -> עשר וחצי, ארבע עשרה ורבע, שמונה
- 8:00-12:00               -> שמונה עד שתים עשרה
- יום א', בימים א'-ה'      -> יום ראשון, בימים ראשון עד חמישי

Day of month is masculine ("אחד במאי"); years and clock hours use the feminine counting form.
Runs before number verbalization, which leaves anything with "/" or ":" alone.
"""

from __future__ import annotations

import re

from linguasimple.hebrew.numbers import cardinal

MONTHS = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר",
          "אוקטובר", "נובמבר", "דצמבר"]  # fmt: skip

_PREFIX = r"(?<![\w\d])(?P<prefix>[ובכלמהש]{1,3})?(?:[-־])?"
_NUMERIC_DATE = re.compile(
    _PREFIX + r"(?P<d>\d{1,2})[./](?P<m>\d{1,2})[./](?P<y>\d{4}|\d{2})(?!\d)"
)
# Speech transcribers sometimes write dates with spaces ("12 01 2027"). Only accepted with a
# 4-digit year, so ordinary number sequences are not mistaken for dates.
_SPACED_DATE = re.compile(_PREFIX + r"(?P<d>\d{1,2}) (?P<m>\d{1,2}) (?P<y>(?:19|20)\d{2})(?!\d)")
_ISO_DATE = re.compile(_PREFIX + r"(?P<y>(?:19|20)\d{2})-(?P<m>\d{2})-(?P<d>\d{2})(?!\d)")
_TIME_RANGE = re.compile(
    _PREFIX + r"(?P<h>\d{1,2}):(?P<min>\d{2})\s?[-–]\s?(?P<h2>\d{1,2}):(?P<min2>\d{2})(?![\d:])"
)
WEEKDAYS = {"א": "ראשון", "ב": "שני", "ג": "שלישי", "ד": "רביעי", "ה": "חמישי", "ו": "שישי"}
# "יום א'", "ביום ו'", "ימים א'-ה'", "בימים ב' עד ד'" (geresh or apostrophe).
_WEEKDAY = re.compile(
    r"(?<![א-ת])(?P<lead>[ובלמה]{0,2}(?:יום|ימים|ימי))\s+(?P<a>[א-ו])['׳]"
    r"(?:\s?(?P<sep>[-–]|עד)\s?(?P<b>[א-ו])['׳])?"
)
_WORD_DATE = re.compile(_PREFIX + r"(?P<d>\d{1,2})\s+(?P<month>ב(?:" + "|".join(MONTHS) + "))")
_TIME = re.compile(_PREFIX + r"(?P<h>\d{1,2}):(?P<min>\d{2})(?![\d:])")


def _day(d: int) -> str:
    return cardinal(d, "m")


def _year(y: str) -> str:
    year = int(y)
    if len(y) == 2:
        year += 2000 if year < 50 else 1900
    return cardinal(year, "f")


def time_words(hour: int, minute: int) -> str:
    h = "חצות" if hour == 0 else cardinal(hour, "f")
    if minute == 0:
        return h
    if minute == 15:
        return f"{h} ורבע"
    if minute == 30:
        return f"{h} וחצי"
    if minute <= 20:
        return f"{h} ו{cardinal(minute, 'f')}"  # עשר וחמש, עשר ועשרים
    return f"{h} {cardinal(minute, 'f')}"  # תשע ארבעים, שבע ארבעים וחמש


def _numeric_date(m: re.Match[str]) -> str:
    d, month = int(m.group("d")), int(m.group("m"))
    if not (1 <= d <= 31 and 1 <= month <= 12):
        return m.group(0)
    prefix = m.group("prefix") or ""
    return f"{prefix}{_day(d)} ב{MONTHS[month - 1]} {_year(m.group('y'))}"


def _word_date(m: re.Match[str]) -> str:
    d = int(m.group("d"))
    if not 1 <= d <= 31:
        return m.group(0)
    return f"{m.group('prefix') or ''}{_day(d)} {m.group('month')}"


def _time_range(m: re.Match[str]) -> str:
    h, mi, h2, mi2 = (int(m.group(k)) for k in ("h", "min", "h2", "min2"))
    if h > 23 or h2 > 23 or mi > 59 or mi2 > 59:
        return m.group(0)
    return f"{m.group('prefix') or ''}{time_words(h, mi)} עד {time_words(h2, mi2)}"


def _weekday(m: re.Match[str]) -> str:
    spoken = f"{m.group('lead')} {WEEKDAYS[m.group('a')]}"
    if m.group("b"):
        spoken += f" עד {WEEKDAYS[m.group('b')]}"
    return spoken


def _time(m: re.Match[str]) -> str:
    hour, minute = int(m.group("h")), int(m.group("min"))
    if hour > 23 or minute > 59:
        return m.group(0)
    return f"{m.group('prefix') or ''}{time_words(hour, minute)}"


def verbalize_dates_and_times(text: str) -> str:
    text = _WEEKDAY.sub(_weekday, text)
    text = _ISO_DATE.sub(_numeric_date, text)
    text = _NUMERIC_DATE.sub(_numeric_date, text)
    text = _SPACED_DATE.sub(_numeric_date, text)
    text = _WORD_DATE.sub(_word_date, text)
    text = _TIME_RANGE.sub(_time_range, text)
    return _TIME.sub(_time, text)
