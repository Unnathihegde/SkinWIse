"""Tests for model definitions and output shapes."""

import pytest
import torch
from torch import nn

from ml.src.training.models import (
    SmallCNN,
    build_model,
    count_parameters,
    freeze_mobilenet_backbone,
    unfreeze_last_blocks,
)


def test_small_cnn_output_shape():
    model = build_model("cnn_scratch", num_classes=2, pretrained=False)
    model.eval()
    with torch.no_grad():
        output = model(torch.randn(4, 3, 224, 224))
    assert tuple(output.shape) == (4, 2)
    assert count_parameters(model) > 0
    assert count_parameters(model) < 1_000_000


def test_mobilenet_v2_output_shape_without_pretrained_weights():
    model = build_model("mobilenet_v2", num_classes=2, pretrained=False)
    model.eval()
    with torch.no_grad():
        output = model(torch.randn(2, 3, 224, 224))
    assert tuple(output.shape) == (2, 2)
    assert count_parameters(model) > 1_000_000


def test_mobilenet_freeze_and_unfreeze_helpers():
    model = build_model("mobilenet_v2", num_classes=2, pretrained=False)
    assert isinstance(model, nn.Module)
    freeze_mobilenet_backbone(model)
    assert not any(p.requires_grad for p in model.features.parameters())
    assert all(p.requires_grad for p in model.classifier.parameters())
    unfreeze_last_blocks(model, blocks=3)
    trainable_blocks = [any(p.requires_grad for p in block.parameters()) for block in model.features]
    assert any(trainable_blocks)
    assert not all(trainable_blocks)


def test_unknown_model_name_rejected():
    with pytest.raises(ValueError, match="unknown model"):
        build_model("not_a_model", num_classes=2, pretrained=False)


def test_small_cnn_is_configurable():
    model = SmallCNN(num_classes=3)
    model.eval()
    with torch.no_grad():
        assert model(torch.randn(1, 3, 64, 64)).shape == (1, 3)


def test_cnn_scratch_checkpoint_loads_in_shared_inference_loader(tmp_path):
    import json

    from ml.src.inference.model_loader import load_model_artifact

    model = build_model("cnn_scratch", num_classes=2, pretrained=False)
    torch.save({"state_dict": model.state_dict()}, tmp_path / "model.pt")
    (tmp_path / "labels.json").write_text(
        json.dumps({"labels": ["other", "acne_related"]}), encoding="utf-8"
    )
    (tmp_path / "config.json").write_text(
        json.dumps({"arch": "smallcnn", "image_size": 64}), encoding="utf-8"
    )
    loaded = load_model_artifact(tmp_path)
    assert loaded is not None
    assert loaded.model_type == "state_dict"
    assert loaded.labels == ["other", "acne_related"]
