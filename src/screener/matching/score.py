from rapidfuzz import fuzz
from rapidfuzz.distance import DamerauLevenshtein, JaroWinkler

from screener.domain import ENGINE, POLICY, THRESHOLDS, Query, Record, ScreeningProvider

from .arabic import cross_script_agreement
from .token_evidence import LINEAGE, distinctive_evidence, initials_agree
from .names import PARTICLES, form, identifier_key, phonetics

WEIGHTS = {
    "jaro_winkler": 0.23,
    "damerau": 0.17,
    "token_sort": 0.38,
    "token_set": 0.12,
    "phonetic": 0.06,
    "partial": 0.04,
}


def name_evidence(a, b, kind, counts, total):
    if not a or not b:
        return 0, {}, "No comparable name"
    metrics = {
        "jaro_winkler": JaroWinkler.normalized_similarity(a, b) * 100,
        "damerau": DamerauLevenshtein.normalized_similarity(a, b) * 100,
        "token_sort": fuzz.token_sort_ratio(a, b),
        "token_set": fuzz.token_set_ratio(a, b),
        "phonetic": 100 if phonetics(a) and phonetics(a) == phonetics(b) else 0,
        "partial": fuzz.partial_ratio(a, b),
    }
    score = sum(metrics[k] * w for k, w in WEIGHTS.items())
    left, right = a.split(), b.split()
    rule = "Weighted similarity"
    if sorted(left) == sorted(right):
        score, rule = 100, "Same comparison tokens"
    elif min(len(left), len(right)) == 1 and len(left) != len(right):
        score, rule = min(68, score), "Partial single-token name cap"
    elif (
        kind == "Person"
        and (set(left) & LINEAGE)
        and (set(right) & LINEAGE)
        and (set(left) & LINEAGE != set(right) & LINEAGE)
    ):
        score, rule = min(score, 76), "Different explicit lineage particles (cap 76)"
    elif kind in {"Person", "Organization"} and initials_agree(left, right):
        score, rule = (
            max(score, 86),
            "Compatible initials or abbreviation with a full matching token (floor 86)",
        )
    elif kind == "Person":
        left_core, right_core = (
            [t for t in side if t not in LINEAGE] for side in (left, right)
        )
        if (
            sorted(left_core) == sorted(right_core)
            and len(left_core) >= 2
            and left != right
        ):
            score, rule = (
                min(90, max(score, 84)),
                "Same remaining names with a lineage particle omitted (84–90)",
            )
        else:
            score, detail = distinctive_evidence(left, right, score, counts, total)
            if detail:
                rule = detail
    return score, {k: round(v, 2) for k, v in metrics.items()}, rule


def match(query: Query, rec: Record, *, token_counts=None, corpus_size=0):
    normalized = form(query.name, query.kind)
    best = None
    reliable = {rec.name, *rec.aliases}
    for alias in [rec.name, *rec.aliases, *rec.weak_aliases]:
        candidate = form(alias, query.kind)
        score, metrics, rule = name_evidence(
            normalized, candidate, query.kind, token_counts or {}, corpus_size
        )
        if query.kind == "Person" and score < 88:
            cross_rule = cross_script_agreement(query.name, alias)
            if cross_rule:
                score, rule = 88, cross_rule
        if alias not in reliable:
            score, rule = (
                min(75, score),
                rule + "; source-designated weak alias (cap 75)",
            )
        if best is None or score > best[0]:
            best = (score, alias, candidate, metrics, rule)
        if score == 100:
            break
    base, alias, candidate, metrics, rule = best
    evidence = []

    def add(field, assessment, change):
        evidence.append({"field": field, "assessment": assessment, "points": change})

    if query.dob and rec.dob:
        compatible = [
            d
            for d in rec.dob
            if d == query.dob
            or d.startswith(query.dob + "-")
            or query.dob.startswith(d + "-")
        ]
        if compatible:
            full = len(query.dob) == 10 and query.dob in compatible
            add(
                "Date of birth",
                "Exact date" if full else "Compatible partial date",
                12 if full else 6,
            )
        else:
            add("Date of birth", "Conflicting date", -20)
    if query.country and rec.countries:
        same = query.country in rec.countries
        if rec.country_role == "association":
            add(
                "Associated country",
                "Country appears in source" if same else "Different associated country",
                1 if same else 0,
            )
        else:
            add(
                rec.country_role.capitalize(),
                "Agrees" if same else "Differs",
                4 if same else -4,
            )
    if query.gender and rec.genders:
        same = query.gender in rec.genders
        add("Gender", "Agrees" if same else "Differs", 2 if same else -5)
    adjusted = base + sum(item["points"] for item in evidence)
    if query.id_kind:
        comparable = [
            i
            for i in rec.identifiers
            if i.kind == query.id_kind
            and not (query.issuer and i.issuer and query.issuer != i.issuer)
        ]
        key = identifier_key(query.id_kind, query.id_value)
        agrees = [i for i in comparable if identifier_key(i.kind, i.value) == key]
        if agrees:
            strong = query.id_kind == "imo" or any(
                query.issuer and i.issuer == query.issuer for i in agrees
            )
            points = max(0, 97 - adjusted) if strong else 12
            add(
                query.id_kind.upper(),
                "Exact typed identifier"
                if strong
                else "Same number; issuer unconfirmed",
                round(points, 2),
            )
        elif comparable:
            add(query.id_kind.upper(), "Conflicting identifier", -27)
    raw = base + sum(item["points"] for item in evidence)
    return {
        "record": rec.model_dump(),
        "score": round(min(100, max(0, raw)), 1),
        "name_score": round(base, 2),
        "alias": alias,
        "query_form": normalized,
        "candidate_form": candidate,
        "metrics": metrics,
        "weights": WEIGHTS,
        "name_rule": rule,
        "adjustments": evidence,
    }


def match_candidate(query, record, page):
    return match(
        query,
        record,
        token_counts=page.token_counts,
        corpus_size=page.snapshot.get("records", 0),
    )


def screen(provider: ScreeningProvider, query: Query, policy=None, *, observe=None):
    page = provider.candidates(query)
    if observe is not None:
        observe(query, page)
    thresholds = THRESHOLDS if policy is None else policy["thresholds"]
    threshold = thresholds[query.kind]
    ranked = sorted(
        (match_candidate(query, r, page) for r in page.records),
        key=lambda m: (-m["score"], m["record"]["id"]),
    )
    return {
        "query": query.model_dump(),
        "snapshot": page.snapshot,
        "engine": ENGINE,
        "policy": POLICY if policy is None else policy["version"],
        "highest_score": ranked[0]["score"] if ranked else None,
        "threshold": threshold,
        "candidate_count": len(ranked),
        "limited": page.limited,
        "matches": [hit for hit in ranked if hit["score"] >= threshold],
    }
