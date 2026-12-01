"""HTTP benchmark against a disposable copy of a local generation."""

import argparse
import tempfile
import shutil
import secrets
from pathlib import Path
import json
import math
import platform
import random
import socket
import statistics
import threading
import time
from contextlib import closing

import httpx
import uvicorn

from screener.domain import Record
from screener.providers.local import LocalProvider
from screener.web.app import create_app


def percentile(samples, p):
    return round(sorted(samples)[math.ceil(len(samples) * p) - 1], 2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", help="Directory containing an active index")
    parser.add_argument("--count", type=int, default=160)
    args = parser.parse_args()
    if args.count < 10:
        parser.error("--count must be at least 10")
    with tempfile.TemporaryDirectory() as tmp:
        original=LocalProvider(args.directory)
        with original.lock:
            generation=original.path.read_text().strip()
            shutil.copyfile(original.directory/generation,Path(tmp)/generation)
            (Path(tmp)/"active").write_text(generation)
        run_benchmark(args,LocalProvider(tmp))


def run_benchmark(args,provider):
    from screener.storage import Store
    from screener.review.accounts import add_user
    store=Store(provider.directory);store.initialize()
    password=secrets.token_urlsafe(24)
    with store.connect(write=True) as db:
        add_user(db,"Benchmark fixture","benchmark","Analyst",password)
    rng = random.Random(913)
    queries = []
    with closing(provider.connect()) as db:
        for kind in ["Person", "Organization", "Vessel"]:
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT rowid FROM record WHERE kind=? ORDER BY rowid", (kind,)
                )
            ]
            for i in range(math.ceil(args.count / 3)):
                rid = rng.choice(ids)
                rec = Record.model_validate_json(
                    db.execute(
                        "SELECT payload FROM record WHERE rowid=?", (rid,)
                    ).fetchone()[0]
                )
                name = (rec.aliases[0] if rec.aliases and i % 2 else rec.name)[:180]
                if len(name) > 5 and i % 3 == 0:
                    name = name[:2] + name[3:]
                queries.append({"name": name, "kind": kind})
    rng.shuffle(queries)
    server = uvicorn.Server(
        uvicorn.Config(create_app(provider), log_level="warning", access_log=False)
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        while not server.started and thread.is_alive():
            time.sleep(0.01)
        samples = []
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30
            ) as client:
                response=client.post("/login",data={"username":"benchmark","password":password})
                assert response.status_code==303
                for q in [queries[0], *queries[: args.count]]:
                    start = time.perf_counter()
                    response = client.post("/api/v1/search", json=q)
                    response.raise_for_status()
                    samples.append((time.perf_counter() - start) * 1000)
        finally:
            server.should_exit = True
            thread.join(timeout=5)
    first, samples = samples[0], samples[1:]
    print(
        json.dumps(
            dict(
                dataset=provider.snapshot(),
                python=platform.python_version(),
                concurrency=1,
                requests=len(samples),
                first_request_ms=round(first, 2),
                p50_ms=round(statistics.median(samples), 2),
                p95_ms=percentile(samples, 0.95),
                p99_ms=percentile(samples, 0.99),
                max_ms=round(max(samples), 2),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
