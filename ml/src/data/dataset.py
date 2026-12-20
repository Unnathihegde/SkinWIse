"""Manifest loading and a PyTorch dataset for the SCIN subset."""

from __future__ import annotations

import csv
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image, UnidentifiedImageError
from torch.utils.data import Dataset

REQUIRED_COLUMNS = ("case_id", "label", "label_name", "image_path")


@dataclass(frozen=True)
class Sample:
    case_id: str
    image_path: str
    label: int
    label_name: str


def load_manifest(manifest_path: str | Path) -> list[Sample]:
    """Read and validate ``manifest.csv`` written by download_scin.py."""
    path = Path(manifest_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"manifest not found: {path}. Run ml/scripts/download_scin.py first."
        )
    samples: list[Sample] = []
    seen_paths: set[str] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = set(REQUIRED_COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"manifest {path} is missing columns: {sorted(missing)}")
        for line_number, row in enumerate(reader, start=2):
            case_id = (row.get("case_id") or "").strip()
            image_path = (row.get("image_path") or "").strip()
            if not case_id:
                raise ValueError(f"{path}:{line_number}: missing case_id")
            if not image_path:
                raise ValueError(f"{path}:{line_number}: missing image_path")
            if image_path in seen_paths:
                raise ValueError(f"{path}:{line_number}: duplicate image_path {image_path}")
            seen_paths.add(image_path)
            try:
                label = int(row["label"])
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"{path}:{line_number}: invalid label {row.get('label')!r}"
                ) from error
            if label not in (0, 1):
                raise ValueError(f"{path}:{line_number}: label must be 0 or 1, got {label}")
            samples.append(
                Sample(
                    case_id=case_id,
                    image_path=image_path,
                    label=label,
                    label_name=(row.get("label_name") or "").strip(),
                )
            )
    if not samples:
        raise ValueError(f"manifest {path} contains no rows")
    return samples


def filter_by_cases(samples: list[Sample], case_ids: set[str]) -> list[Sample]:
    return [sample for sample in samples if sample.case_id in case_ids]


class SkinImageDataset(Dataset):
    """Returns ``(image_tensor, label, case_id, image_path)``."""

    def __init__(
        self,
        samples: list[Sample],
        root: str | Path,
        transform: Callable | None = None,
    ) -> None:
        if not samples:
            raise ValueError("SkinImageDataset requires at least one sample")
        self.samples = list(samples)
        self.root = Path(root)
        self.transform = transform
        missing = [
            sample.image_path
            for sample in self.samples
            if not (self.root / sample.image_path).is_file()
        ]
        if missing:
            preview = ", ".join(missing[:3])
            raise FileNotFoundError(
                f"{len(missing)} image file(s) missing under {self.root}, e.g. {preview}"
            )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int) -> tuple[torch.Tensor, int, str, str]:
        sample = self.samples[index]
        path = self.root / sample.image_path
        try:
            with Image.open(path) as image:
                image = image.convert("RGB")
                if self.transform is not None:
                    tensor = self.transform(image)
                else:
                    array = np.asarray(image, dtype="float32") / 255.0
                    tensor = torch.from_numpy(np.ascontiguousarray(array.transpose(2, 0, 1)))
        except (UnidentifiedImageError, OSError) as error:
            raise RuntimeError(f"could not read image {path}: {error}") from error
        return tensor, sample.label, sample.case_id, sample.image_path
