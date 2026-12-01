"""Show the archived before/after counts; --verify independently rescores locked Git sources."""

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--verify", action="store_true")
args = parser.parse_args()
for phase, revision in (("before", "aa8c20c"), ("after", "fc53af6")):
    expected = [
        json.loads(l)
        for l in (ROOT / "phase3" / (phase + ".jsonl")).read_text().splitlines()
    ]
    if args.verify:
        with tempfile.TemporaryDirectory() as tmp:
            archive = subprocess.check_output(
                ["git", "archive", "--format=zip", revision, "src"], cwd=ROOT.parent
            )
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                z.extractall(tmp)
            trace = subprocess.check_output(
                [sys.executable, str(ROOT / "arabic_phase3.py")],
                env={
                    **os.environ,
                    "PYTHONPATH": str(Path(tmp) / "src"),
                    "PYTHONUTF8": "1",
                },
            )
            if [json.loads(l) for l in trace.splitlines()] != expected:
                raise SystemExit("Archived evidence differs.")
    for direction in ("Arabic to Latin", "Latin to Arabic", "Both"):
        rows = [
            r for r in expected if direction == "Both" or r["direction"] == direction
        ]
        counts = [
            sum(
                r["expected"] == label and (r["score_if_referred"] is not None) == hit
                for r in rows
            )
            for label, hit in [
                (True, True),
                (False, True),
                (True, False),
                (False, False),
            ]
        ]
        print(phase, direction, "TP/FP/FN/TN", *counts)
