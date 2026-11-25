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
TITLES = {"mr", "mrs", "ms", "dr", "prof", "mme", "m", "sheikh"}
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


@lru_cache(maxsize=24000)
def form(name, kind):
    folded = "".join(
        c
        for c in unicodedata.normalize("NFKD", name.casefold())
        if not unicodedata.combining(c) and c != "ـ"
    )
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
