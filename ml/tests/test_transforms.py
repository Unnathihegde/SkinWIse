"""Tests for preprocessing transforms."""

import numpy as np
import pytest
import torch
from PIL import Image

from ml.src.preprocessing.transforms import build_transforms


def _dummy_image(width=320, height=240):
    x = np.linspace(0, 255, width, dtype=np.uint8)
    y = np.linspace(0, 255, height, dtype=np.uint8)
    red = np.tile(x, (height, 1))
    green = np.tile(y[:, None], (1, width))
    blue = ((red.astype(int) + green.astype(int)) % 256).astype(np.uint8)
    return Image.fromarray(np.stack([red, green, blue], axis=-1), mode="RGB")


@pytest.mark.parametrize("train", [True, False])
def test_output_shape_and_normalisation(train):
    transform = build_transforms(train=train, image_size=224)
    tensor = transform(_dummy_image())
    assert isinstance(tensor, torch.Tensor)
    assert tuple(tensor.shape) == (3, 224, 224)
    assert tensor.dtype == torch.float32
    # ImageNet-normalised values sit roughly around [-2.2, 2.7]; raw [0, 1] would be smaller.
    assert float(tensor.max()) > 1.5 or float(tensor.min()) < -1.0


def test_validation_transform_is_deterministic():
    image = _dummy_image()
    transform = build_transforms(train=False)
    first = transform(image)
    second = transform(image)
    assert torch.equal(first, second)


def test_train_transform_augments_but_keeps_shape():
    torch.manual_seed(0)
    image = _dummy_image()
    transform = build_transforms(train=True)
    outputs = [transform(image) for _ in range(12)]
    assert all(tuple(t.shape) == (3, 224, 224) for t in outputs)
    assert any(not torch.equal(outputs[0], other) for other in outputs[1:])


def test_train_augmentation_has_no_hue_or_saturation_shift():
    transform = build_transforms(train=True)
    jitters = [t for t in transform.transforms if t.__class__.__name__ == "ColorJitter"]
    assert len(jitters) == 1
    assert jitters[0].brightness is not None
    assert jitters[0].hue is None
    assert jitters[0].saturation is None
    assert jitters[0].contrast is None


def test_invalid_image_size_rejected():
    with pytest.raises(ValueError, match="image_size"):
        build_transforms(train=False, image_size=0)
