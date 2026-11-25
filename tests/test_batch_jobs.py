import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest

from screener.batch.jobs import draft, enqueue, map_rows, process_chunk
from screener.batch.results import filters, result_rows
from screener.datasets import SEED
from screener.providers.local import build
from screener.storage import Store, active_policy, create_policy


@pytest.fixture
def state(provider):
    store = Store(provider.directory)
    store.initialize()
    job = draft(
        store,
        "example.csv",
        ["Subject", "Type", "Birth"],
        [
            (2, ["Northglass Dawn", "Vessel", ""]),
            (3, ["Mohamed Ould El Nouri", "Person", ""]),
            (4, ["Invalid date", "Person", "1980-14"]),
            (5, ["Entirely Different Subject", "Person", ""]),
        ],
    )
    return store, job


def test_mapping_remap_and_stale_start(provider, state):
    store, job = state
    for invalid in ({}, {"name": 5}, {"name": 0, "kind": 0}):
        with pytest.raises(ValueError):
            map_rows(store, job, invalid)
    map_rows(store, job, {"name": 0, "kind": 1, "dob": 2})
    with store.connect() as db:
        r = db.execute("SELECT * FROM rows WHERE job=? AND n=4", (job,)).fetchone()
        assert r["error"] and not r["query"]
        previous = db.execute("SELECT mapping FROM jobs WHERE id=?", (job,)).fetchone()[
            0
        ]
    map_rows(store, job, {"name": 0, "kind": 1})
    with pytest.raises(ValueError, match="mapping has changed"):
        enqueue(store, provider, job, "standard", previous)
    enqueue(store, provider, job, "standard")
    with pytest.raises(ValueError):
        map_rows(store, job, {"name": 0})


def test_crashed_process_resumes_exactly_once_with_frozen_evidence(provider, state):
    store, job = state
    map_rows(store, job, {"name": 0, "kind": 1, "dob": 2})
    enqueue(store, provider, job, "standard")
    enqueue(store, provider, job, "standard")
    # Kill the worker without shutdown hooks on its second query, one row committed.
    script = """
import os,sys
from screener.storage import Store
from screener.batch.jobs import process_chunk
def interrupt(query,page):
    if query.kind=='Person':
        os._exit(27)
process_chunk(Store(sys.argv[1]),observe=interrupt)
"""
    cmd = subprocess.run(
        [sys.executable, "-c", script, str(store.directory)],
        check=False,
        env=os.environ.copy(),
    )
    assert cmd.returncode == 27
    with store.connect() as db:
        assert db.execute("SELECT count(result) FROM rows").fetchone()[0] == 1
        first = db.execute("SELECT result FROM rows WHERE n=2").fetchone()[0]
    # Retire the original generation. The job holds a durable reference to it.
    for v in ("changed-1", "changed-2"):
        build(provider.path, SEED, "json", {"demo": True, "version": v})
    create_policy(
        store,
        "standard",
        {"Person": 100, "Organization": 100, "Vessel": 100},
        "Reviewer",
        "After start",
    )
    restart = Store(store.directory)
    restart.initialize()
    while process_chunk(restart):
        pass
    with restart.connect() as db:
        assert db.execute("SELECT status FROM jobs").fetchone()[0] == "completed"
        assert db.execute("SELECT result FROM rows WHERE n=2").fetchone()[0] == first
        for row in db.execute("SELECT result FROM rows WHERE result IS NOT NULL"):
            result = json.loads(row[0])
            assert (
                result["policy"] == "standard-1" and result["snapshot"] == "fixture-1"
            )
        assert db.execute("SELECT count(DISTINCT n) FROM outcomes").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM outcomes WHERE n=2").fetchone()[0] == 1
        matches = list(
            result_rows(
                db,
                job,
                filters(
                    {
                        "band": "90-100",
                        "kind": "Vessel",
                        "decision": "yes",
                        "topic": "sanction",
                    }
                ),
            )
        )
        assert len(matches) == 1 and matches[0]["n"] == 2


def test_policy_immutability_effective_time_and_scopes(state):
    store, _ = state
    future = (datetime.now(UTC) + timedelta(days=10)).isoformat()
    cutoffs = {"Person": 79, "Organization": 80, "Vessel": 80}
    assert (
        create_policy(
            store, "strict", cutoffs, "Local admin", "Training review", future
        )
        == "strict-2"
    )
    with store.connect() as db:
        assert active_policy(db, "strict")["version"] == "strict-1"
        assert active_policy(db, "strict", future)["thresholds"] == cutoffs
        assert active_policy(db, "standard", future)["version"] == "standard-1"
    for sql in [
        "UPDATE policies SET author='Other'",
        "DELETE FROM policies",
        "INSERT OR REPLACE INTO policies SELECT * FROM policies LIMIT 1",
    ]:
        with pytest.raises(sqlite3.IntegrityError), store.connect(write=True) as db:
            db.execute(sql)
    for bad in ({"Person": -1, "Organization": 82, "Vessel": 85}, {"Person": 81}):
        with pytest.raises(ValueError):
            create_policy(store, "strict", bad, "Admin", "Change")
    with pytest.raises(ValueError):
        create_policy(store, "strict", cutoffs, "Admin", "")
    with pytest.raises(ValueError):
        create_policy(
            store, "strict", cutoffs, "Admin", "Change", "2020-01-01T00:00:00Z"
        )
