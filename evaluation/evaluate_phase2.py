"""Report scores for the fixed preregistered operating point and descriptive sweeps."""

import argparse
import json
import tempfile
from pathlib import Path

from screener.domain import THRESHOLDS, Query
from screener.matching.score import match_candidate
from screener.providers.local import LocalProvider, build

ROOT = Path(__file__).resolve().parent


def validate_splits(pairs):
    groups = {}
    variants = {}
    for pair in pairs:
        split = pair["split"]
        for key in (pair["group"], pair["candidate"]):
            if groups.setdefault(key, split) != split:
                raise ValueError(f"Identity group crosses split: {key}")
        # Same submitted spelling for the same entity type cannot span splits.
        key = (
            pair["query"]["kind"],
            " ".join(pair["query"]["name"].casefold().split()),
        )
        if variants.setdefault(key, split) != split:
            raise ValueError(f"Query crosses split: {key}")
    if set(groups.values()) != {"test", "development"}:
        raise ValueError("Both splits are required.")


def measure(pairs):
    validate_splits(pairs)
    with tempfile.TemporaryDirectory() as tmp:
        provider = LocalProvider(tmp)
        build(
            provider.path,
            ROOT / "phase2_targets.jsonl",
            "json",
            {"demo": True, "version": "fiction-eval-2"},
        )
        for pair in pairs:
            q = Query(**pair["query"])
            page = provider.candidates(q)
            record = next((r for r in page.records if r.id == pair["candidate"]), None)
            yield {
                **pair,
                "kind": q.kind,
                "score": None if record is None else match_candidate(q, record, page)["score"],
            }


def metrics(rows, cutoff):
    tp = fp = fn = tn = retrieved = 0
    for r in rows:
        positive = r["expected"]
        retrieved += int(positive and r["score"] is not None)
        predicted = r["score"] is not None and r["score"] >= (
            THRESHOLDS[r["kind"]] if cutoff is None else cutoff
        )
        tp += int(positive and predicted)
        fp += int(not positive and predicted)
        fn += int(positive and not predicted)
        tn += int(not positive and not predicted)
    return {
        "pairs": len(rows),
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "F1": round(2 * tp / (2 * tp + fp + fn), 4) if 2 * tp + fp + fn else None,
        "retrieved_positives": retrieved,
    }


def report(rows):
    output = []
    for split in ("development", "test"):
        group = [r for r in rows if r["split"] == split]
        for field in ("all", "kind", "family"):
            for value in (
                ["All"] if field == "all" else sorted({r[field] for r in group})
            ):
                subset = (
                    group if field == "all" else [r for r in group if r[field] == value]
                )
                output.append(
                    {
                        "split": split,
                        "group": field,
                        "label": value,
                        "policy": "standard-1",
                        **metrics(subset, None),
                    }
                )
        for cutoff in [70, 75, 80, 85, 90, 95]:
            output.append(
                {
                    "split": split,
                    "group": "sweep",
                    "label": "All",
                    "policy": str(cutoff),
                    **metrics(group, cutoff),
                }
            )
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    pairs = [
        json.loads(line)
        for line in (ROOT / "phase2_pairs.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    rows = report(list(measure(pairs)))
    if args.json:
        print(json.dumps(rows, indent=2))
        return
    print(
        "| Split | Group | Policy | Pairs | TP | FP | FN | TN | Precision | Recall | F1 |"
    )
    print("|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        print(
            "| "
            + " | ".join(
                str(r[k])
                for k in (
                    "split",
                    "label",
                    "policy",
                    "pairs",
                    "TP",
                    "FP",
                    "FN",
                    "TN",
                    "precision",
                    "recall",
                    "F1",
                )
            )
            + " |"
        )


if __name__ == "__main__":
    main()
