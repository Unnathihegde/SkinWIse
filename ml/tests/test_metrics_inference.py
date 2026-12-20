"""Tests for metrics aggregation and the shared inference interface."""

import json

import numpy as np
import pytest
import torch

from ml.src.evaluation.metrics import (
    aggregate_case_probabilities,
    classification_metrics,
    metrics_from_probabilities,
)
from ml.src.inference import (
    ModelLoader,
    ModelUnavailableError,
    SkinConcernClassifier,
)
from ml.src.inference.model_loader import load_model_artifact
from ml.src.training.models import build_model


def test_aggregate_case_probabilities_averages_per_case():
    case_ids = ["a", "a", "b"]
    probs = [[0.9, 0.1], [0.7, 0.3], [0.2, 0.8]]
    labels = [0, 0, 1]
    ordered_ids, case_probs, case_labels = aggregate_case_probabilities(case_ids, probs, labels)
    assert list(ordered_ids) == ["a", "b"]
    assert case_probs[0].tolist() == pytest.approx([0.8, 0.2])
    assert case_probs[1].tolist() == pytest.approx([0.2, 0.8])
    assert case_labels.tolist() == [0, 1]


def test_aggregate_rejects_inconsistent_case_labels():
    with pytest.raises(ValueError, match="inconsistent labels"):
        aggregate_case_probabilities(["a", "a"], [[0.5, 0.5], [0.5, 0.5]], [0, 1])


def test_classification_metrics_structure():
    metrics = classification_metrics([0, 0, 1, 1], [0, 1, 1, 1])
    for key in (
        "accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
        "per_class",
        "confusion_matrix",
        "support",
    ):
        assert key in metrics
    assert metrics["confusion_matrix"] == [[1, 1], [0, 2]]
    assert metrics["support"] == 4
    assert "other" in metrics["per_class"] and "acne_related" in metrics["per_class"]


def test_metrics_from_probabilities_uses_argmax():
    metrics = metrics_from_probabilities([[0.9, 0.1], [0.1, 0.9]], [0, 1])
    assert metrics["accuracy"] == 1.0
    assert metrics["f1_macro"] == 1.0


def test_inference_reports_unavailable_without_checkpoint(tmp_path):
    assert load_model_artifact(tmp_path) is None
    classifier = SkinConcernClassifier(ModelLoader(tmp_path))
    assert classifier.is_available is False
    assert classifier.error is not None
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    with pytest.raises(ModelUnavailableError):
        classifier.predict(image)


def test_inference_predicts_with_shared_interface(tmp_path):
    model = build_model("mobilenet_v2", num_classes=2, pretrained=False)
    torch.save({"state_dict": model.state_dict()}, tmp_path / "model.pt")
    (tmp_path / "labels.json").write_text(
        json.dumps({"labels": ["other", "acne_related"]}), encoding="utf-8"
    )
    (tmp_path / "config.json").write_text(
        json.dumps({"arch": "mobilenet_v2", "image_size": 64}), encoding="utf-8"
    )
    classifier = SkinConcernClassifier(ModelLoader(tmp_path))
    image = np.full((80, 60, 3), 120, dtype=np.uint8)
    predictions = classifier.predict(image, top_k=3)
    assert {p.label for p in predictions} == {"other", "acne_related"}
    assert [p.rank for p in predictions] == [1, 2]
    assert sum(p.confidence for p in predictions) == pytest.approx(1.0, abs=1e-4)
