"""Evaluate a SkinWise YOLOv8n detector on its TEST split only.

Prints precision, recall, F1, mAP50, mAP50-95 and the false-positive /
false-negative counts at confidence 0.25 (greedy IoU >= 0.50 matching).

Run from the repository root:
    python -m ml.src.detection.evaluate \
        --data ml/datasets/detection/data_dark_circle.yaml \
        --weights ml/artifacts/detector_dark_circle.pt \
        --output-json ml/artifacts/dark_circle_eval.json
"""

from __future__ import annotations

import argparse
import json
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from ml.src.detection.labels import validate_label_file
from ml.src.detection.metrics import (
    DetectionCounts,
    match_image_predictions,
    sum_counts,
)

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
DEFAULT_CONFIDENCE = 0.25
DEFAULT_MATCH_IOU = 0.5


def _read_dataset_yaml(data_yaml: Path) -> dict[str, Any]:
    raw = yaml.safe_load(data_yaml.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError(f"{data_yaml}: expected a YOLO data mapping")
    return raw


def _class_names(raw: dict[str, Any]) -> list[str]:
    names = raw.get("names")
    if isinstance(names, dict):
        return [str(names[key]) for key in sorted(names, key=int)]
    if isinstance(names, list):
        return [str(item) for item in names]
    raise ValueError("data yaml must define 'names'")


def _resolve_test_images(data_yaml: Path, raw: dict[str, Any]) -> list[Path]:
    test_entry = raw.get("test")
    if not test_entry:
        raise ValueError(
            f"{data_yaml}: no 'test' split configured; refusing to evaluate "
            "on train or val"
        )
    root_value = raw.get("path") or data_yaml.parent
    root = Path(str(root_value))
    if not root.is_absolute():
        relative_to_yaml = data_yaml.parent / root
        root = relative_to_yaml if relative_to_yaml.exists() else Path.cwd() / root
    entries = test_entry if isinstance(test_entry, list) else [test_entry]
    images: list[Path] = []
    for entry in entries:
        path = Path(str(entry))
        if not path.is_absolute():
            path = root / path
        if path.is_dir():
            images.extend(
                candidate
                for candidate in sorted(path.rglob("*"))
                if candidate.is_file()
                and candidate.suffix.lower() in IMAGE_SUFFIXES
            )
        elif path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            images.append(path)
        elif path.is_file() and path.suffix.lower() == ".txt":
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    listed = Path(line.strip())
                    images.append(
                        listed if listed.is_absolute() else root / listed
                    )
        else:
            raise FileNotFoundError(f"TEST split path not found: {path}")
    unique = sorted({image.resolve(): image for image in images}.values())
    if not unique:
        raise ValueError(f"{data_yaml}: TEST split contains no images")
    return unique


def _label_path_for_image(image_path: Path) -> Path:
    parts = list(image_path.parts)
    for index in range(len(parts) - 2, -1, -1):
        if parts[index].lower() == "images":
            parts[index] = "labels"
            return Path(*parts).with_suffix(".txt")
    return image_path.with_suffix(".txt")


def _load_ground_truth_xyxy(
    image_path: Path,
    num_classes: int,
    image_width: int,
    image_height: int,
) -> list[tuple[float, float, float, float]]:
    label_path = _label_path_for_image(image_path)
    boxes = validate_label_file(
        label_path,
        num_classes=num_classes,
        image_size=(image_width, image_height),
    )
    ground_truth: list[tuple[float, float, float, float]] = []
    for box in boxes:
        if box.class_id != 0:
            raise ValueError(f"{label_path}: expected single-class label id 0")
        ground_truth.append(
            (
                (box.x_center - box.width / 2.0) * image_width,
                (box.y_center - box.height / 2.0) * image_height,
                (box.x_center + box.width / 2.0) * image_width,
                (box.y_center + box.height / 2.0) * image_height,
            )
        )
    return ground_truth


def evaluate_detector(
    *,
    data: Path | str,
    weights: Path | str,
    imgsz: int = 640,
    batch: int = 16,
    conf_threshold: float = DEFAULT_CONFIDENCE,
    match_iou: float = DEFAULT_MATCH_IOU,
    device: str | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Evaluate one checkpoint on the TEST split and return real metrics."""

    data_path = Path(data)
    weights_path = Path(weights)
    if not data_path.is_file():
        raise FileNotFoundError(f"dataset yaml not found: {data_path}")
    if not weights_path.is_file():
        raise FileNotFoundError(f"weights not found: {weights_path}")
    if not 0.0 <= conf_threshold <= 1.0 or not 0.0 < match_iou <= 1.0:
        raise ValueError("conf_threshold must be in [0,1] and match_iou in (0,1]")

    raw = _read_dataset_yaml(data_path)
    class_names = _class_names(raw)
    if len(class_names) != 1:
        raise ValueError(
            f"{data_path}: expected a single-class detector dataset, "
            f"got {len(class_names)} classes"
        )
    test_images = _resolve_test_images(data_path, raw)

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("ultralytics is not installed; install requirements-ml.txt") from exc

    model = YOLO(str(weights_path))

    val_kwargs: dict[str, Any] = {
        "data": str(data_path.resolve()),
        "split": "test",
        "imgsz": imgsz,
        "batch": batch,
        "conf": 0.001,
        "seed": seed,
        "workers": 0,
        "plots": False,
        "verbose": False,
    }
    if device is not None:
        val_kwargs["device"] = device
    with tempfile.TemporaryDirectory(prefix="skinwise_yolo_val_") as temp_dir:
        val_results = model.val(
            project=temp_dir, name="test", exist_ok=True, **val_kwargs
        )
        map50 = float(val_results.box.map50)
        map50_95 = float(val_results.box.map)

    image_sizes: dict[Path, tuple[int, int]] = {}
    for image_path in test_images:
        with Image.open(image_path) as image:
            image_sizes[image_path] = (image.width, image.height)

    predict_kwargs: dict[str, Any] = {
        "source": [str(path) for path in test_images],
        "imgsz": imgsz,
        "conf": conf_threshold,
        "verbose": False,
        "save": False,
    }
    if device is not None:
        predict_kwargs["device"] = device
    results = model.predict(**predict_kwargs)
    if not isinstance(results, list) or len(results) != len(test_images):
        raise RuntimeError(
            "unexpected prediction result count from Ultralytics: "
            f"{len(results) if isinstance(results, list) else type(results)} "
            f"for {len(test_images)} test images"
        )

    per_image: list[DetectionCounts] = []
    ground_truth_total = 0
    predictions_total = 0
    for image_path, result in zip(test_images, results, strict=True):
        width, height = image_sizes[image_path]
        ground_truth = _load_ground_truth_xyxy(
            image_path, len(class_names), width, height
        )
        ground_truth_total += len(ground_truth)
        target_predictions: list[tuple[float, tuple[float, float, float, float]]] = []
        non_target_fp = 0
        boxes = result.boxes
        if boxes is not None and len(boxes) > 0:
            xyxy_values = boxes.xyxy.detach().cpu().numpy().tolist()
            conf_values = boxes.conf.detach().cpu().numpy().tolist()
            class_values = boxes.cls.detach().cpu().numpy().tolist()
            for coordinates, confidence, class_id in zip(
                xyxy_values, conf_values, class_values, strict=True
            ):
                if float(confidence) < conf_threshold:
                    continue
                if int(class_id) != 0:
                    non_target_fp += 1
                    continue
                target_predictions.append(
                    (
                        float(confidence),
                        (
                            float(coordinates[0]),
                            float(coordinates[1]),
                            float(coordinates[2]),
                            float(coordinates[3]),
                        ),
                    )
                )
        predictions_total += len(target_predictions) + non_target_fp
        matched = match_image_predictions(
            target_predictions, ground_truth, iou_threshold=match_iou
        )
        per_image.append(
            DetectionCounts(
                true_positives=matched.true_positives,
                false_positives=matched.false_positives + non_target_fp,
                false_negatives=matched.false_negatives,
            )
        )

    totals = sum_counts(per_image)
    return {
        "weights": str(weights_path),
        "data": str(data_path),
        "split": "test",
        "test_images": len(test_images),
        "ground_truth_boxes": ground_truth_total,
        "predictions_at_conf": predictions_total,
        "confidence_threshold": conf_threshold,
        "match_iou_threshold": match_iou,
        "true_positives": totals.true_positives,
        "false_positives": totals.false_positives,
        "false_negatives": totals.false_negatives,
        "precision": totals.precision,
        "recall": totals.recall,
        "f1": totals.f1,
        "mAP50": map50,
        "mAP50_95": map50_95,
    }


def print_metrics(metrics: dict[str, Any], detector_label: str) -> None:
    print(
        f"[EVAL {detector_label}] split=test images={metrics['test_images']} "
        f"ground_truth_boxes={metrics['ground_truth_boxes']} "
        f"predictions@conf={metrics['confidence_threshold']}: "
        f"{metrics['predictions_at_conf']}",
        flush=True,
    )
    print(
        f"[EVAL {detector_label}] precision={metrics['precision']:.4f} "
        f"recall={metrics['recall']:.4f} f1={metrics['f1']:.4f} "
        f"mAP50={metrics['mAP50']:.4f} mAP50-95={metrics['mAP50_95']:.4f}",
        flush=True,
    )
    print(
        f"[EVAL {detector_label}] true_positives={metrics['true_positives']} "
        f"false_positives={metrics['false_positives']} "
        f"false_negatives={metrics['false_negatives']} "
        f"(conf={metrics['confidence_threshold']}, "
        f"iou={metrics['match_iou_threshold']})",
        flush=True,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--label", type=str, default="detector")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--conf", type=float, default=DEFAULT_CONFIDENCE)
    parser.add_argument("--match-iou", type=float, default=DEFAULT_MATCH_IOU)
    parser.add_argument("--device", type=str, default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-json", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        metrics = evaluate_detector(
            data=args.data,
            weights=args.weights,
            imgsz=args.imgsz,
            batch=args.batch,
            conf_threshold=args.conf,
            match_iou=args.match_iou,
            device=args.device,
            seed=args.seed,
        )
        print_metrics(metrics, args.label)
        if args.output_json is not None:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            args.output_json.write_text(
                json.dumps(metrics, indent=2), encoding="utf-8"
            )
            print(f"[eval] wrote {args.output_json}", flush=True)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"[eval] ERROR: {exc}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
