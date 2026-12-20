"""Download, validate, deduplicate, and split SkinWise detection datasets.

Run from the repository root:
    python -m ml.src.detection.prepare_data --config ml/configs/detection_sources.yaml

Accepted Roboflow Universe sources are downloaded in YOLOv8 format with the
``roboflow`` package using ``ROBOFLOW_API_KEY`` from the environment. Both
detectors get separate datasets:
  * acne        -> single class "acne" (all acne lesion labels merged)
  * dark_circle -> single class "dark_circle" (other classes dropped)
Only sources marked ``decision: accepted`` in the config are downloaded. All
label files are validated before remapping; exact and perceptual near-duplicates
(mirror-invariant dHash) are removed before deterministic seeded splitting.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from ml.src.detection.labels import (
    Box,
    LabelValidationError,
    format_label_boxes,
    normalize_class_name,
    remap_boxes,
    validate_label_file,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = REPO_ROOT / "ml" / "configs" / "detection_sources.yaml"
DEFAULT_OUT_DIR = REPO_ROOT / "ml" / "datasets" / "detection"
DEFAULT_SPLIT_FRACTIONS = (0.7, 0.15, 0.15)
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SPLIT_NAMES = ("train", "val", "test")


class NoAcceptedSourcesError(RuntimeError):
    """Raised when every configured source for a detector was rejected."""


class MissingApiKeyError(RuntimeError):
    """Raised when a download is needed but ROBOFLOW_API_KEY is absent."""


@dataclass(frozen=True)
class DetectorSpec:
    name: str
    target_class: str
    class_map: Mapping[str, str | None]


@dataclass(frozen=True)
class SourceSpec:
    id: str
    detector: str
    workspace: str
    project: str
    version: int
    url: str
    licence: str
    decision: str
    classes: tuple[str, ...]
    says_derived_from_acne04: bool
    provenance_assessment: str
    attribution: str
    images_reported: int | None = None
    version_images_reported: int | None = None


@dataclass(frozen=True)
class DetectionConfig:
    seed: int
    near_duplicate_hamming_threshold: int
    detectors: Mapping[str, DetectorSpec]
    sources: tuple[SourceSpec, ...]


@dataclass(frozen=True)
class Candidate:
    source: SourceSpec
    image_path: Path
    relative_path: str
    boxes: tuple[Box, ...]
    sha256: str
    phash: int
    flip_phash: int


@dataclass(frozen=True)
class PrepareResult:
    detector: str
    yaml_path: Path
    stats: Mapping[str, Any]


def _require_mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{context} must be a mapping")
    return value


def _normalize_class_map(raw_map: Any, context: str) -> dict[str, str | None]:
    mapping = _require_mapping(raw_map, context)
    normalized: dict[str, str | None] = {}
    for raw_name, mapped in mapping.items():
        key = normalize_class_name(str(raw_name))
        if not key:
            raise ValueError(f"{context} has an empty class name")
        if mapped is None:
            normalized[key] = None
        else:
            normalized[key] = normalize_class_name(str(mapped))
    return normalized


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> DetectionConfig:
    """Load and validate the detection sources configuration."""

    config_path = Path(path)
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    root = _require_mapping(raw, str(config_path))
    seed = int(root.get("seed", 42))
    threshold = int(root.get("near_duplicate_hamming_threshold", 6))
    if threshold < 0 or threshold > 64:
        raise ValueError("near_duplicate_hamming_threshold must be within 0..64")

    detectors_raw = _require_mapping(root.get("detectors"), "detectors")
    detectors: dict[str, DetectorSpec] = {}
    for name, raw_spec in detectors_raw.items():
        spec = _require_mapping(raw_spec, f"detectors.{name}")
        target_class = normalize_class_name(str(spec.get("target_class", "")))
        if not target_class:
            raise ValueError(f"detectors.{name}.target_class is required")
        class_map = _normalize_class_map(
            spec.get("class_map"), f"detectors.{name}.class_map"
        )
        if target_class not in set(class_map.values()):
            raise ValueError(
                f"detectors.{name}.class_map must map at least one class to {target_class!r}"
            )
        for raw_name, mapped in class_map.items():
            if mapped is not None and mapped != target_class:
                raise ValueError(
                    f"detectors.{name}.class_map maps {raw_name!r} to {mapped!r}; "
                    f"only {target_class!r} or null is allowed"
                )
        detectors[str(name)] = DetectorSpec(str(name), target_class, class_map)

    sources_raw = root.get("sources")
    if not isinstance(sources_raw, list) or not sources_raw:
        raise ValueError("sources must be a non-empty list")
    sources: list[SourceSpec] = []
    seen_ids: set[str] = set()
    for index, raw_source in enumerate(sources_raw):
        source = _require_mapping(raw_source, f"sources[{index}]")
        source_id = str(source.get("id", "")).strip()
        if not source_id:
            raise ValueError(f"sources[{index}].id is required")
        if source_id in seen_ids:
            raise ValueError(f"duplicate source id: {source_id}")
        seen_ids.add(source_id)
        detector = str(source.get("detector", "")).strip()
        if detector not in detectors:
            raise ValueError(f"source {source_id} references unknown detector {detector!r}")
        decision = str(source.get("decision", "")).strip().lower()
        if decision not in {"accepted", "rejected"}:
            raise ValueError(f"source {source_id} decision must be accepted or rejected")
        classes_raw = source.get("classes") or []
        if not isinstance(classes_raw, list) or not classes_raw:
            raise ValueError(f"source {source_id} classes must be a non-empty list")
        classes = tuple(str(item) for item in classes_raw)
        if decision == "accepted":
            detector_spec = detectors[detector]
            for class_name in classes:
                if normalize_class_name(class_name) not in detector_spec.class_map:
                    raise ValueError(
                        f"source {source_id} class {class_name!r} is missing from "
                        f"detector {detector!r} class_map"
                    )
        for key in ("workspace", "project", "url", "licence"):
            if not str(source.get(key, "")).strip():
                raise ValueError(f"source {source_id} is missing {key}")
        try:
            version = int(source.get("version"))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"source {source_id} version must be an integer") from exc
        attribution = str(source.get("attribution") or "")
        sources.append(
            SourceSpec(
                id=source_id,
                detector=detector,
                workspace=str(source["workspace"]).strip(),
                project=str(source["project"]).strip(),
                version=version,
                url=str(source["url"]).strip(),
                licence=str(source["licence"]).strip(),
                decision=decision,
                classes=classes,
                says_derived_from_acne04=bool(
                    source.get("says_derived_from_acne04", False)
                ),
                provenance_assessment=str(source.get("provenance_assessment") or ""),
                attribution=attribution,
                images_reported=(
                    int(source["images_reported"])
                    if source.get("images_reported") is not None
                    else None
                ),
                version_images_reported=(
                    int(source["version_images_reported"])
                    if source.get("version_images_reported") is not None
                    else None
                ),
            )
        )
    return DetectionConfig(seed, threshold, detectors, tuple(sources))


def _find_source_yaml(root: Path) -> Path:
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"source directory does not exist: {root}")
    candidates: list[Path] = []
    for name in ("data.yaml", "data.yml"):
        candidate = root / name
        if candidate.is_file():
            candidates.append(candidate)
    candidates.extend(sorted(root.glob("*.yaml")))
    candidates.extend(sorted(root.glob("*.yml")))
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        try:
            data = yaml.safe_load(candidate.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            continue
        if isinstance(data, dict) and "names" in data:
            return candidate
    raise FileNotFoundError(f"no YOLO data yaml with 'names' found in {root}")


def _read_class_names(source_yaml: Path) -> dict[int, str]:
    data = yaml.safe_load(Path(source_yaml).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "names" not in data:
        raise ValueError(f"{source_yaml}: missing 'names'")
    names = data["names"]
    if isinstance(names, dict):
        return {int(key): str(value) for key, value in names.items()}
    if isinstance(names, list):
        return {index: str(value) for index, value in enumerate(names)}
    raise ValueError(f"{source_yaml}: 'names' must be a list or mapping")


def iter_image_label_pairs(root: Path | str) -> list[tuple[Path, Path]]:
    """Find image files and their sibling YOLO label paths under a source root."""

    root_path = Path(root)
    pairs: list[tuple[Path, Path]] = []
    for image_path in sorted(root_path.rglob("*")):
        if not image_path.is_file():
            continue
        if image_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        relative_parts = image_path.relative_to(root_path).parts
        images_index: int | None = None
        for index in range(len(relative_parts) - 2, -1, -1):
            if relative_parts[index].lower() == "images":
                images_index = index
                break
        if images_index is None:
            label_relative = Path("labels") / image_path.relative_to(root_path)
        else:
            label_parts = (
                list(relative_parts[:images_index])
                + ["labels"]
                + list(relative_parts[images_index + 1 :])
            )
            label_relative = Path(*label_parts)
        label_path = (root_path / label_relative).with_suffix(".txt")
        pairs.append((image_path, label_path))
    return pairs


def dhash_image(image: Image.Image, hash_size: int = 8) -> int:
    """Compute a 64-bit difference hash from a 9x8 grayscale resize."""

    gray = image.convert("L").resize(
        (hash_size + 1, hash_size), Image.Resampling.LANCZOS
    )
    pixels = gray.tobytes()
    stride = hash_size + 1
    bits = 0
    for row in range(hash_size):
        offset = row * stride
        for column in range(hash_size):
            bits = (bits << 1) | int(
                pixels[offset + column] > pixels[offset + column + 1]
            )
    return bits


def perceptual_hashes(image: Image.Image) -> tuple[int, int]:
    """Return ``(hash, horizontally_flipped_hash)`` for mirror-invariant matching."""

    first = dhash_image(image)
    second = dhash_image(image.transpose(Image.Transpose.FLIP_LEFT_RIGHT))
    return first, second


def mirror_invariant_hamming(first: Candidate, second: Candidate) -> int:
    """Minimum dHash Hamming distance over original/mirrored orientations."""

    return min(
        (first.phash ^ second.phash).bit_count(),
        (first.phash ^ second.flip_phash).bit_count(),
        (first.flip_phash ^ second.phash).bit_count(),
        (first.flip_phash ^ second.flip_phash).bit_count(),
    )


def process_source(
    source: SourceSpec,
    source_root: Path | str,
    detector: DetectorSpec,
) -> tuple[list[Candidate], dict[str, Any]]:
    """Validate and remap every image/label pair in one downloaded export."""

    root = Path(source_root)
    source_yaml = _find_source_yaml(root)
    class_names = _read_class_names(source_yaml)
    pairs = iter_image_label_pairs(root)
    stats: Counter[str] = Counter()
    sample_errors: list[str] = []
    candidates: list[Candidate] = []
    stats["images_found"] = len(pairs)

    for image_path, label_path in pairs:
        relative = image_path.relative_to(root).as_posix()
        try:
            with Image.open(image_path) as image:
                image.load()
                image_size = image.size
                phash, flip_phash = perceptual_hashes(image)
        except Exception as exc:  # noqa: BLE001 - corrupt/unreadable image files are skipped
            stats["skipped_unreadable_image"] += 1
            if len(sample_errors) < 5:
                sample_errors.append(f"{relative}: unreadable image ({exc})")
            continue

        try:
            source_boxes = validate_label_file(
                label_path,
                num_classes=len(class_names),
                image_size=image_size,
            )
        except LabelValidationError as exc:
            stats["skipped_invalid_label"] += 1
            if len(sample_errors) < 5:
                sample_errors.append(f"{relative}: {exc}")
            continue

        try:
            remapped_boxes, dropped = remap_boxes(
                source_boxes,
                class_names,
                detector.class_map,
                detector.target_class,
            )
        except ValueError as exc:
            raise RuntimeError(f"source {source.id}: {exc}") from exc
        stats["dropped_non_target_boxes"] += dropped
        if not remapped_boxes:
            stats["skipped_no_target_boxes"] += 1
            continue

        sha256 = hashlib.sha256(image_path.read_bytes()).hexdigest()
        candidates.append(
            Candidate(
                source=source,
                image_path=image_path,
                relative_path=relative,
                boxes=tuple(remapped_boxes),
                sha256=sha256,
                phash=phash,
                flip_phash=flip_phash,
            )
        )
        stats["valid_images"] += 1

    summary: dict[str, Any] = {
        "source_id": source.id,
        "source_url": source.url,
        "class_names": [class_names[key] for key in sorted(class_names)],
        "images_found": len(pairs),
        "valid_images": 0,
        "skipped_unreadable_image": 0,
        "skipped_invalid_label": 0,
        "skipped_no_target_boxes": 0,
        "dropped_non_target_boxes": 0,
    }
    summary.update(stats)
    summary["sample_errors"] = sample_errors
    return candidates, summary


def deduplicate_candidates(
    candidates: Sequence[Candidate],
    threshold: int,
) -> tuple[list[Candidate], dict[str, int]]:
    """Remove exact duplicates, then perceptual near-duplicate clusters.

    A cluster keeps the lexicographically first ``(source id, relative path)``
    candidate so results are deterministic.
    """

    ordered = sorted(candidates, key=lambda item: (item.source.id, item.relative_path))
    seen_sha: set[str] = set()
    unique_bytes: list[Candidate] = []
    exact_removed = 0
    for candidate in ordered:
        if candidate.sha256 in seen_sha:
            exact_removed += 1
            continue
        seen_sha.add(candidate.sha256)
        unique_bytes.append(candidate)

    count = len(unique_bytes)
    parent = list(range(count))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(first_index: int, second_index: int) -> None:
        first_root = find(first_index)
        second_root = find(second_index)
        if first_root != second_root:
            parent[second_root] = first_root

    for first_index in range(count):
        first = unique_bytes[first_index]
        for second_index in range(first_index + 1, count):
            if mirror_invariant_hamming(first, unique_bytes[second_index]) <= threshold:
                union(first_index, second_index)

    clusters: dict[int, list[int]] = defaultdict(list)
    for index in range(count):
        clusters[find(index)].append(index)

    kept_indices: list[int] = []
    near_removed = 0
    for indices in clusters.values():
        kept_indices.append(min(indices))
        near_removed += len(indices) - 1
    kept = [unique_bytes[index] for index in sorted(kept_indices)]
    return kept, {
        "before_dedup": len(candidates),
        "exact_duplicates_removed": exact_removed,
        "near_duplicates_removed": near_removed,
        "after_dedup": len(kept),
    }


def _allocate_split_sizes(count: int) -> tuple[int, int, int]:
    if count <= 0:
        return 0, 0, 0
    if count == 1:
        return 1, 0, 0
    n_val = max(1, round(count * DEFAULT_SPLIT_FRACTIONS[1]))
    n_test = (
        max(1, round(count * DEFAULT_SPLIT_FRACTIONS[2])) if count >= 3 else 0
    )
    n_train = count - n_val - n_test
    n_train = max(n_train, 1)
    return n_train, n_val, n_test


def split_candidates(
    candidates: Sequence[Candidate],
    seed: int,
    fractions: tuple[float, float, float] = DEFAULT_SPLIT_FRACTIONS,
) -> dict[str, list[Candidate]]:
    """Deterministically split deduplicated candidates, stratified by source."""

    if abs(sum(fractions) - 1.0) > 1e-9:
        raise ValueError("split fractions must sum to 1")
    if fractions[0] <= 0 or fractions[1] < 0 or fractions[2] < 0:
        raise ValueError("invalid split fractions")
    rng = random.Random(seed)
    by_source: dict[str, list[Candidate]] = defaultdict(list)
    for candidate in candidates:
        by_source[candidate.source.id].append(candidate)

    splits: dict[str, list[Candidate]] = {name: [] for name in SPLIT_NAMES}
    for source_id in sorted(by_source):
        group = sorted(
            by_source[source_id],
            key=lambda item: (item.source.id, item.relative_path),
        )
        rng.shuffle(group)
        n_train, n_val, n_test = _allocate_split_sizes(len(group))
        splits["train"].extend(group[:n_train])
        splits["val"].extend(group[n_train : n_train + n_val])
        splits["test"].extend(group[n_train + n_val : n_train + n_val + n_test])
    return splits


def assert_no_cross_split_near_duplicates(
    splits: Mapping[str, Sequence[Candidate]],
    threshold: int,
) -> None:
    """Defensive check that near-copies never cross split boundaries."""

    for first_index, first_split in enumerate(SPLIT_NAMES):
        for second_split in SPLIT_NAMES[first_index + 1 :]:
            for first in splits.get(first_split, []):
                for second in splits.get(second_split, []):
                    distance = mirror_invariant_hamming(first, second)
                    if distance <= threshold:
                        raise RuntimeError(
                            "near-duplicate leak across splits: "
                            f"{first.source.id}/{first.relative_path} vs "
                            f"{second.source.id}/{second.relative_path} "
                            f"(hamming distance {distance} <= {threshold})"
                        )


def _remove_prepared_dataset(detector: str, out_dir: Path) -> None:
    dataset_root = out_dir / detector
    if dataset_root.exists():
        shutil.rmtree(dataset_root)
    yaml_path = out_dir / f"data_{detector}.yaml"
    if yaml_path.exists():
        yaml_path.unlink()


def download_source(
    source: SourceSpec,
    raw_dir: Path,
    api_key: str,
) -> Path:
    """Download one Roboflow source in YOLOv8 format (or reuse a cached export)."""

    destination = raw_dir / source.id
    if destination.is_dir():
        try:
            _find_source_yaml(destination)
            print(f"[download] {source.id}: using cached export at {destination}", flush=True)
            return destination
        except FileNotFoundError:
            shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(
        f"[download] {source.id}: Roboflow workspace={source.workspace} "
        f"project={source.project} version={source.version} format=yolov8",
        flush=True,
    )
    try:
        from roboflow import Roboflow
    except ImportError as exc:
        raise RuntimeError("roboflow package is not installed; install requirements-ml.txt") from exc
    try:
        client = Roboflow(api_key=api_key)
        project = client.workspace(source.workspace).project(source.project)
        version = project.version(source.version)
        dataset = version.download(
            "yolov8", location=str(destination), overwrite=False
        )
    except Exception as exc:
        raise RuntimeError(f"Roboflow download failed for {source.id}: {exc}") from exc
    root = Path(getattr(dataset, "location", destination))
    if not root.is_dir():
        root = destination
    _find_source_yaml(root)
    return root


def write_dataset(
    detector: str,
    detector_spec: DetectorSpec,
    splits: Mapping[str, Sequence[Candidate]],
    out_dir: Path,
) -> tuple[Path, Path]:
    """Write images/labels in YOLO layout plus data_<detector>.yaml and manifest."""

    dataset_root = out_dir / detector
    if dataset_root.exists():
        shutil.rmtree(dataset_root)
    for split in SPLIT_NAMES:
        (dataset_root / "images" / split).mkdir(parents=True, exist_ok=True)
        (dataset_root / "labels" / split).mkdir(parents=True, exist_ok=True)

    manifest_rows: list[dict[str, str | int]] = []
    index = 0
    for split in SPLIT_NAMES:
        for candidate in sorted(
            splits.get(split, []),
            key=lambda item: (item.source.id, item.relative_path),
        ):
            suffix = candidate.image_path.suffix.lower()
            filename = f"{candidate.source.id}__{index:06d}{suffix}"
            destination_image = dataset_root / "images" / split / filename
            destination_label = (
                dataset_root / "labels" / split / f"{Path(filename).stem}.txt"
            )
            shutil.copy2(candidate.image_path, destination_image)
            destination_label.write_text(
                format_label_boxes(candidate.boxes), encoding="utf-8"
            )
            boxes_text = ";".join(
                f"{box.x_center:.6f} {box.y_center:.6f} {box.width:.6f} {box.height:.6f}"
                for box in candidate.boxes
            )
            manifest_rows.append(
                {
                    "split": split,
                    "image": f"images/{split}/{filename}",
                    "label": f"labels/{split}/{destination_label.name}",
                    "source_id": candidate.source.id,
                    "source_url": candidate.source.url,
                    "licence": candidate.source.licence,
                    "attribution": candidate.source.attribution,
                    "original_path": candidate.relative_path,
                    "sha256": candidate.sha256,
                    "num_boxes": len(candidate.boxes),
                    "boxes_cx_cy_w_h": boxes_text,
                }
            )
            index += 1

    manifest_path = dataset_root / "manifest.csv"
    fieldnames = [
        "split",
        "image",
        "label",
        "source_id",
        "source_url",
        "licence",
        "attribution",
        "original_path",
        "sha256",
        "num_boxes",
        "boxes_cx_cy_w_h",
    ]
    with manifest_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(manifest_rows)

    yaml_payload = {
        "path": dataset_root.resolve().as_posix(),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": 1,
        "names": [detector_spec.target_class],
    }
    yaml_path = out_dir / f"data_{detector}.yaml"
    yaml_path.write_text(
        yaml.safe_dump(yaml_payload, sort_keys=False), encoding="utf-8"
    )
    return yaml_path, manifest_path


def prepare_detector(
    detector: str,
    config: DetectionConfig,
    out_dir: Path | str = DEFAULT_OUT_DIR,
    raw_dir: Path | str | None = None,
    api_key: str | None = None,
) -> PrepareResult:
    """Prepare one detector dataset from all accepted sources in the config."""

    out_path = Path(out_dir)
    raw_path = Path(raw_dir) if raw_dir is not None else out_path / "raw"
    detector_spec = config.detectors.get(detector)
    if detector_spec is None:
        raise ValueError(
            f"unknown detector {detector!r}; configured: {sorted(config.detectors)}"
        )

    accepted = [
        source
        for source in config.sources
        if source.detector == detector and source.decision == "accepted"
    ]
    if not accepted:
        _remove_prepared_dataset(detector, out_path)
        rejected = [
            source.id
            for source in config.sources
            if source.detector == detector and source.decision == "rejected"
        ]
        rejected_text = ", ".join(rejected) if rejected else "none configured"
        raise NoAcceptedSourcesError(
            f"no accepted sources for detector '{detector}'; "
            f"rejected: {rejected_text} (see ml/configs/detection_sources.yaml "
            "and ml/DATASET_RIGHTS.md)"
        )

    source_roots: list[tuple[SourceSpec, Path]] = []
    needs_download: list[SourceSpec] = []
    for source in accepted:
        cached_root = raw_path / source.id
        if cached_root.is_dir():
            try:
                _find_source_yaml(cached_root)
                source_roots.append((source, cached_root))
                print(
                    f"[{detector}] source {source.id}: using cached export at {cached_root}",
                    flush=True,
                )
                continue
            except FileNotFoundError:
                pass
        needs_download.append(source)

    if needs_download:
        key = (
            api_key if api_key is not None else os.environ.get("ROBOFLOW_API_KEY", "")
        ).strip()
        if not key:
            raise MissingApiKeyError(
                "ROBOFLOW_API_KEY is not set; add it to the environment or Colab "
                "Secrets before downloading accepted detection sources"
            )
        for source in needs_download:
            root = download_source(source, raw_path, key)
            source_roots.append((source, root))

    all_candidates: list[Candidate] = []
    source_summaries: list[dict[str, Any]] = []
    aggregate_skips: Counter[str] = Counter()
    skip_keys = (
        "skipped_unreadable_image",
        "skipped_invalid_label",
        "skipped_no_target_boxes",
        "dropped_non_target_boxes",
    )
    for source, source_root in source_roots:
        candidates, summary = process_source(source, source_root, detector_spec)
        all_candidates.extend(candidates)
        source_summaries.append(summary)
        print(
            f"[{detector}] source {source.id}: found {summary['images_found']} image(s), "
            f"valid {summary['valid_images']}, "
            f"invalid_label {summary['skipped_invalid_label']}, "
            f"unreadable {summary['skipped_unreadable_image']}, "
            f"no_target_boxes {summary['skipped_no_target_boxes']}",
            flush=True,
        )
        for key in skip_keys:
            aggregate_skips[key] += int(summary.get(key, 0))
        for sample in summary.get("sample_errors", [])[:2]:
            print(f"[{detector}]   skipped example: {sample}", flush=True)

    if not all_candidates:
        _remove_prepared_dataset(detector, out_path)
        raise RuntimeError(
            f"detector '{detector}' has no valid labelled images after validation"
        )

    deduped, dedup_stats = deduplicate_candidates(
        all_candidates, config.near_duplicate_hamming_threshold
    )
    splits = split_candidates(deduped, seed=config.seed)
    assert_no_cross_split_near_duplicates(
        splits, config.near_duplicate_hamming_threshold
    )
    yaml_path, manifest_path = write_dataset(detector, detector_spec, splits, out_path)

    split_counts = {name: len(splits[name]) for name in SPLIT_NAMES}
    box_total = sum(len(candidate.boxes) for candidate in deduped)
    stats: dict[str, Any] = {
        "detector": detector,
        "target_class": detector_spec.target_class,
        "seed": config.seed,
        "near_duplicate_hamming_threshold": (
            config.near_duplicate_hamming_threshold
        ),
        "accepted_sources": [
            {
                "id": source.id,
                "url": source.url,
                "licence": source.licence,
                "attribution": source.attribution,
            }
            for source in accepted
        ],
        "raw_images_found": sum(
            int(summary["images_found"]) for summary in source_summaries
        ),
        "valid_images_before_dedup": len(all_candidates),
        "dedup": dedup_stats,
        "skipped": {key: aggregate_skips.get(key, 0) for key in skip_keys},
        "splits": split_counts,
        "boxes_after_dedup": box_total,
        "sources": source_summaries,
        "yaml_path": str(yaml_path),
        "manifest_path": str(manifest_path),
    }

    reports_dir = out_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"{detector}_prepare.json"
    report_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")

    print(f"[{detector}] BEFORE dedup: {len(all_candidates)} valid image(s)", flush=True)
    print(
        f"[{detector}] AFTER dedup: {dedup_stats['after_dedup']} image(s) "
        f"(exact duplicates removed: {dedup_stats['exact_duplicates_removed']}, "
        f"near duplicates removed: {dedup_stats['near_duplicates_removed']}, "
        f"threshold: {config.near_duplicate_hamming_threshold})",
        flush=True,
    )
    print(
        f"[{detector}] split seed={config.seed}: train={split_counts['train']} "
        f"val={split_counts['val']} test={split_counts['test']} "
        f"boxes={box_total}",
        flush=True,
    )
    print(
        f"[{detector}] skipped during validation: unreadable={aggregate_skips.get('skipped_unreadable_image', 0)}, "
        f"invalid_label={aggregate_skips.get('skipped_invalid_label', 0)}, "
        f"no_target_boxes={aggregate_skips.get('skipped_no_target_boxes', 0)}, "
        f"non_target_boxes_dropped={aggregate_skips.get('dropped_non_target_boxes', 0)}",
        flush=True,
    )
    print(f"[{detector}] wrote {yaml_path}", flush=True)
    print(f"[{detector}] wrote {manifest_path}", flush=True)
    print(f"[{detector}] report {report_path}", flush=True)
    return PrepareResult(detector, yaml_path, stats)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to detection_sources.yaml",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Directory for prepared datasets and data_<detector>.yaml",
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=None,
        help="Directory for raw Roboflow exports (default: <out-dir>/raw)",
    )
    parser.add_argument(
        "--detector",
        choices=["all", "acne", "dark_circle"],
        default="all",
        help="Which detector dataset to prepare",
    )
    parser.add_argument("--seed", type=int, default=None, help="Split seed override")
    parser.add_argument(
        "--near-dup-threshold",
        type=int,
        default=None,
        help="dHash Hamming distance threshold override (0..64)",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Return success if at least one requested detector was prepared",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = load_config(args.config)
    if args.seed is not None:
        config = DetectionConfig(
            seed=args.seed,
            near_duplicate_hamming_threshold=(
                config.near_duplicate_hamming_threshold
            ),
            detectors=config.detectors,
            sources=config.sources,
        )
    if args.near_dup_threshold is not None:
        if args.near_dup_threshold < 0 or args.near_dup_threshold > 64:
            raise SystemExit("--near-dup-threshold must be within 0..64")
        config = DetectionConfig(
            seed=config.seed,
            near_duplicate_hamming_threshold=args.near_dup_threshold,
            detectors=config.detectors,
            sources=config.sources,
        )

    requested = (
        list(config.detectors) if args.detector == "all" else [args.detector]
    )
    failures: list[str] = []
    succeeded = 0
    for detector in requested:
        try:
            prepare_detector(
                detector,
                config,
                out_dir=args.out_dir,
                raw_dir=args.raw_dir,
            )
            succeeded += 1
        except (
            NoAcceptedSourcesError,
            MissingApiKeyError,
            RuntimeError,
            FileNotFoundError,
            ValueError,
        ) as exc:
            failures.append(detector)
            print(f"[{detector}] ERROR: {exc}", file=sys.stderr, flush=True)
    if failures:
        if args.allow_partial and succeeded > 0:
            return 0
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
