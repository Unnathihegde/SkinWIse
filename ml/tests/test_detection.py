"""Tests for YOLO detection label handling, dedup/splitting, and config rights."""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image

from ml.src.detection.evaluate import evaluate_detector
from ml.src.detection.labels import (
    Box,
    LabelValidationError,
    remap_boxes,
    validate_label_file,
)
from ml.src.detection.metrics import match_image_predictions
from ml.src.detection.prepare_data import (
    DetectionConfig,
    MissingApiKeyError,
    NoAcceptedSourcesError,
    SourceSpec,
    assert_no_cross_split_near_duplicates,
    deduplicate_candidates,
    load_config,
    mirror_invariant_hamming,
    prepare_detector,
    process_source,
    split_candidates,
)
from ml.src.detection.train import build_train_kwargs


def _write_labels(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _noise_image(path: Path, seed: int, size: tuple[int, int] = (64, 64)) -> None:
    rng = np.random.default_rng(seed)
    pixels = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels, mode="RGB").save(path, quality=95)


def _fixture_config(source_id: str = "synthetic_source", decision: str = "accepted") -> DetectionConfig:
    base = load_config()
    source = SourceSpec(
        id=source_id,
        detector="dark_circle",
        workspace="fixture",
        project="fixture",
        version=1,
        url="https://example.invalid/fixture",
        licence="CC BY 4.0",
        decision=decision,
        classes=("dark_circle", "Acne"),
        says_derived_from_acne04=False,
        provenance_assessment="synthetic pytest fixture",
        attribution="pytest fixture",
        images_reported=13,
    )
    return DetectionConfig(
        seed=base.seed,
        near_duplicate_hamming_threshold=base.near_duplicate_hamming_threshold,
        detectors=base.detectors,
        sources=(source,),
    )


def _build_fixture_source(root: Path) -> None:
    """Create a tiny YOLO export with distinct, exact, mirrored, and bad images."""

    images_dir = root / "train" / "images"
    labels_dir = root / "train" / "labels"
    root.mkdir(parents=True, exist_ok=True)
    (root / "data.yaml").write_text(
        yaml.safe_dump(
            {
                "train": "train/images",
                "val": "train/images",
                "names": {0: "dark_circle", 1: "Acne"},
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    for index in range(9):
        stem = f"distinct_{index:02d}"
        _noise_image(images_dir / f"{stem}.jpg", seed=100 + index)
        lines = ["0 0.500000 0.500000 0.250000 0.250000"]
        if index == 0:
            lines.append("1 0.200000 0.200000 0.100000 0.100000")
        _write_labels(labels_dir / f"{stem}.txt", lines)

    # Exact duplicate (same bytes and label).
    shutil.copy2(images_dir / "distinct_00.jpg", images_dir / "exact_copy.jpg")
    shutil.copy2(labels_dir / "distinct_00.txt", labels_dir / "exact_copy.txt")

    # Mirrored near-duplicate: same content horizontally reversed.
    with Image.open(images_dir / "distinct_01.jpg") as image:
        image.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(
            images_dir / "mirrored_copy.jpg", quality=95
        )
    _write_labels(
        labels_dir / "mirrored_copy.txt",
        ["0 0.500000 0.500000 0.250000 0.250000"],
    )

    # Image whose only box is a non-target class -> skipped after remapping.
    _noise_image(images_dir / "only_non_target.jpg", seed=900)
    _write_labels(
        labels_dir / "only_non_target.txt",
        ["1 0.500000 0.500000 0.200000 0.200000"],
    )

    # Invalid label file: out-of-range coordinate -> skipped by validation.
    _noise_image(images_dir / "invalid_label.jpg", seed=901)
    _write_labels(
        labels_dir / "invalid_label.txt",
        ["0 1.500000 0.500000 0.200000 0.200000"],
    )


def test_validate_label_file_accepts_valid_boxes(tmp_path):
    label = tmp_path / "ok.txt"
    _write_labels(label, ["0 0.5 0.5 0.2 0.4", "1 0.25 0.25 0.1 0.1"])
    boxes = validate_label_file(label, num_classes=2, image_size=(640, 480))
    assert boxes == [
        Box(0, 0.5, 0.5, 0.2, 0.4),
        Box(1, 0.25, 0.25, 0.1, 0.1),
    ]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "empty label file"),
        ("0 0.5 0.5 0.2\n", "expected 5 columns"),
        ("0 1.2 0.5 0.2 0.2\n", "must be in [0, 1]"),
        ("0 0.5 0.5 0 0.2\n", "degenerate"),
        ("0 0.5 0.5 0.2 0.0\n", "degenerate"),
        ("0 0.1 0.5 0.4 0.2\n", "outside the image"),
        ("0 -0.1 0.5 0.2 0.2\n", "must be in [0, 1]"),
        ("2 0.5 0.5 0.2 0.2\n", "outside [0, 1]"),
        ("1.0 0.5 0.5 0.2 0.2\n", "integer"),
        ("0 nan 0.5 0.2 0.2\n", "finite"),
        ("0 abc 0.5 0.2 0.2\n", "numbers"),
        ("0 0.5 0.5 0.001 0.001\n", "smaller than 1 pixel"),
    ],
)
def test_validate_label_file_rejects_invalid_boxes(tmp_path, content, message):
    label = tmp_path / "bad.txt"
    label.write_text(content, encoding="utf-8")
    with pytest.raises(LabelValidationError, match=re.escape(message)):
        validate_label_file(label, num_classes=2, image_size=(100, 100))


