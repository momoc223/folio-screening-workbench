"""Replay immutable scores by default. --rescore reproduces both locked revisions."""

import argparse
import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from check_phase21_overlap import FROZEN, ROOT, read_lines, verify_freeze

BASE = "1c32d0dec8e14c49050fb2e2a8ad98dea8c94e8f"
RELEASE = "1f5e77def110e7b4c84d3f5934b08b1c226ed666"
CACHE = ROOT / "phase21-scores.csv"
CUTOFFS = {"Person": 82, "Organization": 85, "Vessel": 85}


def to_nested(record):
    """Encode the frozen internal fixture using fields understood by both importers."""
    props = {
        "name": [record["name"]],
        "alias": record.get("aliases", []),
        "birthDate": record.get("dob", []),
        "nationality": record.get("countries", []),
    }
    for ident in record.get("identifiers", []):
        if ident["kind"] == "passport":
            props.setdefault("identification", []).append(
                {
                    "schema": "Passport",
                    "properties": {
                        "number": [ident["value"]],
                        "country": [ident["issuer"]],
                    },
                }
            )
        else:
            assert ident["kind"] == "imo"
            props.setdefault("imoNumber", []).append(ident["value"])
    return {"schema": record["kind"], "id": record["id"], "properties": props}


def collect():
    from pydantic import ValidationError

    import screener
    from screener.domain import THRESHOLDS, Query
    from screener.matching.score import screen
    from screener.providers.local import LocalProvider, build

    # Windows can spell the same temporary directory using short or long names.
    expected = Path(os.environ["PYTHONPATH"]) / "screener" / "__init__.py"
    if not expected.samefile(screener.__file__):
        raise RuntimeError(f"Expected {expected}, loaded {screener.__file__}")
    assert THRESHOLDS == CUTOFFS
    output = []
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        frozen_source = directory / "targets.jsonl"
        frozen_source.write_text(
            "\n".join(
                json.dumps(to_nested(r)) for r in read_lines(FROZEN / "records.jsonl")
            ),
            encoding="utf-8",
        )
        for source, pairs in [
            (ROOT / "phase2_targets.jsonl", read_lines(ROOT / "phase2_pairs.jsonl")),
            (frozen_source, read_lines(FROZEN / "pairs.jsonl")),
        ]:
            p = LocalProvider(directory / source.stem)
            build(p.path, source, "json", {"demo": True, "version": source.stem})
            for n, row in enumerate(pairs, 1):
                q = row["query"]
                try:
                    query = Query(**q)
                except ValidationError:
                    if q["name"] or q.get("id_kind") != "imo":
                        raise
                    status, score = "input rejected", None
                else:
                    # A zero cutoff exposes all retrieved candidates for the cached sweep.
                    result = screen(
                        p,
                        query,
                        {
                            "version": "diagnostic",
                            "thresholds": dict.fromkeys(CUTOFFS, 0),
                        },
                    )
                    score = next(
                        (
                            m["score"]
                            for m in result["matches"]
                            if m["record"]["id"] == row["candidate"]
                        ),
                        None,
                    )
                    status = "retrieved" if score is not None else "not retrieved"
                split = row.get("split", "frozen")
                output.append(
                    {
                        "pair": row.get("pair_id", f"P2-{n:03}"),
                        "split": "seen" if split == "test" else split,
                        "kind": q["kind"],
                        "family": row["family"],
                        "expected": int(row["expected"]),
                        "has_name": int(bool(q["name"])),
                        "candidate": row["candidate"],
                        "status": status,
                        "score": score,
                    }
                )
    print(json.dumps(output))


