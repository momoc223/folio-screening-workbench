"""Public downloads contain only a collection name. Screening inputs never enter these requests."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from .providers.local import INDEX_VERSION, LocalProvider, build

COLLECTIONS = ("sanctions", "default")
FILES = {"json": "targets.nested.json", "csv": "targets.simple.csv"}
SEED = Path(__file__).parent / "fixtures" / "demo.jsonl"


def provider():
    return LocalProvider(os.environ.get("SCREENING_HOME", ".screening"))


def configured_collection():
    value = os.environ.get("SCREENING_COLLECTION", "sanctions")
    if value not in COLLECTIONS:
        raise ValueError("SCREENING_COLLECTION must be sanctions or default")
    return value


def ensure_demo(p):
    if not p.path.exists() or p.snapshot().get("index_version", 1) < INDEX_VERSION:
        with p.lock:
            if not p.path.exists():
                build(
                    p.path,
                    SEED,
                    "json",
                    {
                        "collection": "demo",
                        "provider": "Local demo",
                        "demo": True,
                        "version": "fixture-1",
                        "format": "json",
                        "source_date": "2026-10-01",
                        "checksum": hashlib.sha256(SEED.read_bytes()).hexdigest(),
                    },
                )
            else:
                snapshot = p.snapshot()
                if snapshot.get("index_version", 1) < INDEX_VERSION:
                    p.rebuild_into(p.path, snapshot)



def refresh(p, collection, fmt="json"):
    if collection not in COLLECTIONS or fmt not in FILES:
        raise ValueError("Unknown collection or export format")
    with p.lock:
        url = f"https://data.opensanctions.org/datasets/latest/{collection}/index.json"
        with urlopen(url, timeout=60) as response:
            meta = json.load(response)
        if meta["name"] != collection:
            raise ValueError("Unexpected collection in release manifest")
        resource = next(r for r in meta["resources"] if r["name"] == FILES[fmt])
        url = urlsplit(resource["url"])
        if url.scheme != "https" or url.hostname != "data.opensanctions.org":
            raise ValueError("Unexpected artifact origin")
        snapshot = {
            "collection": collection,
            "index_version": INDEX_VERSION,
            "version": meta["version"],
            "format": fmt,
            "source_date": meta["updated_at"],
            "demo": False,
            "provider": "OpenSanctions local",
            "checksum": resource["checksum"],
        }
        current = p.snapshot() if p.path.exists() else {}
        if all(current.get(k) == v for k, v in snapshot.items()):
            return current
        # The publisher supplies a SHA-1 transport checksum.
        digest = hashlib.sha1()
        with tempfile.TemporaryDirectory(dir=p.directory) as tmp:
            path = Path(tmp) / FILES[fmt]
            with (
                urlopen(resource["url"], timeout=120) as source,
                path.open("wb") as output,
            ):
                while block := source.read(1024 * 1024):
                    digest.update(block)
                    output.write(block)
            if (
                digest.hexdigest() != resource["checksum"]
                or path.stat().st_size != resource["size"]
            ):
                raise ValueError("Incomplete download or checksum mismatch")
            return build(p.path, path, fmt, snapshot)
