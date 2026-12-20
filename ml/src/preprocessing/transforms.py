"""Deterministic evaluation transforms and mild train-only augmentation."""

from __future__ import annotations

from torchvision import transforms

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def build_transforms(train: bool, image_size: int = 224) -> transforms.Compose:
    """Resize to ``image_size`` square and ImageNet-normalise.

    Training adds only mild geometric/brightness augmentation: horizontal flip,
    +/-10 degree rotation and +/-15% brightness. No hue, saturation or contrast
    shifts. Validation/test transforms are fully deterministic.
    """
    if image_size <= 0:
        raise ValueError("image_size must be positive")
    ops: list = [transforms.Resize((image_size, image_size), antialias=True)]
    if train:
        ops.extend(
            [
                transforms.RandomHorizontalFlip(p=0.5),
                transforms.RandomRotation(degrees=10, fill=0),
                transforms.ColorJitter(brightness=0.15),
            ]
        )
    ops.extend(
        [
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ]
    )
    return transforms.Compose(ops)
