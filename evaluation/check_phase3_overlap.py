"""Check identifiers and fuzzy full-name linkage without running the screening engine."""

import hashlib
import json

from check_phase21_overlap import ROOT, inventory, key, read_lines
from rapidfuzz import fuzz, process

from screener.providers.opensanctions import nested

folder = ROOT / "phase3"
for line in (folder / "SHA256SUMS").read_text().splitlines():
    digest, filename = line.split()
    assert hashlib.sha256((folder / filename).read_bytes()).hexdigest() == digest
targets = read_lines(folder / "targets.jsonl")
ids = {r["id"] for r in targets}
names = {key(r["properties"]["name"][0]) for r in targets}
names.update(key(r["name"]) for r in read_lines(folder / "pairs.jsonl"))
previous = read_lines(ROOT / "phase2_pairs.jsonl")
records = [nested(r).model_dump() for r in read_lines(ROOT / "phase2_targets.jsonl")]
for split in ("development", "test", "phase21"):
    if split == "phase21":
        pairs = read_lines(ROOT / "phase21/pairs.jsonl")
        selected = read_lines(ROOT / "phase21/records.jsonl")
    else:
        pairs = [r for r in previous if r["split"] == split]
        used = {r["candidate"] for r in pairs}
        selected = [r for r in records if r["id"] in used]
    older, _ = inventory(selected, pairs)
    pool = sorted(n for k, n in older if k == "Person")
    links = [
        (n, other, round(sim, 1))
        for n in sorted(names)
        for other, sim, _ in process.extract(
            n, pool, scorer=fuzz.ratio, score_cutoff=86, limit=None
        )
    ]
    print(
        json.dumps(
            {
                "split": split,
                "shared_ids": sorted(ids & {r["id"] for r in selected}),
                "full_name_flags": links,
            }
        )
    )
