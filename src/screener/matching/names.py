"""Comparison forms only. Source names are preserved verbatim in evidence."""

import re
import unicodedata
from functools import lru_cache

import jellyfish
from text_unidecode import unidecode

ARABIC = {
    "محمد": "muhammad",
    "محمّد": "muhammad",
    "احمد": "ahmad",
    "أحمد": "ahmad",
    "علي": "ali",
    "ولد": "ould",
    "بن": "bin",
    "ابن": "bin",
    "عبد": "abd",
    "الله": "allah",
    "عبدالله": "abdallah",
    "النوري": "al nouri",
    "نوري": "nouri",
    "يوسف": "yusuf",
    "موسى": "moussa",
    "الحسن": "al hassan",
    "الرحيم": "al rahim",
    "دارواني": "darwani",
    "أغ": "ag",
    "اغ": "ag",
    "تسران": "tisrane",
}
VARIANTS = {
    **dict.fromkeys(
        [
            "mohammed",
            "muhamad",
            "muhammad",
            "mohamed",
            "mohamad",
            "mohammad",
            "muhammed",
        ],
        "muhammad",
    ),
    "ibn": "bin",
    "ben": "bin",
    "wuld": "ould",
    "ould": "ould",
    "el": "al",
    "ahmed": "ahmad",
    "youssef": "yusuf",
    "yousef": "yusuf",
}
TITLES = {"mr", "mrs", "ms", "dr", "prof", "mme", "sheikh"}
SUFFIXES = {
    "limited",
    "ltd",
    "llc",
    "sarl",
    "sa",
    "co",
    "company",
    "est",
    "group",
    "inc",
    "plc",
}
PARTICLES = {"bin", "al", "ould", "ag", "abd"}
STOP = {"the", "of", "and"}


# Legal designators are meaningful only at an organisation name boundary.
def fold(value):
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(c) and c != "ـ"
    )


_ARABIC_FORMS = (
    r"شركة|الشركة|مؤسسة|المؤسسة|شركه|ذات\s+مسؤولية\s+محدودة|"
    r"ذات\s+المسؤولية\s+المحدودة|محدودة\s+المسؤولية|"
    r"(?:ال)?مساهمة(?:\s+(?:عامة|خاصة|مقفلة))?|"
    r"(?:ذ|ش)\s*[.٫]\s*م\s*[.٫]\s*م\.?"
)
_LATIN_PREFIX = (
    r"(?:al[ -]+)?(?:sharik(?:a|ah|at)|sherikat|charikat|mu['’]?assas(?:a|ah|at))"
)
_LATIN_FORMS = (
    _LATIN_PREFIX + "|" + r"joint[ -]+stock(?: company)?|limited liability company|"
    r"societe (?:anonyme|a responsabilite limitee)|"
    r"(?:al[ -])?musahama(?:h)?|"
    r"s\.a\.r\.l\.?|l\.l\.c\.?|s\.a\.?|"
    + "|".join(sorted(SUFFIXES | {"sas"}, key=len, reverse=True))
)
_LEGAL = fold(_ARABIC_FORMS) + "|" + _LATIN_FORMS
_PREFIX = re.compile(r"^(?:" + fold(_ARABIC_FORMS) + "|" + _LATIN_PREFIX + r")(?!\w)")
_SUFFIX = re.compile(r"(?<!\w)(?:" + _LEGAL + r")$")
_EDGE = " .,،-–()"


def business_core(value):
    while value:
        reduced = _SUFFIX.sub("", _PREFIX.sub("", value.strip(_EDGE))).strip(_EDGE)
        if reduced == value:
            break
        value = reduced
    return value


PERSON_VARIANTS = {
    "mohd": "muhammad",
    "mhd": "muhammad",
    "jallow": "diallo",
    "djalo": "diallo",
    "kulibali": "coulibaly",
    "koulibaly": "coulibaly",
    "kamara": "camara",
    "diara": "diarra",
}


@lru_cache(maxsize=24000)
def form(name, kind):
    folded = fold(name)
    if kind == "Organization":
        folded = business_core(folded)
    folded = re.sub(r"[\u0621-\u064a]+", lambda m: ARABIC.get(m[0], m[0]), folded)
    latin = unidecode(folded).casefold()
    latin = re.sub(
        r"\b(?:s\.a\.r\.l|l\.l\.c|s\.a)\b", lambda m: m[0].replace(".", ""), latin
    )
    latin = re.sub(r"\babd(?:ul|el|al)(?=\b|lah)", "abd al ", latin)
    words = [VARIANTS.get(t, t) for t in re.findall("[a-z0-9]+", latin)]
    if kind == "Organization":
        while len(words) > 1 and words[-1] in SUFFIXES:
            words.pop()
        meaningful = [w for w in words if w not in STOP]
        words = meaningful or words
    if kind == "Person":
        words = [PERSON_VARIANTS.get(w, w) for w in words]
        while len(words) > 1 and words[0] in TITLES:
            words.pop(0)
    return " ".join(words)


@lru_cache(maxsize=24000)
def phonetics(name):
    return " ".join(
        sorted(
            filter(
                None,
                (jellyfish.metaphone(t) for t in name.split() if t not in PARTICLES),
            )
        )
    )


def identifier_key(kind, value):
    symbols = unicodedata.normalize("NFKC", value).upper()
    text = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c
        for c in symbols
        if c.isalnum()
    )
    return text.removeprefix("IMO") if kind == "imo" else text
