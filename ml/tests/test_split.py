"""Tests for the deterministic grouped splitter."""

import pytest

from ml.src.data.split import GroupRecord, split_by_group, split_groups


def _records(n_cases=120, positives_every=5):
    records = []
    for i in range(n_cases):
        label = 1 if i % positives_every == 0 else 0
        case_id = f"case_{i:04d}"
        records.append(GroupRecord(case_id=case_id, label=label))
        records.append(GroupRecord(case_id=case_id, label=label))
    return records


def test_no_group_leakage():
    records = _records()
    split_map = split_by_group(records, seed=42)
    groups = split_groups(split_map)
    assert set(split_map) == {record.case_id for record in records}
    # Every case appears in exactly one split and the split sets are disjoint.
    assert groups["train"].isdisjoint(groups["val"])
    assert groups["train"].isdisjoint(groups["test"])
    assert groups["val"].isdisjoint(groups["test"])
    assert len(groups["train"]) + len(groups["val"]) + len(groups["test"]) == len(split_map)
    # Image-level rows of a case all map to the same split.
    by_case = {}
    for record in records:
        by_case.setdefault(record.case_id, set()).add(split_map[record.case_id])
    assert all(len(splits) == 1 for splits in by_case.values())


def test_split_is_deterministic_and_seed_sensitive():
    records = _records()
    first = split_by_group(records, seed=42)
    second = split_by_group(list(reversed(records)), seed=42)
    assert first == second
    other_seed = split_by_group(records, seed=7)
    assert other_seed != first


def test_stratified_proportions_and_both_classes():
    records = _records(n_cases=200, positives_every=5)
    split_map = split_by_group(records, seed=42)
    groups = split_groups(split_map)
    assert len(groups["train"]) == 140
    assert len(groups["val"]) == 30
    assert len(groups["test"]) == 30
    labels = {record.case_id: record.label for record in records}
    for name in ("train", "val", "test"):
        assert {labels[case_id] for case_id in groups[name]} == {0, 1}


def test_mixed_label_group_is_rejected():
    records = [
        GroupRecord(case_id="case_a", label=0),
        GroupRecord(case_id="case_a", label=1),
        GroupRecord(case_id="case_b", label=0),
    ]
    with pytest.raises(ValueError, match="inconsistent labels"):
        split_by_group(records)


@pytest.mark.parametrize("bad_id", [None, "", "   "])
def test_missing_case_id_is_rejected(bad_id):
    records = [
        GroupRecord(case_id="case_ok", label=0),
        GroupRecord(case_id=bad_id, label=1),
    ]
    with pytest.raises(ValueError, match="missing case_id"):
        split_by_group(records)


def test_invalid_label_and_fractions_and_empty_input():
    with pytest.raises(ValueError, match="label must be 0 or 1"):
        split_by_group([GroupRecord(case_id="c", label=2)])
    with pytest.raises(ValueError, match="sum to 1"):
        split_by_group(_records(10), fractions=(0.5, 0.5, 0.5))
    with pytest.raises(ValueError, match="no groups"):
        split_by_group([])


def test_tiny_dataset_keeps_all_groups_in_train():
    records = [GroupRecord(case_id="a", label=0), GroupRecord(case_id="b", label=1)]
    split_map = split_by_group(records)
    assert set(split_map.values()) == {"train"}
