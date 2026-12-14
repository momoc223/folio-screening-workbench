"""Compare every historical fixture against a local release. No network or cached scores."""

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = (
    "cases.jsonl",
    "phase2_pairs.jsonl",
    "phase2_targets.jsonl",
    "phase21/pairs.jsonl",
    "phase21/records.jsonl",
    "phase3/pairs.jsonl",
    "phase3/targets.jsonl",
)


def collect():
    from contextlib import redirect_stdout

    from evaluate_phase21 import collect as older

    from screener.datasets import ensure_demo
    from screener.domain import THRESHOLDS, Query
    from screener.matching.score import screen
    from screener.providers.local import LocalProvider

    output = io.StringIO()
    with redirect_stdout(output):
        older()
    results = {}

    def add(split, label, score, threshold):
        results.setdefault(split, []).append(
            (label, score, score is not None and score >= threshold)
        )

    for row in json.loads(output.getvalue()):
        add(row["split"], bool(row["expected"]), row["score"], THRESHOLDS[row["kind"]])
    with tempfile.TemporaryDirectory() as tmp:
        p = LocalProvider(tmp)
        ensure_demo(p)
        for line in (
            (ROOT / "evaluation/cases.jsonl").read_text(encoding="utf-8").splitlines()
        ):
            row = json.loads(line)
            q = Query(**row["query"])
            hits = screen(
                p,
                q,
                {"version": "diagnostic", "thresholds": dict.fromkeys(THRESHOLDS, 0)},
            )["matches"]
            score = next(
                (h["score"] for h in hits if h["record"]["id"] == row["candidate"]),
                None,
            )
            add("phase1", row["expected"], score, THRESHOLDS[q.kind])
    trace = subprocess.check_output(
        [sys.executable, str(ROOT / "evaluation/arabic_phase3.py")]
    )
    for line in trace.splitlines():
        row = json.loads(line)
        add("arabic", row["expected"], row["score_if_referred"], THRESHOLDS["Person"])
    print(json.dumps(results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", default="v0.4.0")
    parser.add_argument("--collect", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.collect:
        collect()
        return
    # Older releases lacked explicit LF rules for some fixtures. Prevent Git
    # from converting their bytes to CRLF when exporting on Windows.
    archives = subprocess.check_output(
        [
            "git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
            "archive", "--format=zip", args.baseline, "src", "evaluation",
        ],
        cwd=ROOT,
    )
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp)
        with zipfile.ZipFile(io.BytesIO(archives)) as archive:
            archive.extractall(old)
        for name in FIXTURES:
            if (old / "evaluation" / name).read_bytes() != (
                ROOT / "evaluation" / name
            ).read_bytes():
                raise SystemExit(f"Changed evaluation fixture: {name}")
        traces = [
            json.loads(
                subprocess.check_output(
                    [sys.executable, __file__, "--collect"],
                    env={
                        **os.environ,
                        "PYTHONPATH": str(folder / "src"),
                        "PYTHONUTF8": "1",
                    },
                )
            )
            for folder in (old, ROOT)
        ]
    changed = 0
    for group, current in traces[1].items():
        prior = traces[0][group]
        delta = sum(a != b for a, b in zip(prior, current, strict=True))
        changed += delta

        def counts(rows):
            c = Counter((label, predicted) for label, _, predicted in rows)
            return "/".join(
                str(c[x])
                for x in ((True, True), (False, True), (True, False), (False, False))
            )

        print(
            f"{group:12} {len(current):3} pairs   {args.baseline} {counts(prior)}   current {counts(current)}   changed traces {delta}"
        )
    if changed:
        raise SystemExit("Review changed scores or referrals before release.")


if __name__ == "__main__":
    main()
