"""Train a coarse SCIN classifier (acne-related vs other).

Run from the repository root:
    python -m ml.src.training.train --config ml/configs/cnn_scratch.yaml

Checkpoint selection uses validation case-level macro-F1 only. The test split
is evaluated once, after training, using the selected checkpoint.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml
from torch import nn
from torch.utils.data import DataLoader

from ml.src.data.dataset import Sample, SkinImageDataset, load_manifest
from ml.src.data.split import GroupRecord, split_by_group
from ml.src.evaluation.metrics import (
    aggregate_case_probabilities,
    metrics_from_probabilities,
)
from ml.src.preprocessing.transforms import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    build_transforms,
)
from ml.src.training.models import (
    backbone_parameters,
    build_model,
    count_parameters,
    freeze_mobilenet_backbone,
    head_parameters,
    unfreeze_last_blocks,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
CLASS_NAMES = ("other", "acne_related")
LABEL_DEFINITION = (
    "Derived from SCIN dermatologist_skin_condition_on_label_name: acne_related if any "
    "condition is in the acneiform/follicular set (acne, acne keloidalis, acne urticata, "
    "acneiform eruption, folliculitis subtypes, perifolliculitis, rosacea, perioral "
    "dermatitis); other if at least one dermatologist label exists and none match; cases "
    "with an empty label list are excluded."
)


def resolve_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = resolve_path(path)
    if not config_path.is_file():
        raise FileNotFoundError(f"config not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise TypeError("config must be a YAML mapping")
    for key in ("experiment", "model", "data", "training", "artifacts_dir"):
        if key not in config:
            raise ValueError(f"config missing required key {key!r}")
    return config


def make_loader(
    dataset: SkinImageDataset, batch_size: int, shuffle: bool, seed: int, num_workers: int
) -> DataLoader:
    generator = torch.Generator()
    generator.manual_seed(seed)
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=num_workers,
        generator=generator,
    )


def compute_class_weights(labels: list[int]) -> torch.Tensor:
    counts = np.bincount(np.asarray(labels, dtype=np.int64), minlength=2).astype(np.float64)
    if counts[0] == 0 or counts[1] == 0:
        raise ValueError(
            f"training split must contain both classes; got counts {counts.astype(int).tolist()}"
        )
    weights = counts.sum() / (2.0 * counts)
    return torch.tensor(weights, dtype=torch.float32)


def train_one_epoch(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
) -> tuple[float, np.ndarray, np.ndarray]:
    model.train()
    total_loss = 0.0
    total = 0
    all_probs: list[np.ndarray] = []
    all_labels: list[np.ndarray] = []
    for images, labels, _, _ in loader:
        images = images.to(device)
        labels = labels.to(device)
        optimizer.zero_grad(set_to_none=True)
        logits = model(images)
        loss = criterion(logits, labels)
        loss.backward()
        optimizer.step()
        total_loss += float(loss.item()) * len(labels)
        total += len(labels)
        all_probs.append(torch.softmax(logits.detach(), dim=1).cpu().numpy())
        all_labels.append(labels.detach().cpu().numpy())
    return total_loss / max(total, 1), np.concatenate(all_probs), np.concatenate(all_labels)


@torch.no_grad()
def predict_dataset(
    model: nn.Module, loader: DataLoader, device: torch.device
) -> tuple[np.ndarray, np.ndarray, list[str], list[str], float]:
    model.eval()
    probs: list[np.ndarray] = []
    labels_all: list[np.ndarray] = []
    case_ids: list[str] = []
    paths: list[str] = []
    started = time.perf_counter()
    for images, labels, batch_cases, batch_paths in loader:
        logits = model(images.to(device))
        probs.append(torch.softmax(logits, dim=1).cpu().numpy())
        labels_all.append(labels.numpy())
        case_ids.extend(batch_cases)
        paths.extend(batch_paths)
    elapsed = time.perf_counter() - started
    return (
        np.concatenate(probs),
        np.concatenate(labels_all),
        case_ids,
        paths,
        elapsed,
    )


def evaluate_split(
    model: nn.Module, loader: DataLoader, device: torch.device, criterion: nn.Module
) -> dict[str, Any]:
    probs, labels, case_ids, _, elapsed = predict_dataset(model, loader, device)
    image_metrics = metrics_from_probabilities(probs, labels, class_names=CLASS_NAMES)
    _, case_probs, case_labels = aggregate_case_probabilities(case_ids, probs, labels)
    case_metrics = metrics_from_probabilities(case_probs, case_labels, class_names=CLASS_NAMES)
    return {
        "image_metrics": image_metrics,
        "case_metrics": case_metrics,
        "loss": float(-np.log(np.clip(probs[np.arange(len(labels)), labels], 1e-12, 1.0)).mean()),
        "inference_seconds": elapsed,
        "n_images": len(labels),
        "n_cases": len(case_labels),
    }


def benchmark_forward_ms(model: nn.Module, image_size: int, runs: int = 30) -> float:
    model.eval()
    dummy = torch.randn(1, 3, image_size, image_size)
    with torch.no_grad():
        for _ in range(3):
            model(dummy)
        started = time.perf_counter()
        for _ in range(runs):
            model(dummy)
    return (time.perf_counter() - started) * 1000.0 / runs


def build_split(
    samples: list[Sample], seed: int, fractions: list[float], artifacts_dir: Path
) -> tuple[dict[str, list[Sample]], dict[str, str]]:
    records = [GroupRecord(case_id=s.case_id, label=s.label) for s in samples]
    split_map = split_by_group(records, seed=seed, fractions=tuple(fractions))
    grouped: dict[str, list[Sample]] = {"train": [], "val": [], "test": []}
    for sample in samples:
        grouped[split_map[sample.case_id]].append(sample)

    split_path = artifacts_dir / "split.csv"
    with split_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["case_id", "split", "label"])
        seen: set[str] = set()
        for sample in samples:
            if sample.case_id in seen:
                continue
            seen.add(sample.case_id)
            writer.writerow([sample.case_id, split_map[sample.case_id], sample.label])
    return grouped, split_map


def build_optimizer(
    model: nn.Module,
    model_name: str,
    lr: float,
    weight_decay: float,
    fine_tune_lr: float,
    unfrozen: bool,
) -> torch.optim.Optimizer:
    if model_name == "mobilenet_v2" and unfrozen:
        groups = [
            {"params": backbone_parameters(model), "lr": fine_tune_lr},
            {"params": head_parameters(model), "lr": lr},
        ]
        return torch.optim.AdamW(groups, weight_decay=weight_decay)
    params = [p for p in model.parameters() if p.requires_grad]
    return torch.optim.AdamW(params, lr=lr, weight_decay=weight_decay)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="YAML config path")
    parser.add_argument(
        "--time-budget-seconds",
        type=float,
        default=None,
        help="override the training time budget from the config",
    )
    parser.add_argument("--artifacts-dir", default=None, help="override output directory")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_config(args.config)
    experiment = str(config["experiment"])
    model_name = str(config["model"])
    seed = int(config.get("seed", 42))
    data_cfg = config["data"]
    train_cfg = config["training"]
    artifacts_dir = resolve_path(args.artifacts_dir or config["artifacts_dir"])
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    image_size = int(data_cfg.get("image_size", 224))
    manifest_path = resolve_path(data_cfg["manifest"])
    data_root = resolve_path(data_cfg["root"])
    fractions = [float(value) for value in data_cfg.get("split_fractions", [0.7, 0.15, 0.15])]
    epochs = int(train_cfg["epochs"])
    batch_size = int(train_cfg.get("batch_size", 32))
    lr = float(train_cfg.get("lr", 1e-3))
    weight_decay = float(train_cfg.get("weight_decay", 1e-4))
    freeze_epochs = int(train_cfg.get("freeze_epochs", 0))
    fine_tune_lr = float(train_cfg.get("fine_tune_lr", lr / 10))
    unfreeze_blocks = int(train_cfg.get("unfreeze_blocks", 3))
    pretrained = bool(train_cfg.get("pretrained", model_name == "mobilenet_v2"))
    num_workers = int(train_cfg.get("num_workers", 0))
    time_budget = float(
        args.time_budget_seconds
        if args.time_budget_seconds is not None
        else train_cfg.get("time_budget_seconds", 600)
    )
    if epochs < 1:
        raise ValueError("epochs must be >= 1")

    set_seed(seed)
    device = torch.device("cpu")
    torch.set_num_threads(max(1, min(torch.get_num_threads(), 8)))

    samples = load_manifest(manifest_path)
    grouped, _ = build_split(samples, seed, fractions, artifacts_dir)
    if not grouped["train"] or not grouped["val"] or not grouped["test"]:
        raise ValueError(
            "empty split after grouping: "
            + str({name: len(rows) for name, rows in grouped.items()})
        )

    train_transform = build_transforms(train=True, image_size=image_size)
    eval_transform = build_transforms(train=False, image_size=image_size)
    datasets = {
        "train": SkinImageDataset(grouped["train"], data_root, train_transform),
        "val": SkinImageDataset(grouped["val"], data_root, eval_transform),
        "test": SkinImageDataset(grouped["test"], data_root, eval_transform),
    }
    loaders = {
        "train": make_loader(datasets["train"], batch_size, True, seed, num_workers),
        "val": make_loader(datasets["val"], batch_size, False, seed, num_workers),
        "test": make_loader(datasets["test"], batch_size, False, seed, num_workers),
    }

    case_counts = {
        name: len({sample.case_id for sample in rows}) for name, rows in grouped.items()
    }
    image_counts = {name: len(rows) for name, rows in grouped.items()}
    class_counts = {
        name: {
            CLASS_NAMES[label]: sum(1 for sample in rows if sample.label == label)
            for label in (0, 1)
        }
        for name, rows in grouped.items()
    }
    print(
        f"[{experiment}] cases train/val/test = "
        f"{case_counts['train']}/{case_counts['val']}/{case_counts['test']} | images = "
        f"{image_counts['train']}/{image_counts['val']}/{image_counts['test']}"
    )

    train_labels = [sample.label for sample in grouped["train"]]
    class_weights = compute_class_weights(train_labels)
    criterion = nn.CrossEntropyLoss(weight=class_weights.to(device))
    print(f"[{experiment}] class weights (other, acne_related) = {class_weights.tolist()}")

    model = build_model(model_name, num_classes=2, pretrained=pretrained).to(device)
    total_parameters = count_parameters(model)
    model.train()
    frozen_phase = model_name == "mobilenet_v2" and freeze_epochs > 0
    if frozen_phase:
        freeze_mobilenet_backbone(model)
    optimizer = build_optimizer(model, model_name, lr, weight_decay, fine_tune_lr, unfrozen=False)
    unfrozen = False

    checkpoint_path = artifacts_dir / "model.pt"
    best_val_f1 = -1.0
    best_epoch = 0
    history: list[dict[str, Any]] = []
    epochs_completed = 0
    stopped_by_budget = False
    training_started = time.perf_counter()

    for epoch in range(1, epochs + 1):
        if epoch > 1 and (time.perf_counter() - training_started) >= time_budget:
            stopped_by_budget = True
            print(f"[{experiment}] time budget {time_budget:.0f}s reached; stopping before epoch {epoch}")
            break

        if frozen_phase and epoch == freeze_epochs + 1:
            unfreeze_last_blocks(model, unfreeze_blocks)
            optimizer = build_optimizer(
                model, model_name, lr, weight_decay, fine_tune_lr, unfrozen=True
            )
            unfrozen = True
            print(f"[{experiment}] epoch {epoch}: unfroze last {unfreeze_blocks} blocks, lr={fine_tune_lr}")

        phase = "frozen" if (frozen_phase and not unfrozen) else ("fine_tune" if frozen_phase else "full")
        lrs = sorted({round(group["lr"], 8) for group in optimizer.param_groups})
        epoch_started = time.perf_counter()
        train_loss, train_probs, train_labels_arr = train_one_epoch(
            model, loaders["train"], criterion, optimizer, device
        )
        train_metrics = metrics_from_probabilities(train_probs, train_labels_arr, CLASS_NAMES)
        val_result = evaluate_split(model, loaders["val"], device, criterion)
        epoch_seconds = time.perf_counter() - epoch_started
        epochs_completed = epoch
        val_case_f1 = val_result["case_metrics"]["f1_macro"]
        val_image_f1 = val_result["image_metrics"]["f1_macro"]
        improved = val_case_f1 > best_val_f1
        if improved:
            best_val_f1 = val_case_f1
            best_epoch = epoch
            torch.save(
                {
                    "model_name": model_name,
                    "state_dict": model.state_dict(),
                    "class_names": list(CLASS_NAMES),
                    "image_size": image_size,
                    "config": config,
                    "epoch": epoch,
                    "val_case_macro_f1": val_case_f1,
                    "val_image_macro_f1": val_image_f1,
                },
                checkpoint_path,
            )
        history.append(
            {
                "epoch": epoch,
                "phase": phase,
                "lrs": lrs,
                "train_loss": round(train_loss, 5),
                "train_image_macro_f1": round(train_metrics["f1_macro"], 5),
                "val_loss": round(val_result["loss"], 5),
                "val_image_macro_f1": round(val_image_f1, 5),
                "val_case_macro_f1": round(val_case_f1, 5),
                "epoch_seconds": round(epoch_seconds, 2),
                "selected": improved,
            }
        )
        print(
            f"[{experiment}] epoch {epoch}/{epochs} ({phase}) loss={train_loss:.4f} "
            f"val_case_macro_f1={val_case_f1:.4f} val_image_macro_f1={val_image_f1:.4f} "
            f"time={epoch_seconds:.1f}s{' *best' if improved else ''}"
        )

    training_seconds = time.perf_counter() - training_started
    if best_epoch == 0:
        raise RuntimeError("training finished without producing a checkpoint")

    # Single evaluation of the test split with the validation-selected checkpoint.
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    eval_model = build_model(model_name, num_classes=2, pretrained=False)
    eval_model.load_state_dict(checkpoint["state_dict"])
    eval_model.to(device).eval()

    test_probs, test_labels, test_cases, _, test_inference_seconds = predict_dataset(
        eval_model, loaders["test"], device
    )
    test_image_metrics = metrics_from_probabilities(test_probs, test_labels, CLASS_NAMES)
    aggregated_ids, case_probs, case_labels = aggregate_case_probabilities(
        test_cases, test_probs, test_labels
    )
    test_case_metrics = metrics_from_probabilities(case_probs, case_labels, CLASS_NAMES)

    # Also capture validation metrics of the selected checkpoint (from history).
    selected_history = next(row for row in history if row["epoch"] == best_epoch)
    forward_ms = benchmark_forward_ms(eval_model, image_size)
    model_size_mb = checkpoint_path.stat().st_size / 1e6

    labels_payload = {
        "labels": list(CLASS_NAMES),
        "class_names": list(CLASS_NAMES),
        "positive_class": "acne_related",
        "label_definition": LABEL_DEFINITION,
        "image_size": image_size,
        "model": model_name,
        "experiment": experiment,
        "attribution": (
            "Contains information from the SCIN dataset (Google LLC), used under the "
            "SCIN Data Use License; images resized and labels regrouped by SkinWise."
        ),
    }
    write_json(artifacts_dir / "labels.json", labels_payload)
    write_json(
        artifacts_dir / "config.json",
        {
            "arch": "smallcnn" if model_name == "cnn_scratch" else model_name,
            "model_type": model_name,
            "image_size": image_size,
            "mean": list(IMAGENET_MEAN),
            "std": list(IMAGENET_STD),
            "model_version": f"scin-{experiment}-epoch{best_epoch}",
            "experiment": experiment,
        },
    )

    metrics_payload = {
        "experiment": experiment,
        "model": model_name,
        "seed": seed,
        "primary_metric": "test case-level macro-F1 (checkpoint selected on validation case-level macro-F1)",
        "split": {
            "strategy": "group by case_id, stratified by label, deterministic seed",
            "fractions": fractions,
            "cases": case_counts,
            "images": image_counts,
            "class_counts": class_counts,
        },
        "training": {
            "epochs_configured": epochs,
            "epochs_completed": epochs_completed,
            "best_epoch": best_epoch,
            "freeze_epochs": freeze_epochs,
            "unfreeze_blocks": unfreeze_blocks,
            "lr": lr,
            "fine_tune_lr": fine_tune_lr,
            "batch_size": batch_size,
            "time_budget_seconds": time_budget,
            "stopped_by_budget": stopped_by_budget,
            "training_seconds": round(training_seconds, 2),
            "class_weights": {
                CLASS_NAMES[index]: float(weight) for index, weight in enumerate(class_weights)
            },
            "pretrained_backbone": pretrained,
            "history": history,
        },
        "validation": {
            "best_epoch": best_epoch,
            "case_level_macro_f1": selected_history["val_case_macro_f1"],
            "image_level_macro_f1": selected_history["val_image_macro_f1"],
        },
        "test": {
            "case_level": {
                **test_case_metrics,
                "unit": "case (image probabilities averaged per case; primary)",
                "n_cases": len(case_labels),
            },
            "image_level": {
                **test_image_metrics,
                "unit": "image (secondary, not the primary metric)",
                "n_images": len(test_labels),
            },
        },
        "model_stats": {
            "parameters": int(total_parameters),
            "checkpoint_size_mb": round(model_size_mb, 3),
            "cpu_forward_ms_per_image": round(forward_ms, 3),
            "cpu_forward_note": "model forward pass only, batch size 1, mean of 30 runs after 3 warm-ups, CPU",
            "cpu_test_end_to_end_seconds": round(test_inference_seconds, 3),
            "cpu_test_end_to_end_ms_per_image": round(
                1000.0 * test_inference_seconds / max(len(test_labels), 1), 3
            ),
        },
        "test_cases_written": len(aggregated_ids),
        "attribution": labels_payload["attribution"],
    }
    write_json(artifacts_dir / "metrics.json", metrics_payload)

    print(
        f"[{experiment}] TEST (case-level, primary): "
        f"acc={test_case_metrics['accuracy']:.4f} "
        f"precision={test_case_metrics['precision_macro']:.4f} "
        f"recall={test_case_metrics['recall_macro']:.4f} "
        f"f1_macro={test_case_metrics['f1_macro']:.4f}"
    )
    print(
        f"[{experiment}] TEST (image-level, secondary): "
        f"acc={test_image_metrics['accuracy']:.4f} "
        f"f1_macro={test_image_metrics['f1_macro']:.4f}"
    )
    print(
        f"[{experiment}] completed {epochs_completed} epochs "
        f"(best={best_epoch}), training_seconds={training_seconds:.1f}, "
        f"stopped_by_budget={stopped_by_budget}"
    )
    print(f"[{experiment}] artifacts: {artifacts_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
