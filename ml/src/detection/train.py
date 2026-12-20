"""Train a single-class YOLOv8n detector for acne or dark circles.

Run from the repository root:
    python -m ml.src.detection.train \
        --data ml/datasets/detection/data_dark_circle.yaml \
        --epochs 60 --batch 16 --imgsz 640 --seed 42 --patience 15 \
        --project ml/artifacts/detection --name dark_circle \
        --copy-best-to ml/artifacts/detector_dark_circle.pt
"""

from __future__ import annotations

import argparse
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROJECT = REPO_ROOT / "ml" / "artifacts" / "detection"


def build_train_kwargs(
    *,
    data: Path | str,
    epochs: int,
    batch: int,
    imgsz: int = 640,
    seed: int = 42,
    patience: int = 15,
    project: Path | str,
    name: str,
    device: str | None = None,
    workers: int = 0,
) -> dict[str, Any]:
    """Return Ultralytics training arguments with skin-safe augmentation."""

    if epochs < 1 or batch < 1 or imgsz < 1 or patience < 1:
        raise ValueError("epochs, batch, imgsz, and patience must be positive")
    data_path = Path(data)
    if not data_path.is_file():
        raise FileNotFoundError(f"dataset yaml not found: {data_path}")
    kwargs: dict[str, Any] = {
        "data": str(data_path.resolve()),
        "epochs": int(epochs),
        "batch": int(batch),
        "imgsz": int(imgsz),
        "seed": int(seed),
        "deterministic": True,
        "pretrained": True,
        "patience": int(patience),
        "project": str(Path(project).resolve()),
        "name": name,
        "exist_ok": True,
        "save": True,
        "plots": False,
        "workers": int(workers),
        "cache": False,
        # No hue jitter: hue carries skin-tone and lesion-redness information.
        # hsv_h=0 is required by the SkinWise detection spec.
        "hsv_h": 0.0,
        # Horizontal flip is acceptable for dark circles (and faces generally);
        # vertical flip is disabled to keep faces upright.
        "fliplr": 0.5,
        "flipud": 0.0,
    }
    if device is not None:
        kwargs["device"] = device
    return kwargs


def train_detector(
    *,
    data: Path | str,
    epochs: int,
    batch: int,
    imgsz: int = 640,
    seed: int = 42,
    patience: int = 15,
    project: Path | str = DEFAULT_PROJECT,
    name: str = "run",
    device: str | None = None,
    workers: int = 0,
    model_name: str = "yolov8n.pt",
    copy_best_to: Path | str | None = None,
) -> Path:
    """Train YOLOv8n and return the path to the saved ``best.pt``."""

    kwargs = build_train_kwargs(
        data=data,
        epochs=epochs,
        batch=batch,
        imgsz=imgsz,
        seed=seed,
        patience=patience,
        project=project,
        name=name,
        device=device,
        workers=workers,
    )
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("ultralytics is not installed; install requirements-ml.txt") from exc

    model = YOLO(model_name)
    model.train(**kwargs)
    trainer = getattr(model, "trainer", None)
    save_dir = Path(
        getattr(trainer, "save_dir", Path(kwargs["project"]) / kwargs["name"])
    )
    best_path = save_dir / "weights" / "best.pt"
    if not best_path.is_file():
        raise RuntimeError(f"training finished without saving best.pt at {best_path}")
    print(f"[train] best checkpoint: {best_path}", flush=True)
    if copy_best_to is not None:
        destination = Path(copy_best_to)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(best_path, destination)
        print(
            f"[train] copied best checkpoint to {destination} "
            f"({destination.stat().st_size} bytes)",
            flush=True,
        )
    return best_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="YOLO data yaml")
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    parser.add_argument("--name", type=str, default="run")
    parser.add_argument("--device", type=str, default=None)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--model", type=str, default="yolov8n.pt")
    parser.add_argument("--copy-best-to", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        train_detector(
            data=args.data,
            epochs=args.epochs,
            batch=args.batch,
            imgsz=args.imgsz,
            seed=args.seed,
            patience=args.patience,
            project=args.project,
            name=args.name,
            device=args.device,
            workers=args.workers,
            model_name=args.model,
            copy_best_to=args.copy_best_to,
        )
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"[train] ERROR: {exc}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
