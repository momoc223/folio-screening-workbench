"""Token-level evidence for personal names and anchored abbreviations."""

from collections import Counter
from math import log

from rapidfuzz.distance import DamerauLevenshtein

from .names import PARTICLES

LINEAGE = {"ould", "ag", "bin"}
# Conservative priors for the configured regional variants. A list snapshot can
# be too small to provide a reliable frequency estimate for a common name.
COMMON = {
    "muhammad",
    "camara",
    "coulibaly",
    "diallo",
    "diarra",
    "keita",
    "traore",
    "toure",
}


def initials_agree(left, right):
    """Match one initial to one token, with at least one unabbreviated anchor."""
    if len(left) != len(right) or len(left) < 2:
        return False
    a, b = Counter(left), Counter(right)
    shared = a & b
    if not any(len(t) >= 3 and t not in PARTICLES for t in shared):
        return False
    a, b = list((a - shared).elements()), list((b - shared).elements())
    if not a:
        return False
    # Full tokens cannot match other full tokens; consume their corresponding
    # initial on the opposite side first. 'Abd.' may also prefix a longer name.
    for side, opposite in ((a, b), (b, a)):
        for word in list(side):
            if len(word) <= 1 or word == "abd":
                continue
            short = "abd" if word.startswith("abd") and "abd" in opposite else word[0]
            if short not in opposite:
                return False
            opposite.remove(short)
            side.remove(word)
    return sorted(w[0] for w in a) == sorted(w[0] for w in b)


def rarity(token, counts, total):
    weight = log((total + 2) / (counts.get(token, 0) + 1)) / log(total + 2)
    return min(weight, 0.25) if token in COMMON else weight


def distinctive_evidence(left, right, score, counts, total):
    """Discount disagreement when shared query tokens carry less identity evidence."""
    a, b = (set(side) - PARTICLES for side in (left, right))
    shared = a & b
    if not shared or min(len(a), len(b)) < 2:
        return score, None
    shared_weight = max(rarity(t, counts, total) for t in shared)
    if a < b and "muhammad" in a and shared_weight < 0.8:
        return min(
            score, 78
        ), "Short common name omits a listed identifying token (cap 78)"
    missing, other = a - shared, b - shared
    if not missing or not other:
        return score, None
    if "muhammad" in shared and len(shared) >= 2 and len(missing) == len(other) == 1:
        (qtoken,) = missing
        (rtoken,) = other
        similarity = DamerauLevenshtein.normalized_similarity(qtoken, rtoken)
        if similarity < 0.75:
            return (
                min(score, 79),
                f"Shared common given name; differing identity tokens ‘{qtoken}’ and ‘{rtoken}’ (cap 79)",
            )
    penalties = []
    for word in sorted(missing):
        gap = max(0, rarity(word, counts, total) - shared_weight)
        similarity = max(
            DamerauLevenshtein.normalized_similarity(word, t) for t in other
        )
        penalties.append((18 * gap * (1 - similarity), word))
    penalty, token = max(penalties)
    if penalty < 0.1:
        return score, None
    return (
        score - penalty,
        f"Unmatched token ‘{token}’ outweighs shared tokens (−{penalty:.2f} points)",
    )
