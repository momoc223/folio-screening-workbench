"""Cross-split identity audit independent of the screening engine and its thresholds."""

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from rapidfuzz import fuzz, process
from text_unidecode import unidecode

ROOT = Path(__file__).resolve().parent
FROZEN = ROOT / "phase21"


def read_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def verify_freeze():
    for line in (FROZEN / "SHA256SUMS").read_text().splitlines():
        digest, filename = line.split()
        if hashlib.sha256((FROZEN / filename).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen input changed: {filename}")


def key(name):
    # This deliberately generous linkage key is used only to flag items for review.
    name = unidecode(unicodedata.normalize("NFKC", name)).lower()
    words = re.findall(r"[a-z0-9]+", name)
    equivalents = dict.fromkeys(
        ["mohamed", "mohammed", "mohamad", "mohammad"], "muhammad"
    )
    equivalents.update(
        ben="bin",
        ibn="bin",
        wuld="ould",
        kamara="camara",
        jallow="diallo",
        djalo="diallo",
        kulibali="coulibaly",
        el="al",
    )
    return " ".join(sorted(equivalents.get(w, w) for w in words))


def inventory(records, pairs):
    names, numbers = defaultdict(set), defaultdict(set)

    def add(kind, group, name):
        if key(name):
            names[kind, key(name)].add(group)

    def number(kind, value, group):
        numbers[kind, re.sub(r"[^A-Z0-9]", "", value.upper()).removeprefix("IMO")].add(
            group
        )

    for r in records:
        for n in [r["name"], *r.get("aliases", []), *r.get("weak_aliases", [])]:
            add(r["kind"], r["id"], n)
        for ident in r.get("identifiers", []):
            number(ident["kind"], ident["value"], r["id"])
    for row in pairs:
        q, group = row["query"], row["candidate"]
        add(q["kind"], group, q["name"])
        if q.get("id_value"):
            number(q["id_kind"], q["id_value"], group)
    return names, numbers


def audit():
    from screener.providers.opensanctions import nested

    verify_freeze()
    fresh = read_lines(FROZEN / "records.jsonl")
    pairs = read_lines(FROZEN / "pairs.jsonl")
    old = [nested(r).model_dump() for r in read_lines(ROOT / "phase2_targets.jsonl")]
    old_pairs = read_lines(ROOT / "phase2_pairs.jsonl")
    fn, fi = inventory(fresh, pairs)
    report = {}
    for split in ("development", "test"):
        subset = [p for p in old_pairs if p["split"] == split]
        ids = {p["candidate"] for p in subset}
        on, oi = inventory([r for r in old if r["id"] in ids], subset)
        close = []
        for kind, name in sorted(fn):
            pool = [n for k, n in on if k == kind]
            for other, similarity, _ in process.extract(
                name, pool, scorer=fuzz.ratio, score_cutoff=88, limit=None
            ):
                close.append([kind, name, other, round(similarity, 1)])
        report[split] = {
            "shared_record_ids": sorted(ids & {r["id"] for r in fresh}),
            "shared_identifier_keys": sorted(fi.keys() & oi.keys()),
            "shared_name_keys": sorted(fn.keys() & on.keys()),
            "near_name_pairs": close,
        }
    return report


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, ensure_ascii=False))
