"""Draft, preview and processing transitions. A committed row is the recovery checkpoint."""

import json
import logging
import os
import shutil
import sqlite3
import time
from contextlib import nullcontext
from threading import Event, Thread
from uuid import uuid4

from filelock import FileLock, Timeout
from pydantic import ValidationError

from screener.batch.files import FIELDS
from screener.domain import Query, query_from_fields
from screener.providers.adapters import selected
from screener.providers.screening import screen_selected
from screener.providers.local import INDEX_VERSION, LocalProvider
from screener.review.workflow import save_search
from screener.storage import active_policy, now


def draft(store, filename, headers, rows):
    job = uuid4().hex
    with store.connect(write=True) as db:
        db.execute(
            "INSERT INTO jobs(id,filename,created,status,headers) VALUES (?,?,?,?,?)",
            (job, filename, now(), "draft", json.dumps(headers)),
        )
        db.executemany(
            "INSERT INTO rows(job,n,raw) VALUES (?,?,?)",
            ((job, n, json.dumps(cells)) for n, cells in rows),
        )
    return job


def get_job(db, job):
    row = db.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
    if row is None:
        raise KeyError("Unknown batch")
    return dict(row)


def map_rows(store, job, mapping):
    with store.connect(write=True) as db:
        item = get_job(db, job)
        if item["status"] not in ("draft", "preview"):
            raise ValueError("This batch has already started.")
        width = len(json.loads(item["headers"]))
        if (
            ("name" not in mapping and not {"kind", "id_value"}.issubset(mapping))
            or not set(mapping) <= set(FIELDS)
            or len(set(mapping.values())) != len(mapping)
            or any(type(i) is not int or not 0 <= i < width for i in mapping.values())
        ):
            raise ValueError(
                "Map a name, or a vessel type and IMO column. Use each source column at most once."
            )
        for row in db.execute("SELECT n,raw FROM rows WHERE job=?", (job,)):
            cells = json.loads(row["raw"])
            values = {
                k: cells[i].strip() for k, i in mapping.items() if cells[i].strip()
            }
            try:
                if "kind" in values:
                    value = values["kind"].casefold()
                    values["kind"] = {
                        "individual": "Person",
                        "person": "Person",
                        "vessel": "Vessel",
                        "organisation": "Organization",
                        "organization": "Organization",
                        "company": "Organization",
                    }.get(value, values["kind"])
                if "gender" in values:
                    values["gender"] = values["gender"].lower()
                query = query_from_fields(values).model_dump_json()
                error = None
            except ValidationError as exc:
                query = None
                error = "; ".join(
                    f"{'.'.join(map(str, e['loc'])) or 'Row'}: {e['msg']}"
                    for e in exc.errors()
                )
            db.execute(
                "UPDATE rows SET query=?,error=? WHERE job=? AND n=?",
                (query, error, job, row["n"]),
            )
        db.execute(
            "UPDATE jobs SET status='preview',mapping=? WHERE id=?",
            (json.dumps(mapping), job),
        )


def enqueue(
    store,
    provider,
    job,
    appetite,
    expected_mapping=None,
    actor="Local worker",
    keys=None,
):
    keys = selected(keys)
    # Pin the source before allowing the worker to see this job. A hard link is
    # cheap and survives generation cleanup; copying also supports other filesystems.
    with (
        provider.lock if "local" in keys else nullcontext(),
        store.connect(write=True) as db,
    ):
        item = get_job(db, job)
        if item["status"] in ("queued", "running", "completed"):
            return
        if (
            item["status"] != "preview"
            or not db.execute(
                "SELECT 1 FROM rows WHERE job=? AND query IS NOT NULL LIMIT 1", (job,)
            ).fetchone()
        ):
            raise ValueError("Preview at least one valid row before starting.")
        if expected_mapping is not None and expected_mapping != item["mapping"]:
            raise ValueError(
                "The mapping has changed. Review the latest preview before starting."
            )
        policy = active_policy(db, appetite)
        generation = None
        snapshot = {"selected_providers": keys}
        if "local" in keys:
            source = provider.directory / provider.path.read_text().strip()
            directory = store.directory / "batch-indexes"
            directory.mkdir(exist_ok=True)
            target = directory / source.name
            if not target.exists():
                try:
                    os.link(source, target)
                except OSError:
                    tmp = target.with_suffix(".copy")
                    shutil.copyfile(source, tmp)
                    os.replace(tmp, target)
            generation = source.name
            snapshot.update(provider.snapshot())
        db.execute(
            "UPDATE jobs SET status='queued',policy=?,snapshot=?,generation=?,actor=? WHERE id=?",
            (
                json.dumps(policy),
                json.dumps(snapshot),
                generation,
                actor,
                job,
            ),
        )


