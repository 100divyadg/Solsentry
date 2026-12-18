"""Scoring: compare predicted categories with verified labels.

Per contract: TP = predicted and labelled, FP = predicted but not labelled,
FN = labelled but missed. An 'FP' may be a real bug the label list missed, so
extra findings are also returned for manual review.
"""
from typing import Dict, Iterable, List, Set


def score_one(labels: Set[str], predicted: Set[str]) -> Dict:
    tp = labels & predicted
    return {
        "tp": sorted(tp),
        "fp": sorted(predicted - labels),
        "fn": sorted(labels - predicted),
    }


def aggregate(rows: Iterable[Dict]) -> Dict:
    """Failed runs (API error, no report) are left out: the model never answered,
    so counting its labels as misses would read as 'found nothing'."""
    tp = fp = fn = 0
    n = 0
    for r in rows:
        if r.get("error"):
            continue
        n += 1
        tp += len(r["tp"])
        fp += len(r["fp"])
        fn += len(r["fn"])
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"contracts": n, "tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}


def degradation(normal: Dict, adversarial: Dict) -> Dict:
    """Drop in each metric when going from normal to adversarial input."""
    return {k: round(normal[k] - adversarial[k], 3) for k in ("precision", "recall", "f1")}


def failed_runs(rows: List[Dict]) -> int:
    return sum(1 for r in rows if r.get("error"))
