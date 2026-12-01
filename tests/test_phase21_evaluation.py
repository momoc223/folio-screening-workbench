"""Check the archived evidence without running a matcher against the holdout."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "evaluation"


def test_frozen_checksums_and_groups():
    folder = DATA / "phase21"
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        expected, path = line.split()
        assert hashlib.sha256((folder / path).read_bytes()).hexdigest() == expected
    labels = defaultdict(list)
    for row in (folder / "pairs.jsonl").read_text(encoding="utf-8").splitlines():
        pair = json.loads(row)
        labels[pair["candidate"]].append(pair["expected"])
    assert len(labels) == 84
    assert all(sorted(group) == [False, True] for group in labels.values())


def test_cached_scores_cover_each_split_and_preserve_seen_baseline():
    with (DATA / "phase21-scores.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert Counter(r["split"] for r in rows) == {
        "development": 224,
        "seen": 168,
        "frozen": 168,
    }
    assert len({r["pair"] for r in rows}) == len(rows)
    counts = Counter()
    for r in rows:
        for phase in ("before", "after"):
            assert bool(r[phase + "_score"]) == (r[phase + "_status"] == "retrieved")
        if r["split"] == "seen":
            predicted = bool(r["before_score"]) and float(r["before_score"]) >= (
                82 if r["kind"] == "Person" else 85
            )
            counts[(r["expected"] == "1", predicted)] += 1
    assert counts == {
        (True, True): 60,
        (False, True): 16,
        (True, False): 24,
        (False, False): 68,
    }
