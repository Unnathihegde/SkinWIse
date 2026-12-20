"""Checkpoint discovery and loading for the inference layer.

Supported artifacts in ``ml/artifacts/``:
  - ``model.pt`` (or the only ``*.pt`` file) saved with ``torch.jit.save``, or
    a ``state_dict`` checkpoint saved with ``torch.save``;
  - ``labels.json`` containing either a list of label strings, a mapping of
    index to string, or ``{"labels": [...]}``;
  - optional ``config.json`` with ``model_version``, ``image_size``, ``arch``,
    and normalization ``mean`` / ``std``.

If no checkpoint exists, the loader returns ``None``. If a checkpoint exists
but cannot be loaded, it also returns ``None`` and records an explicit error so
the API can report ``model_unavailable`` instead of inventing predictions.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from torch import nn

logger = logging.getLogger(__name__)

DEFAULT_IMAGE_SIZE = 224
DEFAULT_MEAN = (0.485, 0.456, 0.406)
DEFAULT_STD = (0.229, 0.224, 0.225)


class ModelLoadError(RuntimeError):
    """Raised when checkpoint artifacts exist but cannot be loaded safely."""


@dataclass
class LoadedModel:
    model: nn.Module
    labels: list[str]
    model_version: str
    model_type: str
    image_size: int = DEFAULT_IMAGE_SIZE
    mean: tuple[float, float, float] = DEFAULT_MEAN
    std: tuple[float, float, float] = DEFAULT_STD


class SmallCNN(nn.Module):
    """Small baseline CNN used if Prompt 6 saved a state_dict for this layout."""

    def __init__(self, num_classes: int) -> None:
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 16, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.MaxPool2d(2),
            nn.Conv2d(16, 32, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.MaxPool2d(2),
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.AdaptiveAvgPool2d((1, 1)),
        )
        self.classifier = nn.Sequential(nn.Flatten(), nn.Linear(64, num_classes))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.features(x))


def _read_labels(path: Path) -> list[str]:
    if not path.is_file():
        raise ModelLoadError("labels.json is missing alongside the checkpoint")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelLoadError(f"labels.json could not be parsed: {exc}") from exc

    if isinstance(raw, dict):
        if "labels" in raw:
            raw = raw["labels"]
        else:
            try:
                raw = [raw[key] for key in sorted(raw, key=lambda k: int(k))]
            except (TypeError, ValueError) as exc:
                raise ModelLoadError(
                    "labels.json must be a list, an index mapping, or {'labels': [...]}"
                ) from exc

    if (
        not isinstance(raw, list)
        or not raw
        or not all(isinstance(item, str) and item.strip() for item in raw)
    ):
        raise ModelLoadError("labels.json must contain a non-empty list of label strings")
    return [item.strip() for item in raw]


def _read_config(artifacts_dir: Path) -> dict[str, Any]:
    path = artifacts_dir / "config.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelLoadError(f"config.json could not be parsed: {exc}") from exc
    if not isinstance(data, dict):
        raise ModelLoadError("config.json must contain a JSON object")
    return data


def _resolve_version(checkpoint: Path, config: dict[str, Any]) -> str:
    configured = config.get("model_version")
    if isinstance(configured, str) and configured.strip():
        return configured.strip()
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()[:12]
    return f"local-{digest}"


def _normalization(config: dict[str, Any]) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    mean = config.get("mean", DEFAULT_MEAN)
    std = config.get("std", DEFAULT_STD)
    if (
        not isinstance(mean, (list, tuple))
        or not isinstance(std, (list, tuple))
        or len(mean) != 3
        or len(std) != 3
    ):
        raise ModelLoadError("config.json mean/std must each be 3 numbers")
    try:
        mean_t = tuple(float(v) for v in mean)
        std_t = tuple(float(v) for v in std)
    except (TypeError, ValueError) as exc:
        raise ModelLoadError("config.json mean/std must be numeric") from exc
    if any(v <= 0 for v in std_t):
        raise ModelLoadError("config.json std values must be positive")
    return (mean_t[0], mean_t[1], mean_t[2]), (std_t[0], std_t[1], std_t[2])


def _torchvision_model(arch: str, num_classes: int) -> nn.Module:
    try:
        from torchvision import models
    except ImportError as exc:  # pragma: no cover - torchvision is pinned
        raise ModelLoadError("torchvision is not available for state_dict loading") from exc

    if arch in {"resnet18", "resnet50"}:
        model = getattr(models, arch)(weights=None)
        model.fc = nn.Linear(model.fc.in_features, num_classes)
        return model
    if arch == "mobilenet_v2":
        model = models.mobilenet_v2(weights=None)
        model.classifier[1] = nn.Linear(model.last_channel, num_classes)
        return model
    raise ModelLoadError(f"Unsupported state_dict architecture: {arch}")


def _extract_state_dict(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        for key in ("state_dict", "model_state_dict"):
            if key in payload and isinstance(payload[key], dict):
                return payload[key]
        if payload and all(isinstance(k, str) for k in payload):
            return payload
    raise ModelLoadError("Unsupported state_dict checkpoint format")


def _build_state_dict_model(
    payload: Any, labels: list[str], config: dict[str, Any]
) -> nn.Module:
    num_classes = len(labels)
    if isinstance(payload, nn.Module):
        return payload

    state_dict = _extract_state_dict(payload)
    arch = config.get("arch")
    if isinstance(payload, dict) and isinstance(payload.get("arch"), str):
        arch = arch or payload["arch"]

    if not arch:
        if "conv1.weight" in state_dict and "fc.weight" in state_dict:
            arch = "resnet18"
        elif "features.0.weight" in state_dict and "classifier.1.weight" in state_dict:
            arch = "smallcnn"
        else:
            raise ModelLoadError(
                "Could not infer architecture for state_dict checkpoint; add config.json arch"
            )

    if arch == "smallcnn":
        model: nn.Module = SmallCNN(num_classes=num_classes)
    else:
        model = _torchvision_model(str(arch), num_classes)

    try:
        model.load_state_dict(state_dict, strict=True)
    except Exception as exc:
        raise ModelLoadError(f"state_dict does not match model architecture: {exc}") from exc
    return model


def _find_checkpoint(artifacts_dir: Path) -> Path | None:
    preferred = artifacts_dir / "model.pt"
    if preferred.is_file():
        return preferred
    if not artifacts_dir.is_dir():
        return None
    candidates = sorted(path for path in artifacts_dir.glob("*.pt") if path.is_file())
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    raise ModelLoadError(
        "Multiple .pt files found in artifacts directory; expected model.pt or one checkpoint"
    )


def load_model_artifact(artifacts_dir: str | Path) -> LoadedModel | None:
    """Load a checkpoint from disk, returning ``None`` when none exists."""

    root = Path(artifacts_dir)
    checkpoint = _find_checkpoint(root)
    if checkpoint is None:
        return None

    labels = _read_labels(root / "labels.json")
    config = _read_config(root)
    image_size = config.get("image_size", DEFAULT_IMAGE_SIZE)
    if not isinstance(image_size, int) or image_size < 32:
        raise ModelLoadError("config.json image_size must be an integer >= 32")
    mean, std = _normalization(config)

    model: nn.Module
    model_type: str
    try:
        model = torch.jit.load(str(checkpoint), map_location="cpu")
        model_type = "torchscript"
    except Exception:  # noqa: BLE001 - fall back to state_dict loading
        try:
            payload = torch.load(checkpoint, map_location="cpu", weights_only=True)
        except Exception as exc:
            raise ModelLoadError(
                f"Checkpoint is neither valid TorchScript nor a safe state_dict: {exc}"
            ) from exc
        model = _build_state_dict_model(payload, labels, config)
        model_type = "state_dict"

    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)

    return LoadedModel(
        model=model,
        labels=labels,
        model_version=_resolve_version(checkpoint, config),
        model_type=model_type,
        image_size=image_size,
        mean=mean,
        std=std,
    )


class ModelLoader:
    """Loads the checkpoint at most once and caches success or failure."""

    def __init__(self, artifacts_dir: str | Path) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        self._loaded: LoadedModel | None = None
        self._loaded_once = False
        self.error: str | None = None

    def load(self) -> LoadedModel | None:
        if self._loaded_once:
            return self._loaded
        self._loaded_once = True
        try:
            self._loaded = load_model_artifact(self.artifacts_dir)
            if self._loaded is None:
                self.error = "No model checkpoint found in artifacts directory."
        except Exception as exc:  # noqa: BLE001 - unavailable is an explicit state
            self._loaded = None
            self.error = f"Model checkpoint could not be loaded: {type(exc).__name__}: {exc}"
            logger.warning("Model unavailable at startup: %s", self.error)
        return self._loaded

    @property
    def attempted(self) -> bool:
        return self._loaded_once
