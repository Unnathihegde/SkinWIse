"""CPU classifier wrapper returning top-k label/confidence predictions."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import torch

from .model_loader import ModelLoader


class ModelUnavailableError(RuntimeError):
    """Raised when inference is requested without a loaded checkpoint."""


@dataclass(frozen=True)
class Prediction:
    label: str
    confidence: float
    rank: int


class SkinConcernClassifier:
    """Runs the loaded model on CPU. It never returns placeholder predictions."""

    def __init__(self, loader: ModelLoader) -> None:
        self.loader = loader

    def load(self) -> None:
        self.loader.load()

    @property
    def is_available(self) -> bool:
        return self.loader.load() is not None

    @property
    def model_version(self) -> str | None:
        loaded = self.loader.load()
        return loaded.model_version if loaded is not None else None

    @property
    def error(self) -> str | None:
        return self.loader.error

    def _preprocess(self, image_bgr: np.ndarray) -> torch.Tensor:
        loaded = self.loader.load()
        if loaded is None:
            raise ModelUnavailableError(self.loader.error or "Model is unavailable")
        if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
            raise ValueError("image is empty")

        if image_bgr.ndim == 2:
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_GRAY2RGB)
        elif image_bgr.shape[2] == 3:
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        elif image_bgr.shape[2] == 4:
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGRA2RGB)
        else:
            raise ValueError("Unsupported image channel count")

        resized = cv2.resize(
            rgb, (loaded.image_size, loaded.image_size), interpolation=cv2.INTER_AREA
        )
        array = resized.astype(np.float32) / 255.0
        mean = np.array(loaded.mean, dtype=np.float32)
        std = np.array(loaded.std, dtype=np.float32)
        array = (array - mean) / std
        array = np.transpose(array, (2, 0, 1))
        return torch.from_numpy(np.ascontiguousarray(array)).unsqueeze(0).float()

    def predict(self, image_bgr: np.ndarray, top_k: int = 3) -> list[Prediction]:
        loaded = self.loader.load()
        if loaded is None:
            raise ModelUnavailableError(self.loader.error or "Model is unavailable")

        tensor = self._preprocess(image_bgr)
        with torch.inference_mode():
            output = loaded.model(tensor)
            if isinstance(output, (tuple, list)):
                output = output[0]
            if not isinstance(output, torch.Tensor):
                raise TypeError("Model output is not a tensor")
            if output.ndim == 1:
                output = output.unsqueeze(0)
            if output.ndim != 2:
                raise RuntimeError("Model output must have shape [batch, classes]")
            if output.shape[1] != len(loaded.labels):
                raise RuntimeError(
                    "Model output classes do not match the number of labels in labels.json"
                )
            probabilities = torch.softmax(output.float(), dim=1)[0]
            k = max(0, min(top_k, probabilities.shape[0]))
            scores, indices = torch.topk(probabilities, k=k)

        predictions: list[Prediction] = []
        for rank, (score, index) in enumerate(
            zip(scores.tolist(), indices.tolist(), strict=True), start=1
        ):
            predictions.append(
                Prediction(
                    label=loaded.labels[int(index)],
                    confidence=round(float(score), 6),
                    rank=rank,
                )
            )
        return predictions