def test_validate_label_file_rejects_missing_file(tmp_path):
    with pytest.raises(LabelValidationError, match="missing label file"):
        validate_label_file(tmp_path / "missing.txt", num_classes=1)


def test_remap_merges_acne_classes_and_drops_non_target_dark_circle_boxes():
    config = load_config()
    acne = config.detectors["acne"]
    acne_names = [
        "blackheads",
        "dark spot",
        "nodules",
        "papules",
        "pustules",
        "whiteheads",
    ]
    acne_boxes = [Box(index, 0.5, 0.5, 0.2, 0.2) for index in range(6)]
    remapped, dropped = remap_boxes(
        acne_boxes, acne_names, acne.class_map, acne.target_class
    )
    assert dropped == 0
    assert len(remapped) == 6
    assert all(box.class_id == 0 for box in remapped)

    dark = config.detectors["dark_circle"]
    names = {0: "Puffy Eyes  - v3 Dark Circle", 1: "Acne", 2: "dark_circle"}
    boxes = [Box(0, 0.5, 0.5, 0.2, 0.2), Box(1, 0.4, 0.4, 0.1, 0.1), Box(2, 0.3, 0.3, 0.1, 0.1)]
    remapped, dropped = remap_boxes(boxes, names, dark.class_map, dark.target_class)
    assert dropped == 1
    assert [box.class_id for box in remapped] == [0, 0]
    assert [box.x_center for box in remapped] == [0.5, 0.3]


def test_remap_unknown_class_raises_instead_of_silently_dropping():
    config = load_config()
    dark = config.detectors["dark_circle"]
    with pytest.raises(ValueError, match="not listed in class_map"):
        remap_boxes(
            [Box(0, 0.5, 0.5, 0.2, 0.2)],
            ["brand_new_class"],
            dark.class_map,
            dark.target_class,
        )


def test_config_rejects_acne04_derived_acne_projects_and_accepts_dark_circles():
    config = load_config()
    acne_sources = [source for source in config.sources if source.detector == "acne"]
    assert {source.id for source in acne_sources} == {
        "acne-detection-zukbx",
        "acne-detection-v1",
    }
    assert all(source.decision == "rejected" for source in acne_sources)
    dark_sources = [
        source for source in config.sources if source.detector == "dark_circle"
    ]
    assert {source.id for source in dark_sources} == {
        "darkcircle-c2czb",
        "dark-circles-19mqw",
    }
    assert all(source.decision == "accepted" for source in dark_sources)
    assert config.seed == 42


def test_acne_prepare_reports_no_accepted_sources_and_removes_stale_output(
    tmp_path,
):
    out_dir = tmp_path / "prepared"
    stale_dataset = out_dir / "acne" / "images" / "train"
    stale_dataset.mkdir(parents=True)
    stale_yaml = out_dir / "data_acne.yaml"
    stale_yaml.write_text("stale: true\n", encoding="utf-8")
    with pytest.raises(NoAcceptedSourcesError, match="no accepted sources"):
        prepare_detector("acne", load_config(), out_dir=out_dir)
    assert not stale_yaml.exists()
    assert not (out_dir / "acne").exists()


