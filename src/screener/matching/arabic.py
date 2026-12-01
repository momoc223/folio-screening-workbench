"""An additional, deliberately lossy comparison lane for cross-script people."""
import re
from functools import lru_cache
from .names import fold, VARIANTS

SCRIPT = re.compile(r"[\u0621-\u064a]")
LETTERS = {"ب":"b","ت":"t","ث":"th","ج":"j","ح":"h","خ":"kh","د":"d","ذ":"dh",
           "ر":"r","ز":"z","س":"s","ش":"sh","ص":"s","ض":"d","ط":"t","ظ":"z",
           "غ":"gh","ف":"f","ق":"q","ك":"k","ل":"l","م":"m","ن":"n","ه":"h",
           "و":"w","ي":"y"}
MARKERS = {"ولد":"ould","بن":"bin","ابن":"bin","بنت":"bint","اغ":"ag",
           "wuld":"ould","ould":"ould","ibn":"bin","bin":"bin","ben":"bin","bint":"bint","ag":"ag"}


@lru_cache(maxsize=24000)
def signature(name):
    raw = fold(name)
    raw = re.sub(r"\babd(?:el|ul|al)[ -]*", "abd ", raw)
    raw = raw.replace("عبدال", "عبد ال")
    parts = []
    for word in re.findall(r"[a-z]+|[\u0621-\u064a]+", raw):
        if word in MARKERS:
            parts.append(MARKERS[word])
            continue
        if SCRIPT.search(word):
            word = "".join(LETTERS.get(c, "") for c in word.removeprefix("ال"))
        elif word in {"al","el"}:
            continue
        else:
            word = VARIANTS.get(word, word)
            word = word.replace("ch","sh").replace("dj","j").replace("ph","f")
        word = re.sub(r"[aeiouyw]", "", word).replace("q","k")
        word = re.sub(r"(.)\1+", r"\1", word)
        if word:
            parts.append(word)
    return tuple(sorted(parts))


def cross_script_agreement(name, alias):
    if bool(SCRIPT.search(name)) == bool(SCRIPT.search(alias)):
        return None
    a, b = signature(name), signature(alias)
    informative = [w for w in a if w not in MARKERS.values()]
    if a == b and len(informative) >= 2 and sum(map(len, informative)) >= 4:
        return "Cross-script consonants agree (" + " · ".join(a) + "; floor 88)"
    return None
