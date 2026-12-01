"""Evaluate labelled query/record pairs end to end, including retrieval misses."""

import json
import tempfile
from pathlib import Path

from screener.datasets import ensure_demo
from screener.domain import THRESHOLDS, Query
from screener.matching.score import match_candidate
from screener.providers.local import LocalProvider

CASES = Path(__file__).with_name("cases.jsonl")


def evaluate():
    pairs = []
    with tempfile.TemporaryDirectory() as tmp:
        provider = LocalProvider(tmp)
        ensure_demo(provider)
        for line in CASES.read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            query = Query(**case["query"])
            page = provider.candidates(query)
            record = next((r for r in page.records if r.id == case["candidate"]), None)
            pairs.append(
                (
                    case["expected"],
                    match_candidate(query, record, page)["score"] if record else None,
                    query.kind,
                )
            )
    positives = sum(label for label, _, _ in pairs)
    retrieved = sum(label and score is not None for label, score, _ in pairs)
    print(
        f"{len(pairs)} labelled pairs; {positives} positives. Positive-pair retrieval recall {retrieved}/{positives}."
    )
    print("| Policy / cutoff | TP | FP | FN | TN | Precision | Recall | F1 |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for cutoff in (70, 80, 85, 90, 95, "standard-1"):
        counts = [0, 0, 0, 0]
        for label, score, kind in pairs:
            threshold = cutoff if isinstance(cutoff, int) else THRESHOLDS[kind]
            predicted = score is not None and score >= threshold
            counts[
                {
                    (True, True): 0,
                    (False, True): 1,
                    (True, False): 2,
                    (False, False): 3,
                }[label, predicted]
            ] += 1
        tp, fp, fn, tn = counts
        precision, recall = tp / max(1, tp + fp), tp / max(1, tp + fn)
        f1 = 2 * tp / max(1, 2 * tp + fp + fn)
        print(
            f"| {cutoff} | {tp} | {fp} | {fn} | {tn} | {precision:.3f} | {recall:.3f} | {f1:.3f} |"
        )


if __name__ == "__main__":
    evaluate()