class PinnedProvider(LocalProvider):
    def __init__(self, directory, generation):
        self.uri = (
            directory / "batch-indexes" / generation
        ).resolve().as_uri() + "?mode=ro&immutable=1"

    def connect(self):
        return sqlite3.connect(self.uri, uri=True)


def process_chunk(store, limit=32, observe=None):
    # Only one worker processes a chunk, including across multiple web processes.
    # The OS releases this lock if the process dies. Pending rows remain in SQLite.
    try:
        with FileLock(str(store.directory / "batch-worker.lock"), timeout=0):
            with store.connect(write=True) as db:
                row = db.execute(
                    "SELECT * FROM jobs WHERE status IN ('running','queued') ORDER BY created LIMIT 1"
                ).fetchone()
                if row is None:
                    return False
                job = row["id"]
                db.execute("UPDATE jobs SET status='running' WHERE id=?", (job,))
                pending = db.execute(
                    "SELECT n,query FROM rows WHERE job=? AND query IS NOT NULL AND result IS NULL ORDER BY n LIMIT ?",
                    (job, limit),
                ).fetchall()
            provider = (
                PinnedProvider(store.directory, row["generation"])
                if row["generation"]
                else None
            )
            policy = json.loads(row["policy"])
            try:
                if (
                    provider is not None
                    and json.loads(row["snapshot"]).get("index_version", 1)
                    < INDEX_VERSION
                ):
                    # Keep the old job's exact source records, even after a live refresh.
                    upgraded = LocalProvider(
                        store.directory
                        / "batch-indexes"
                        / (row["generation"] + f"-v{INDEX_VERSION}")
                    )
                    with upgraded.lock:
                        if not upgraded.path.exists():
                            provider.rebuild_into(upgraded.path, provider.snapshot())
                    provider = upgraded
                for task in pending:
                    q = Query.model_validate_json(task["query"])
                    result = screen_selected(
                        provider,
                        q,
                        policy,
                        keys=json.loads(row["snapshot"]).get("selected_providers"),
                        observe=observe,
                    )
                    hits = result["matches"]
                    outcomes = [
                        (
                            job,
                            task["n"],
                            i,
                            q.kind,
                            q.name,
                            h["record"]["name"],
                            h["record"]["id"],
                            json.dumps(h["record"]["topics"]),
                            h["score"],
                            1,
                        )
                        for i, h in enumerate(hits)
                    ]
                    if not outcomes:
                        outcomes = [
                            (
                                job,
                                task["n"],
                                0,
                                q.kind,
                                q.name,
                                None,
                                None,
                                "[]",
                                result["highest_score"],
                                0,
                            )
                        ]
                    # Shared snapshot is stored once on the job. Every result retains
                    # its policy version, threshold, algorithm evidence and source key.
                    with store.connect(write=True) as db:
                        result["search_id"] = save_search(
                            db,
                            row["actor"],
                            result,
                            policy,
                            job=job,
                            row_number=task["n"],
                        )
                        result["snapshot"] = result["snapshot"]["version"]
                        db.executemany(
                            "INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?,?)",
                            outcomes,
                        )
                        db.execute(
                            "UPDATE rows SET result=? WHERE job=? AND n=?",
                            (json.dumps(result), job, task["n"]),
                        )
                with store.connect(write=True) as db:
                    db.execute(
                        """UPDATE jobs SET status='completed' WHERE id=? AND NOT EXISTS
                        (SELECT 1 FROM rows WHERE job=? AND query IS NOT NULL AND result IS NULL)""",
                        (job, job),
                    )
            except Exception:
                logging.exception("Batch worker stopped for job %s", job)
                with store.connect(write=True) as db:
                    db.execute(
                        "UPDATE jobs SET status='failed',message='Processing stopped. Check the local worker log and retry.' WHERE id=?",
                        (job,),
                    )
            return True
    except Timeout:
        return False


class Worker:
    def __init__(self, store, provider):
        self.store = store
        self.provider = provider
        self.stop = Event()
        self.thread = Thread(target=self.run, name="screening-batches", daemon=True)

    def run(self):
        from screener.review.recheck import recheck, recheck_external_expiries
        from screener.monitoring import run_pending

        from screener.retention import purge

        next_cleanup = next_check = 0
        while not self.stop.is_set():
            if time.monotonic() >= next_check:
                try:
                    recheck(self.store, self.provider, lock_timeout=0)
                    recheck_external_expiries(self.store, self.provider)
                    run_pending(self.store, self.provider)
                except Timeout:
                    pass  # Refresh owns the generation. Check after it publishes.
                except Exception:
                    logging.exception("Scheduled screening failed; will retry")
                next_check = time.monotonic() + 15
            if time.monotonic() >= next_cleanup:
                try:
                    purge(self.store)
                except Exception:
                    logging.exception("Retention maintenance failed")
                next_cleanup=time.monotonic()+3600
            if not process_chunk(self.store):
                self.stop.wait(0.4)

    def close(self):
        self.stop.set()
        self.thread.join()
