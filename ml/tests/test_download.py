"""Tests for the SCIN label rule and deterministic subset selection."""

import pytest

from ml.scripts.download_scin import derive_label, select_cases


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("['Acne', 'Folliculitis']", 1),
        ("['Acne keloidalis']", 1),
        ("['Folliculitis decalvans', 'Eczema']", 1),
        ("['Rosacea']", 1),
        ("['Perioral Dermatitis']", 1),
        ("['Eczema', 'Psoriasis']", 0),
        ("[]", None),
        (None, None),
    ],
)
def test_derive_label(raw, expected):
    assert derive_label(raw) == expected


def test_select_cases_is_deterministic_and_stratified():
    records = [
        {"case_id": f"case_{i:03d}", "label": 1 if i % 4 == 0 else 0} for i in range(100)
    ]
    first = select_cases(records, max_cases=40, seed=42)
    second = select_cases(list(reversed(records)), max_cases=40, seed=42)
    assert [r["case_id"] for r in first] == [r["case_id"] for r in second]
    assert len(first) == 40
    assert sum(r["label"] for r in first) == 10  # 25% prevalence preserved
    assert [r["case_id"] for r in first] == sorted(r["case_id"] for r in first)


def test_select_cases_rejects_non_positive_cap():
    with pytest.raises(ValueError, match="positive"):
        select_cases([{"case_id": "a", "label": 0}], max_cases=0, seed=42)
