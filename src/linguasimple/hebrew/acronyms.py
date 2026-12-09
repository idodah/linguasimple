"""Expand common Hebrew acronyms and abbreviations into the words a speaker would say.

TTS engines often spell out acronyms letter by letter or stumble on gershayim (״) and
geresh (׳). Acronyms that are pronounced as words (צה״ל, מנכ״ל) lose the gershayim so they
are read as one word. Attached prefixes are kept: בת״א -> בתל אביב.
"""

from __future__ import annotations

import re

# Keys use ASCII " and ' ; the text is normalized to these before matching.
ACRONYMS: dict[str, str] = {
    # read as words, with the nikud of their usual pronunciation: without it a diacritizer
    # reads the letters as an ordinary word (מנכל -> "menakel" instead of "mankal").
    # Speech preparation keeps explicit nikud, so these readings reach TTS unchanged.
    'צה"ל': "צַהַל",
    'מנכ"ל': "מַנְכָּל",
    'רמטכ"ל': "רַמַטְכָּל",
    'דו"ח': "דּוּחַ",
    'תנ"ך': "תַּנַךְ",
    'מע"מ': "מַעַם",
    'ש"ס': "שַׁס",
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
    'מ"ר': "מטר רבוע",
    'סה"כ': "סך הכל",
    'אחה"צ': "אחר הצהריים",
    'לפנה"צ': "לפני הצהריים",
    'ז"א': "זאת אומרת",
    'ת"ד': "תיבת דואר",
    "מס'": "מספר",
    "וכו'": "וכולי",
    "פרופ'": "פרופסור",
    "גב'": "גברת",
    "רח'": "רחוב",
    "טל'": "טלפון",
    "עמ'": "עמוד",
    "סע'": "סעיף",
    "שד'": "שדרות",
    "חב'": "חברת",
    "וכד'": "וכדומה",
    "יח'": "יחידות",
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


_NIKUD = re.compile("[֑-ׇ]")
_VOCALIZED_TOKEN = re.compile("[א-ת֑-ׇ\"']+")


def _split_after_letters(token: str, letters: int) -> tuple[str, str]:
    """(the first `letters` letters of a vocalized token with their marks, the rest)."""
    seen = 0
    for i, ch in enumerate(token):
        if "א" <= ch <= "ת":
            if seen == letters:
                return token[:i], token[i:]
            seen += 1
    return token, ""


def _vocalized_acronym(match: re.Match[str]) -> str:
    """An acronym written with nikud (מַנְכָּ"ל): one read as a word loses only its gershayim,
    keeping the writer's nikud; an abbreviation is expanded (the prefix keeps its nikud)."""
    token = match.group()
    if not _NIKUD.search(token):
        return token
    m = _PATTERN.fullmatch(_NIKUD.sub("", token))
    if m is None:
        return token
    acronym, expansion = m.group("acr"), ACRONYMS[m.group("acr")]
    if _NIKUD.sub("", expansion) == acronym.replace('"', "").replace("'", ""):
        return token.replace('"', "").replace("'", "")
    prefix, _ = _split_after_letters(token, len(m.group("prefix")))
    return prefix + expansion


def expand_acronyms(text: str) -> str:
    text = normalize_marks(text)
    text = _PATTERN.sub(lambda m: m.group("prefix") + ACRONYMS[m.group("acr")], text)
    return _VOCALIZED_TOKEN.sub(_vocalized_acronym, text)
