"""YOLO label validation, class remapping, and label formatting."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

BOUNDS_TOLERANCE = 1e-6
MIN_BOX_PIXELS = 1.0


class LabelValidationError(ValueError):
    """Raised when a YOLO label file is malformed or contains invalid boxes."""


@dataclass(frozen=True)
class Box:
    """One YOLO box in normalized ``cx cy w h`` coordinates."""

    class_id: int
    x_center: float
    y_center: float
    width: float
    height: float


def normalize_class_name(name: str) -> str:
    """Case-fold and collapse whitespace for safe class-name matching."""

    return " ".join(name.strip().lower().split())


def validate_label_file(
    path: Path | str,
    num_classes: int,
    image_size: tuple[int, int] | None = None,
) -> list[Box]:
    """Validate every box in a YOLO label file.

    Rules: non-empty file; exactly 5 columns per line; integer class id in
    range; finite coordinates in ``[0, 1]``; strictly positive width/height;
    the whole box inside the image; and, when ``image_size`` is given, at least
    one pixel wide and tall (no degenerate boxes).
    """

    if num_classes < 1:
        raise ValueError("num_classes must be at least 1")
    label_path = Path(path)
    if not label_path.is_file():
        raise LabelValidationError(f"missing label file: {label_path}")

    lines = [
        (line_no, line.strip())
        for line_no, line in enumerate(
            label_path.read_text(encoding="utf-8").splitlines(), start=1
        )
        if line.strip()
    ]
    if not lines:
        raise LabelValidationError(f"{label_path}: empty label file (no boxes)")

    boxes: list[Box] = []
    for line_no, line in lines:
        parts = line.split()
        if len(parts) != 5:
            raise LabelValidationError(
                f"{label_path}:{line_no}: expected 5 columns, got {len(parts)}"
            )
        try:
            class_id = int(parts[0])
        except ValueError as exc:
            raise LabelValidationError(
                f"{label_path}:{line_no}: class id must be an integer, got {parts[0]!r}"
            ) from exc
        if class_id < 0 or class_id >= num_classes:
            raise LabelValidationError(
                f"{label_path}:{line_no}: class id {class_id} outside [0, {num_classes - 1}]"
            )
        try:
            x_center, y_center, width, height = (float(value) for value in parts[1:])
        except ValueError as exc:
            raise LabelValidationError(
                f"{label_path}:{line_no}: coordinates must be numbers"
            ) from exc
        if not all(
            math.isfinite(value)
            for value in (x_center, y_center, width, height)
        ):
            raise LabelValidationError(
                f"{label_path}:{line_no}: coordinates must be finite"
            )
        if not all(
            0.0 <= value <= 1.0
            for value in (x_center, y_center, width, height)
        ):
            raise LabelValidationError(
                f"{label_path}:{line_no}: all values must be in [0, 1]"
            )
        if width <= 0.0 or height <= 0.0:
            raise LabelValidationError(
                f"{label_path}:{line_no}: degenerate box width/height ({width}, {height})"
            )
        x1 = x_center - width / 2.0
        y1 = y_center - height / 2.0
        x2 = x_center + width / 2.0
        y2 = y_center + height / 2.0
        if (
            x1 < -BOUNDS_TOLERANCE
            or y1 < -BOUNDS_TOLERANCE
            or x2 > 1.0 + BOUNDS_TOLERANCE
            or y2 > 1.0 + BOUNDS_TOLERANCE
        ):
            raise LabelValidationError(
                f"{label_path}:{line_no}: box extends outside the image"
            )
        if image_size is not None:
            image_width, image_height = image_size
            if image_width < 1 or image_height < 1:
                raise LabelValidationError(
                    f"{label_path}:{line_no}: invalid image size {image_size}"
                )
            if (
                width * image_width < MIN_BOX_PIXELS
                or height * image_height < MIN_BOX_PIXELS
            ):
                raise LabelValidationError(
                    f"{label_path}:{line_no}: degenerate box smaller than 1 pixel"
                )
        boxes.append(Box(class_id, x_center, y_center, width, height))
    return boxes


def remap_boxes(
    boxes: Sequence[Box],
    source_class_names: Mapping[int, str] | Sequence[str],
    class_map: Mapping[str, str | None],
    target_class: str,
) -> tuple[list[Box], int]:
    """Remap source classes to a single target class id 0.

    Mapping a raw class name to ``None`` drops its boxes. Unknown class names
    raise ``ValueError`` so new export labels are never silently guessed or
    dropped. Returns ``(remapped_boxes, dropped_count)``.
    """

    if isinstance(source_class_names, Mapping):
        names = {int(key): str(value) for key, value in source_class_names.items()}
    else:
        names = dict(enumerate(source_class_names))

    normalized_map = {
        normalize_class_name(raw_name): (
            None if mapped is None else normalize_class_name(str(mapped))
        )
        for raw_name, mapped in class_map.items()
    }
    wanted = normalize_class_name(target_class)
    for raw_name, mapped in normalized_map.items():
        if mapped is not None and mapped != wanted:
            raise ValueError(
                f"class_map maps {raw_name!r} to {mapped!r}, expected {wanted!r} or null"
            )

    remapped: list[Box] = []
    dropped = 0
    for box in boxes:
        if box.class_id not in names:
            raise ValueError(
                f"box class id {box.class_id} not present in source class names"
            )
        key = normalize_class_name(names[box.class_id])
        if key not in normalized_map:
            raise ValueError(
                f"class {names[box.class_id]!r} is not listed in class_map; "
                "add it explicitly so labels are not dropped by accident"
            )
        mapped = normalized_map[key]
        if mapped is None:
            dropped += 1
            continue
        remapped.append(
            Box(
                class_id=0,
                x_center=box.x_center,
                y_center=box.y_center,
                width=box.width,
                height=box.height,
            )
        )
    return remapped, dropped


def format_label_boxes(boxes: Sequence[Box]) -> str:
    """Serialize boxes as YOLO label lines with six decimal places."""

    return "".join(
        f"{box.class_id} {box.x_center:.6f} {box.y_center:.6f} "
        f"{box.width:.6f} {box.height:.6f}\n"
        for box in boxes
    )
