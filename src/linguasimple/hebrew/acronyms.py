"""Expand common Hebrew acronyms and abbreviations into the words a speaker would say.

TTS engines often spell out acronyms letter by letter or stumble on gershayim (״) and
geresh (׳). Acronyms that are pronounced as words (צה״ל, מנכ״ל) lose the gershayim so they
are read as one word. Attached prefixes are kept: בת״א -> בתל אביב.
"""

from __future__ import annotations

import re

# Keys use ASCII " and ' ; the text is normalized to these before matching.
ACRONYMS: dict[str, str] = {
    # read as words
    'צה"ל': "צהל",
    'מנכ"ל': "מנכל",
    'רמטכ"ל': "רמטכל",
    'דו"ח': "דוח",
    'תנ"ך': "תנך",
    'מע"מ': "מעמ",
    'ש"ס': "שס",
    # expanded
    'ת"א': "תל אביב",
    'ד"ר': "דוקטור",
    'עו"ד': "עורך דין",
    'רו"ח': "רואה חשבון",
    'בע"מ': "בערבון מוגבל",
    'ארה"ב': "ארצות הברית",
    'בי"ס': "בית ספר",
    'ביה"ס': "בית הספר",
    'ביה"ח': "בית החולים",
    'בי"ח': "בית חולים",
    'קופ"ח': "קופת חולים",
    'ח"כ': "חבר כנסת",
    'יו"ר': "יושב ראש",
    'ע"י': "על ידי",
    'ע"פ': "על פי",
    'אח"כ': "אחר כך",
    'בד"כ': "בדרך כלל",
    'חו"ל': "חוץ לארץ",
    'ת"ז': "תעודת זהות",
    'כנ"ל': "כנזכר לעיל",
    'לפנה"ס': "לפני הספירה",
    'לסה"נ': "לספירת הנוצרים",
    'ש"ח': "שקלים",
    'ק"ג': "קילוגרם",
    'מ"ג': "מיליגרם",
    'מ"ל': "מיליליטר",
    'ס"מ': "סנטימטר",
    'ק"מ': "קילומטר",
    'קמ"ש': "קילומטר לשעה",
    "מס'": "מספר",
    "וכו'": "וכולי",
    "פרופ'": "פרופסור",
    "גב'": "גברת",
    "רח'": "רחוב",
    "טל'": "טלפון",
}

_HEB = "א-ת"
_PATTERN = re.compile(
    rf"(?<![{_HEB}])(?P<prefix>[ובכלמהש]{{0,3}})(?P<acr>"
    + "|".join(re.escape(k) for k in sorted(ACRONYMS, key=len, reverse=True))
    + rf")(?![{_HEB}])"
)


def normalize_marks(text: str) -> str:
    """Hebrew gershayim/geresh and typographic quotes -> ASCII " and '."""
    return text.translate(str.maketrans({"״": '"', "׳": "'", "”": '"', "“": '"', "’": "'"}))


def expand_acronyms(text: str) -> str:
    text = normalize_marks(text)
    return _PATTERN.sub(lambda m: m.group("prefix") + ACRONYMS[m.group("acr")], text)