def test_missing_api_key_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv("ROBOFLOW_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError, match="ROBOFLOW_API_KEY"):
        prepare_detector(
            "dark_circle",
            _fixture_config(),
            out_dir=tmp_path / "out",
            raw_dir=tmp_path / "raw",
        )


def test_process_source_validates_and_remaps(tmp_path):
    source_root = tmp_path / "source"
    _build_fixture_source(source_root)
    config = _fixture_config()
    source = config.sources[0]
    candidates, summary = process_source(
        source, source_root, config.detectors["dark_circle"]
    )
    assert summary["images_found"] == 13
    assert summary["valid_images"] == 11
    assert summary["skipped_invalid_label"] == 1
    assert summary["skipped_no_target_boxes"] == 1
    assert summary["dropped_non_target_boxes"] == 3
    assert len(candidates) == 11
    assert all(box.class_id == 0 for candidate in candidates for box in candidate.boxes)


def test_dedup_removes_exact_and_mirror_near_duplicates(tmp_path):
    source_root = tmp_path / "source"
    _build_fixture_source(source_root)
    config = _fixture_config()
    candidates, _ = process_source(
        config.sources[0], source_root, config.detectors["dark_circle"]
    )
    deduped, stats = deduplicate_candidates(
        candidates, config.near_duplicate_hamming_threshold
    )
    assert stats == {
        "before_dedup": 11,
        "exact_duplicates_removed": 1,
        "near_duplicates_removed": 1,
        "after_dedup": 9,
    }
    assert len(deduped) == 9

    # Precondition for the leak check: remaining images are far apart.
    for first_index, first in enumerate(deduped):
        for second in deduped[first_index + 1 :]:
            assert (
                mirror_invariant_hamming(first, second)
                > config.near_duplicate_hamming_threshold
            )


def test_split_has_no_near_copy_leak_and_is_deterministic(tmp_path):
    source_root = tmp_path / "source"
    _build_fixture_source(source_root)
    config = _fixture_config()
    candidates, _ = process_source(
        config.sources[0], source_root, config.detectors["dark_circle"]
    )
    deduped, _ = deduplicate_candidates(
        candidates, config.near_duplicate_hamming_threshold
    )
    first = split_candidates(deduped, seed=42)
    second = split_candidates(list(reversed(deduped)), seed=42)
    assert {
        split: sorted(item.relative_path for item in items)
        for split, items in first.items()
    } == {
        split: sorted(item.relative_path for item in items)
        for split, items in second.items()
    }
    assert {split: len(items) for split, items in first.items()} == {
        "train": 7,
        "val": 1,
        "test": 1,
    }
    assert_no_cross_split_near_duplicates(
        first, config.near_duplicate_hamming_threshold
    )
    all_paths = [
        item.relative_path for items in first.values() for item in items
    ]
    assert len(all_paths) == len(set(all_paths)) == 9

    # Every cross-split pair is farther apart than the near-dup threshold.
    for first_split in ("train", "val"):
        for second_split in ("val", "test"):
            if first_split == second_split:
                continue
            for first_item in first[first_split]:
                for second_item in first[second_split]:
                    assert (
                        mirror_invariant_hamming(first_item, second_item)
                        > config.near_duplicate_hamming_threshold
                    )


def test_prepare_detector_writes_yolo_dataset_and_yaml(tmp_path):
    source_root = tmp_path / "raw" / "synthetic_source"
    _build_fixture_source(source_root)
    out_dir = tmp_path / "prepared"
    config = _fixture_config()
    result = prepare_detector(
        "dark_circle",
        config,
        out_dir=out_dir,
        raw_dir=tmp_path / "raw",
    )
    yaml_path = out_dir / "data_dark_circle.yaml"
    assert result.yaml_path == yaml_path
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    assert data["nc"] == 1
    assert data["names"] == ["dark_circle"]
    assert Path(data["path"]) == (out_dir / "dark_circle").resolve()
    for split, expected_count in {"train": 7, "val": 1, "test": 1}.items():
        images = sorted((out_dir / "dark_circle" / "images" / split).glob("*.jpg"))
        labels = sorted((out_dir / "dark_circle" / "labels" / split).glob("*.txt"))
        assert len(images) == len(labels) == expected_count
        for label in labels:
            boxes = validate_label_file(label, num_classes=1)
            assert boxes and all(box.class_id == 0 for box in boxes)

    manifest_text = (out_dir / "dark_circle" / "manifest.csv").read_text(
        encoding="utf-8"
    )
    assert "synthetic_source" in manifest_text
    report = json.loads(
        (out_dir / "reports" / "dark_circle_prepare.json").read_text(
            encoding="utf-8"
        )
    )
    assert report["dedup"] == {
        "before_dedup": 11,
        "exact_duplicates_removed": 1,
        "near_duplicates_removed": 1,
        "after_dedup": 9,
    }
    assert report["splits"] == {"train": 7, "val": 1, "test": 1}

    # Deterministic split assignment across a second preparation run.
    second_out = tmp_path / "prepared_second"
    prepare_detector(
        "dark_circle", config, out_dir=second_out, raw_dir=tmp_path / "raw"
    )

    def split_by_sha(manifest_path: Path) -> dict[str, str]:
        with manifest_path.open(encoding="utf-8", newline="") as handle:
            return {
                row["sha256"]: row["split"] for row in csv.DictReader(handle)
            }

    first_splits = split_by_sha(out_dir / "dark_circle" / "manifest.csv")
    second_splits = split_by_sha(second_out / "dark_circle" / "manifest.csv")
    assert len(first_splits) == len(second_splits) == 9
    assert first_splits == second_splits


def test_train_kwargs_use_required_skin_safe_augmentation(tmp_path):
    data_yaml = tmp_path / "data.yaml"
    data_yaml.write_text("names: [acne]\n", encoding="utf-8")
    kwargs = build_train_kwargs(
        data=data_yaml,
        epochs=3,
        batch=8,
        project=tmp_path / "run",
        name="smoke",
    )
    assert kwargs["epochs"] == 3
    assert kwargs["batch"] == 8
    assert kwargs["imgsz"] == 640
    assert kwargs["seed"] == 42
    assert kwargs["deterministic"] is True
    assert kwargs["pretrained"] is True
    assert kwargs["hsv_h"] == 0.0
    assert kwargs["fliplr"] == 0.5
    assert kwargs["flipud"] == 0.0


def test_evaluate_requires_test_split_and_single_class(tmp_path):
    weights = tmp_path / "fake.pt"
    weights.write_bytes(b"not-a-real-checkpoint")
    image_dir = tmp_path / "dataset" / "images" / "val"
    image_dir.mkdir(parents=True)
    data = {
        "path": str(tmp_path / "dataset"),
        "train": "images/val",
        "val": "images/val",
        "nc": 1,
        "names": ["dark_circle"],
    }
    data_yaml = tmp_path / "data_no_test.yaml"
    data_yaml.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="no 'test' split"):
        evaluate_detector(data=data_yaml, weights=weights)

    multi = {
        "path": str(tmp_path / "dataset"),
        "train": "images/val",
        "val": "images/val",
        "test": "images/val",
        "nc": 2,
        "names": ["dark_circle", "acne"],
    }
    multi_yaml = tmp_path / "data_multi.yaml"
    multi_yaml.write_text(yaml.safe_dump(multi), encoding="utf-8")
    with pytest.raises(ValueError, match="single-class"):
        evaluate_detector(data=multi_yaml, weights=weights)


def test_matching_counts_false_positives_and_false_negatives():
    ground_truth = [(0.0, 0.0, 10.0, 10.0), (20.0, 20.0, 30.0, 30.0)]
    predictions = [
        (0.9, (0.0, 0.0, 10.0, 10.0)),
        (0.8, (50.0, 50.0, 60.0, 60.0)),
    ]
    counts = match_image_predictions(predictions, ground_truth, iou_threshold=0.5)
    assert counts.true_positives == 1
    assert counts.false_positives == 1
    assert counts.false_negatives == 1
    assert counts.precision == pytest.approx(0.5)
    assert counts.recall == pytest.approx(0.5)
    assert counts.f1 == pytest.approx(0.5)
