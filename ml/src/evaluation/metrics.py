"""Classification metrics, including case-level probability aggregation.

Primary metrics for SCIN are case-level: image probabilities are averaged per
case first, then precision/recall/F1/macro-F1 are computed over cases. Image-
level metrics are reported separately and clearly labelled.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Sequence

import numpy as np


def classification_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_pred: Sequence[int] | np.ndarray,
    class_names: Sequence[str] = ("other", "acne_related"),
) -> dict:
    """Accuracy, per-class and macro precision/recall/F1, confusion matrix, support."""
    from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

    true = np.asarray(y_true, dtype=np.int64)
    pred = np.asarray(y_pred, dtype=np.int64)
    if true.ndim != 1 or pred.ndim != 1 or len(true) != len(pred):
        raise ValueError("y_true and y_pred must be 1-D arrays of equal length")
    if len(true) == 0:
        raise ValueError("cannot compute metrics on zero samples")
    labels = list(range(len(class_names)))
    precision, recall, f1, support = precision_recall_fscore_support(
        true, pred, labels=labels, zero_division=0
    )
    matrix = confusion_matrix(true, pred, labels=labels)
    per_class = {
        name: {
            "precision": float(precision[index]),
            "recall": float(recall[index]),
            "f1": float(f1[index]),
            "support": int(support[index]),
        }
        for index, name in enumerate(class_names)
    }
    return {
        "accuracy": float((true == pred).mean()),
        "precision_macro": float(np.mean(precision)),
        "recall_macro": float(np.mean(recall)),
        "f1_macro": float(np.mean(f1)),
        "per_class": per_class,
        "confusion_matrix": matrix.astype(int).tolist(),
        "support": len(true),
    }


def aggregate_case_probabilities(
    case_ids: Sequence[str],
    probabilities: Sequence[Sequence[float]] | np.ndarray,
    labels: Sequence[int] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Average image probabilities per case. Returns (case_ids, case_probs, case_labels)."""
    probs = np.asarray(probabilities, dtype=np.float64)
    if probs.ndim != 2:
        raise ValueError("probabilities must be 2-D (n_images, n_classes)")
    labels_arr = np.asarray(labels, dtype=np.int64)
    if len(case_ids) != len(probs) or len(labels_arr) != len(probs):
        raise ValueError("case_ids, probabilities and labels must have equal length")

    sums: OrderedDict[str, np.ndarray] = OrderedDict()
    counts: OrderedDict[str, int] = OrderedDict()
    case_labels: dict[str, int] = {}
    for case_id, prob, label in zip(case_ids, probs, labels_arr, strict=True):
        if case_id in case_labels and case_labels[case_id] != int(label):
            raise ValueError(f"case {case_id} has inconsistent labels during aggregation")
        case_labels[case_id] = int(label)
        if case_id not in sums:
            sums[case_id] = np.zeros(probs.shape[1], dtype=np.float64)
            counts[case_id] = 0
        sums[case_id] += prob
        counts[case_id] += 1

    ordered_ids = np.array(list(sums.keys()))
    averaged = np.stack([sums[cid] / counts[cid] for cid in sums])
    ordered_labels = np.array([case_labels[cid] for cid in sums], dtype=np.int64)
    return ordered_ids, averaged, ordered_labels


def metrics_from_probabilities(
    probabilities: Sequence[Sequence[float]] | np.ndarray,
    labels: Sequence[int] | np.ndarray,
    class_names: Sequence[str] = ("other", "acne_related"),
) -> dict:
    probs = np.asarray(probabilities, dtype=np.float64)
    preds = probs.argmax(axis=1)
    return classification_metrics(labels, preds, class_names=class_names)
