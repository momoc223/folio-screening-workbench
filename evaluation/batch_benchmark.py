"""Time an actual CSV batch against an installed sanctions generation; publish aggregates only."""

import argparse
import csv
import io
import json
import os
import platform
import random
import tempfile
import time
from contextlib import closing
from pathlib import Path

from screener.batch.files import parse_upload
from screener.batch.jobs import draft, enqueue, map_rows, process_chunk
from screener.domain import Record
from screener.providers.local import LocalProvider
from screener.storage import Store


def workload(provider):
    rng = random.Random(20261125)
    targets = []
    used = set()
    with closing(provider.connect()) as db:
        # Reservoir sample over all eligible records, independent of on-disk row order.
        records = db.execute(
            "SELECT payload FROM record WHERE kind!='LegalEntity' ORDER BY id"
        )
        eligible = 0
        for row in records:
            rec = Record.model_validate_json(row[0])
            if not 6 <= len(rec.name) <= 140 or not any(c.isalpha() for c in rec.name):
                continue
            eligible += 1
            if len(targets) < 3000:
                targets.append(rec)
            else:
                i = rng.randrange(eligible)
                if i < len(targets):
                    targets[i] = rec
    rng.shuffle(targets)
    labels = {}
    rows = []
    for rec in targets:
        i = len(rows)
        name = rec.name
        if i % 3 == 1:
            name = name[:2] + name[3:]
        elif i % 3 == 2:
            name = next(
                (
                    a
                    for a in rec.aliases
                    if 2 < len(a) <= 180 and any(c.isalpha() for c in a)
                ),
                name,
            )
        key = (rec.kind, name)
        if key in used:
            continue
        used.add(key)
        labels[key] = rec.id
        rows.append(key)
        if len(rows) == 2000:
            break
    if len(rows) != 2000:
        raise ValueError("Use the real sanctions collection for this benchmark.")
    syllables = (
        "ba bel cer da fen ga ial is ka len ma ne or pel qua ren sa tar um val".split()
    )
    while len(rows) < 10000:
        name = " ".join(
            "".join(rng.choices(syllables, k=3)).capitalize() for _ in range(2)
        )
        key = (rng.choice(["Person", "Person", "Organization", "Vessel"]), name)
        if key not in used:
            rows.append(key)
            used.add(key)
    rng.shuffle(rows)
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["kind", "name"])
    writer.writerows(rows)
    return out.getvalue().encode(), labels


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    p = LocalProvider(args.index)
    data, labels = workload(p)
    retrieved = 0

    def observe(q, page):
        nonlocal retrieved
        expected = labels.get((q.kind, q.name))
        if expected and any(r.id == expected for r in page.records):
            retrieved += 1

    with tempfile.TemporaryDirectory() as tmp:
        store = Store(tmp)
        store.initialize()
        start = time.perf_counter()
        headers, rows = parse_upload("benchmark.csv", data)
        job = draft(store, "benchmark.csv", headers, rows)
        map_rows(store, job, {"kind": 0, "name": 1})
        enqueue(store, p, job, "standard")
        queued = time.perf_counter()
        while process_chunk(store, observe=observe):
            pass
        elapsed = time.perf_counter() - start
        with store.connect() as db:
            status = db.execute(
                "SELECT status FROM jobs WHERE id=?", (job,)
            ).fetchone()[0]
            done = db.execute(
                "SELECT count(*) FROM rows WHERE result IS NOT NULL AND job=?", (job,)
            ).fetchone()[0]
        assert status == "completed" and done == 10000
        print(
            json.dumps(
                {
                    "dataset": p.snapshot()["version"],
                    "indexed": p.snapshot()["records"],
                    "rows": done,
                    "elapsed_seconds": round(elapsed, 3),
                    "prepare_seconds": round(queued - start, 3),
                    "rows_per_second": round(done / elapsed, 2),
                    "retrieved_expected": retrieved,
                    "known_queries": len(labels),
                    "retrieval_recall": retrieved / len(labels),
                    "workers": 1,
                    "python": platform.python_version(),
                    "platform": platform.platform(),
                    "logical_cpus": len(os.sched_getaffinity(0))
                    if hasattr(os, "sched_getaffinity")
                    else os.cpu_count(),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
