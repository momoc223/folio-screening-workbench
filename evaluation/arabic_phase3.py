"""Run with the selected engine on PYTHONPATH; write per-pair evidence to stdout."""

import json
import tempfile
from pathlib import Path

from screener.domain import Query
from screener.matching.score import screen
from screener.providers.local import LocalProvider, build

folder = Path(__file__).resolve().parent / "phase3"
with tempfile.TemporaryDirectory() as tmp:
    p = LocalProvider(tmp)
    build(
        p.path,
        folder / "targets.jsonl",
        "json",
        {"demo": True, "version": "arabic-freeze"},
    )
    for line in (folder / "pairs.jsonl").read_text(encoding="utf-8").splitlines():
        pair = json.loads(line)
        result = screen(p, Query(name=pair["name"]))
        hit = next(
            (m for m in result["matches"] if m["record"]["id"] == pair["candidate"]),
            None,
        )
        print(
            json.dumps(
                {
                    **pair,
                    "score_if_referred": hit["score"] if hit else None,
                    "engine": result["engine"],
                }
            )
        )
