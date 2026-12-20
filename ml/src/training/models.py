"""Model builders. Kept separate from the training loop and metrics."""

from __future__ import annotations

import torch
from torch import nn
from torchvision import models

MODEL_NAMES = ("cnn_scratch", "mobilenet_v2")


class SmallCNN(nn.Module):
    """Small three-block CNN for CPU experiments.

    Layout matches the shared inference loader's ``smallcnn`` architecture
    (``ml/src/inference/model_loader.py``) so trained state_dict checkpoints
    load without a conversion step.
    """

    def __init__(self, num_classes: int = 2) -> None:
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


def build_model(name: str, num_classes: int = 2, pretrained: bool = True) -> nn.Module:
    if name == "cnn_scratch":
        return SmallCNN(num_classes=num_classes)
    if name == "mobilenet_v2":
        weights = models.MobileNet_V2_Weights.IMAGENET1K_V1 if pretrained else None
        model = models.mobilenet_v2(weights=weights)
        model.classifier[1] = nn.Linear(model.last_channel, num_classes)
        return model
    raise ValueError(f"unknown model {name!r}; expected one of {MODEL_NAMES}")


def freeze_mobilenet_backbone(model: nn.Module) -> None:
    """Freeze all feature blocks; only the classifier is trainable."""
    if not isinstance(model, models.MobileNetV2):
        raise TypeError("freeze_mobilenet_backbone expects a torchvision MobileNetV2")
    for parameter in model.features.parameters():
        parameter.requires_grad = False


def unfreeze_last_blocks(model: nn.Module, blocks: int = 3) -> None:
    """Unfreeze the last ``blocks`` feature blocks for fine-tuning."""
    if not isinstance(model, models.MobileNetV2):
        raise TypeError("unfreeze_last_blocks expects a torchvision MobileNetV2")
    if blocks <= 0:
        return
    feature_blocks = list(model.features)
    for block in feature_blocks[-blocks:]:
        for parameter in block.parameters():
            parameter.requires_grad = True


def backbone_parameters(model: nn.Module) -> list[nn.Parameter]:
    if isinstance(model, models.MobileNetV2):
        return [p for p in model.features.parameters() if p.requires_grad]
    raise TypeError("backbone_parameters expects a torchvision MobileNetV2")


def head_parameters(model: nn.Module) -> list[nn.Parameter]:
    if isinstance(model, models.MobileNetV2):
        return [p for p in model.classifier.parameters() if p.requires_grad]
    return [p for p in model.parameters() if p.requires_grad]


def count_parameters(model: nn.Module) -> int:
    return sum(parameter.numel() for parameter in model.parameters())