def rescore(destination):
    verify_freeze()
    with tempfile.TemporaryDirectory() as tmp:
        runs = []
        for rev in (BASE, RELEASE):
            repo = Path(tmp) / rev
            data = subprocess.check_output(
                ["git", "archive", "--format=zip", rev, "src"], cwd=ROOT.parent
            )
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                archive.extractall(repo)
            output = subprocess.check_output(
                [sys.executable, __file__, "--collect"],
                env={**os.environ, "PYTHONPATH": str(repo / "src"), "PYTHONUTF8": "1"},
            )
            runs.append(json.loads(output))
        rows = []
        for before, after in zip(*runs, strict=True):
            fields = {k: v for k, v in before.items() if k not in ("status", "score")}
            assert all(after[k] == v for k, v in fields.items())
            rows.append(
                {
                    **fields,
                    "before_status": before["status"],
                    "before_score": before["score"],
                    "after_status": after["status"],
                    "after_score": after["score"],
                }
            )
        with destination.open("w", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


def counts(rows, phase, cutoff=None):
    tp = fp = tn = fn = 0
    for row in rows:
        score = row[phase + "_score"]
        hit = score != "" and float(score) >= (
            CUTOFFS[row["kind"]] if cutoff is None else cutoff
        )
        positive = row["expected"] == "1"
        tp += hit and positive
        fp += hit and not positive
        fn += not hit and positive
        tn += not hit and not positive
    rates = [(tp, tp + fp), (tp, tp + fn), (2 * tp, 2 * tp + fp + fn)]
    return [tp, fp, fn, tn], [f"{100 * n / d:.1f}%" if d else "n/a" for n, d in rates]


def report(cache):
    with cache.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    print("# Phase 2.1 matching evaluation\n")
    print(
        f"Baseline `{BASE[:9]}` and locked matcher `{RELEASE[:9]}`. Each cell gives baseline → release. Counts follow TP / FP / FN / TN. An inclusive score cutoff applies after retrieval. Precision, recall and F1 use the nominated fictional pairs.\n"
    )
    for split in ("development", "seen", "frozen"):
        subset = [r for r in rows if r["split"] == split]
        groups = {"All": subset}
        for field in ("kind", "family"):
            for value in sorted({r[field] for r in subset}):
                groups[value] = [r for r in subset if r[field] == value]
        if split == "frozen":
            groups["Excluding shared short name"] = [
                r for r in subset if r["candidate"] != "H21-037"
            ]
            groups["Name supplied"] = [r for r in subset if r["has_name"] == "1"]
        print(f"## {split.capitalize()} ({len(subset)} pairs)\n")

        def heading(text):
            print(
                f"| {text} | Pairs | Counts before → after | Precision | Recall | F1 |"
            )
            print("|---|---:|---|---:|---:|---:|")

        def line(label, group, cutoff=None):
            (b, br), (a, ar) = [counts(group, k, cutoff) for k in ("before", "after")]
            cells = [
                label,
                str(len(group)),
                " / ".join(map(str, b)) + " → " + " / ".join(map(str, a)),
            ]
            cells.extend(f"{x} → {y}" for x, y in zip(br, ar))
            print("| " + " | ".join(cells) + " |")

        print("Standard-1 uses 82 for people and 85 for organisations and vessels.\n")
        heading("Group")
        for label, group in groups.items():
            line(label, group)
        print("\n### Threshold sweep\n")
        heading("All entity types")
        for cutoff in range(60, 100, 5):
            line(str(cutoff), subset, cutoff)
        print()
        for phase in ("before", "after"):
            misses = sum(
                r[phase + "_status"] == "not retrieved" and r["expected"] == "1"
                for r in subset
            )
            rejected = sum(r[phase + "_status"] == "input rejected" for r in subset)
            print(
                f"- {phase.capitalize()}: {misses} positive retrieval misses among accepted inputs, {rejected} input rejections."
            )
        if split != "frozen":
            print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--rescore",
        action="store_true",
        help="Reproduce from Git into a temporary cache.",
    )
    args = parser.parse_args()
    if args.collect:
        collect()
    elif args.rescore:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scores.csv"
            rescore(path)
            if path.read_bytes() != CACHE.read_bytes():
                raise SystemExit("Scores differ from the release cache.")
            report(path)
    else:
        report(CACHE)
