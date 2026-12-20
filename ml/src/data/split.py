"""Deterministic grouped train/validation/test splitting.

All images belonging to one case (group) are assigned to exactly one split.
Groups with missing IDs or inconsistent labels are rejected explicitly.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

SPLIT_NAMES = ("train", "val", "test")


@dataclass(frozen=True)
class GroupRecord:
    """One image-level row, reduced to what the splitter needs."""

    case_id: str | None
    label: int


def validate_groups(records: Iterable[GroupRecord]) -> dict[str, int]:
    """Collapse image rows into one label per case, rejecting bad groups.

    Raises:
        ValueError: if a case ID is missing/blank, a label is not 0/1, or a
            case contains images with different labels.
    """
    group_labels: dict[str, int] = {}
    for index, record in enumerate(records):
        case_id = record.case_id
        if case_id is None or not str(case_id).strip():
            raise ValueError(f"row {index}: missing case_id; cannot assign a group safely")
        case_id = str(case_id).strip()
        label = record.label
        if label not in (0, 1):
            raise ValueError(f"case {case_id}: label must be 0 or 1, got {label!r}")
        if case_id in group_labels and group_labels[case_id] != label:
            raise ValueError(
                f"case {case_id}: inconsistent labels "
                f"{group_labels[case_id]} and {label}; rejecting group"
            )
        group_labels[case_id] = int(label)
    if not group_labels:
        raise ValueError("no groups to split")
    return group_labels


def _allocate(count: int, fractions: Sequence[float]) -> list[int]:
    """Largest-remainder allocation; guarantees at least one group per split when possible."""
    raw = [count * fraction for fraction in fractions]
    counts = [int(value) for value in raw]
    remainder = count - sum(counts)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - counts[i], -i), reverse=True)
    for i in range(remainder):
        counts[order[i % len(order)]] += 1
    if count >= len(fractions):
        for i, value in enumerate(counts):
            if value == 0:
                donor = max(range(len(counts)), key=lambda j: counts[j])
                counts[donor] -= 1
                counts[i] += 1
    else:
        # Too few groups to populate every split: keep them in train.
        counts = [count, 0, 0]
    return counts


def split_by_group(
    records: Iterable[GroupRecord],
    seed: int = 42,
    fractions: Sequence[float] = (0.7, 0.15, 0.15),
) -> dict[str, str]:
    """Stratified grouped split keyed by case_id.

    Deterministic for a given (records, seed, fractions): groups are sorted by
    ID, shuffled with ``random.Random(seed)`` within each class, then allocated.
    """
    if len(fractions) != len(SPLIT_NAMES):
        raise ValueError(f"fractions must have {len(SPLIT_NAMES)} values")
    if any(f <= 0 for f in fractions) or abs(sum(fractions) - 1.0) > 1e-6:
        raise ValueError("fractions must be positive and sum to 1")

    group_labels = validate_groups(records)
    by_label: dict[int, list[str]] = defaultdict(list)
    for case_id, label in group_labels.items():
        by_label[label].append(case_id)

    rng = random.Random(seed)
    assignment: dict[str, str] = {}
    for label in sorted(by_label):
        case_ids = sorted(by_label[label])
        rng.shuffle(case_ids)
        counts = _allocate(len(case_ids), fractions)
        start = 0
        for split_name, count in zip(SPLIT_NAMES, counts, strict=True):
            for case_id in case_ids[start : start + count]:
                assignment[case_id] = split_name
            start += count
    return dict(sorted(assignment.items()))


def split_groups(split_map: Mapping[str, str]) -> dict[str, set[str]]:
    """Return the set of case IDs per split (useful for leak checks)."""
    groups: dict[str, set[str]] = {name: set() for name in SPLIT_NAMES}
    for case_id, split_name in split_map.items():
        if split_name not in groups:
            raise ValueError(f"unknown split {split_name!r} for case {case_id}")
        groups[split_name].add(case_id)
    return groups
