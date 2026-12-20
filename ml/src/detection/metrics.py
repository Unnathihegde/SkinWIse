"""Single-class box matching and detection summary metrics."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

XYXY = tuple[float, float, float, float]


@dataclass(frozen=True)
class DetectionCounts:
    """Aggregated counts for one confidence threshold."""

    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float:
        denominator = self.true_positives + self.false_positives
        return self.true_positives / denominator if denominator else 0.0

    @property
    def recall(self) -> float:
        denominator = self.true_positives + self.false_negatives
        return self.true_positives / denominator if denominator else 0.0

    @property
    def f1(self) -> float:
        precision = self.precision
        recall = self.recall
        return (
            2.0 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )


def box_iou_xyxy(first: Sequence[float], second: Sequence[float]) -> float:
    """Intersection-over-union of two ``x1 y1 x2 y2`` boxes."""

    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if intersection <= 0.0:
        return 0.0
    area_first = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    area_second = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    union = area_first + area_second - intersection
    return intersection / union if union > 0.0 else 0.0


def match_image_predictions(
    predictions: Sequence[tuple[float, Sequence[float]]],
    ground_truth: Sequence[Sequence[float]],
    iou_threshold: float = 0.5,
) -> DetectionCounts:
    """Greedy confidence-ordered matching for one image at one threshold."""

    matched_gt: set[int] = set()
    true_positives = 0
    false_positives = 0
    for _, predicted_box in sorted(predictions, key=lambda item: item[0], reverse=True):
        best_iou = 0.0
        best_index: int | None = None
        for gt_index, gt_box in enumerate(ground_truth):
            if gt_index in matched_gt:
                continue
            iou = box_iou_xyxy(predicted_box, gt_box)
            if iou > best_iou:
                best_iou = iou
                best_index = gt_index
        if best_index is not None and best_iou >= iou_threshold:
            matched_gt.add(best_index)
            true_positives += 1
        else:
            false_positives += 1
    false_negatives = len(ground_truth) - len(matched_gt)
    return DetectionCounts(true_positives, false_positives, false_negatives)


def sum_counts(items: Sequence[DetectionCounts]) -> DetectionCounts:
    """Sum per-image detection counts."""

    return DetectionCounts(
        true_positives=sum(item.true_positives for item in items),
        false_positives=sum(item.false_positives for item in items),
        false_negatives=sum(item.false_negatives for item in items),
    )
