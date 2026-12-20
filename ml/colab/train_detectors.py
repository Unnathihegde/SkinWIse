"""Google Colab (GPU) runner: prepare, train, and evaluate both detectors.

How to use
----------
1. Upload/clone the SkinWise repository into Colab at ``/content/SkinWise``
   (or set the ``SKINWISE_REPO_DIR`` environment variable to its location).
   The repository must contain ``ml/configs/detection_sources.yaml`` and the
   ``ml/src/detection`` package.
2. In Colab: Runtime -> Change runtime type -> T4 GPU (or better).
3. Open the Secrets panel (key icon on the left) and add
   ``ROBOFLOW_API_KEY``; enable notebook access for that secret.
4. Paste this entire file into one cell and run it.

The script installs the detection packages, prepares the datasets with
``ml.src.detection.prepare_data``, trains YOLOv8n for each available detector
(default 60 epochs, early-stopping patience 15), evaluates on the TEST split,
and writes real artefacts into ``ml/artifacts/``:
  * detector_acne.pt / detector_dark_circle.pt (only if trained)
  * detectors.json (real metrics, model sizes, wall-clock training times)
  * detectors.zip (the available .pt files + detectors.json), downloaded via
    Colab's files API when available.

The config rejects ACNE04-derived acne sources, so unless a permitted acne
dataset is added and accepted, ``detector_acne.pt`` is not produced and
detectors.json records its status as ``not_trained`` with the reason.
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import subprocess
import sys
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

# ---- Editable run settings -------------------------------------------------
REPO_DIR = Path(os.environ.get("SKINWISE_REPO_DIR", "/content/SkinWise"))
EPOCHS = 60
BATCH = 16
IMGSZ = 640
SEED = 42
PATIENCE = 15
CONF_THRESHOLD = 0.25
MATCH_IOU = 0.5
DETECTORS = ("acne", "dark_circle")
# ----------------------------------------------------------------------------


def _install_dependencies() -> None:
    # Do not install requirements-ml.txt here: it pins CPU-only torch wheels,
    # which would replace Colab's CUDA PyTorch build. Install only the task
    # packages and keep Colab's GPU torch.
    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-q",
            "ultralytics==8.4.250",
            "roboflow==1.7.5",
            "pyyaml",
            "Pillow",
        ]
    )


def _read_roboflow_key() -> str:
    key = os.environ.get("ROBOFLOW_API_KEY", "").strip()
    try:
        from google.colab import userdata
    except Exception:  # noqa: BLE001 - google.colab only exists inside Colab
        userdata = None
    if userdata is not None:
        try:
            secret = userdata.get("ROBOFLOW_API_KEY")
        except Exception:  # noqa: BLE001 - missing secret/access error falls back to env
            secret = None
        if secret:
            key = str(secret).strip()
    if not key:
        raise RuntimeError(
            "ROBOFLOW_API_KEY was not found. Add it in Colab Secrets (key icon) "
            "and enable notebook access, then rerun this cell."
        )
    os.environ["ROBOFLOW_API_KEY"] = key
    return key


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _runtime_info() -> dict[str, object]:
    info: dict[str, object] = {
        "python": sys.version.split()[0],
        "ultralytics": _package_version("ultralytics"),
        "roboflow": _package_version("roboflow"),
        "torch": _package_version("torch"),
    }
    try:
        import torch

        info["cuda_available"] = bool(torch.cuda.is_available())
        info["gpu"] = (
            torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        )
    except Exception:  # noqa: BLE001 - runtime metadata only
        info["cuda_available"] = False
        info["gpu"] = None
    return info


def _detector_model_version(detector: str, generated_at: datetime) -> str:
    return f"detector_{detector}-{generated_at.strftime('%Y-%m-%d')}"


def _run(command: list[str], repo_dir: Path) -> tuple[int, float]:
    print("$ " + " ".join(command), flush=True)
    started = time.perf_counter()
    completed = subprocess.run(command, cwd=str(repo_dir), check=False)
    elapsed = time.perf_counter() - started
    print(f"[exit {completed.returncode}] {elapsed:.2f}s", flush=True)
    return completed.returncode, elapsed


def main() -> None:
    if not (REPO_DIR / "ml" / "configs" / "detection_sources.yaml").is_file():
        raise RuntimeError(
            f"SkinWise repository not found at {REPO_DIR}. Upload/clone it there "
            "or set SKINWISE_REPO_DIR to the repository root."
        )

    print("[colab] step 1/4: installing detection dependencies", flush=True)
    _install_dependencies()
    _read_roboflow_key()

    os.chdir(REPO_DIR)
    if str(REPO_DIR) not in sys.path:
        sys.path.insert(0, str(REPO_DIR))

    import yaml

    config_path = REPO_DIR / "ml" / "configs" / "detection_sources.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    out_dir = REPO_DIR / "ml" / "datasets" / "detection"
    artifacts_dir = REPO_DIR / "ml" / "artifacts"
    runs_dir = artifacts_dir / "detection_runs"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    print("[colab] step 2/4: preparing datasets", flush=True)
    prepare_rc, prepare_seconds = _run(
        [
            sys.executable,
            "-m",
            "ml.src.detection.prepare_data",
            "--config",
            str(config_path),
            "--out-dir",
            str(out_dir),
            "--detector",
            "all",
            "--allow-partial",
        ],
        REPO_DIR,
    )
    print(
        f"[colab] prepare_data exit={prepare_rc} wall_time={prepare_seconds:.2f}s",
        flush=True,
    )

    generated_at = datetime.now(UTC)
    detectors_summary: dict[str, object] = {}
    for detector in DETECTORS:
        data_yaml = out_dir / f"data_{detector}.yaml"
        weights_path = artifacts_dir / f"detector_{detector}.pt"
        if weights_path.exists():
            weights_path.unlink()
        rejected = [
            str(source.get("id"))
            for source in config.get("sources", [])
            if source.get("detector") == detector
            and str(source.get("decision", "")).lower() == "rejected"
        ]
        if not data_yaml.is_file():
            reason = (
                f"no prepared dataset at {data_yaml}; rejected configured sources: "
                f"{', '.join(rejected) if rejected else 'none'}. See "
                "ml/DATASET_RIGHTS.md and the prepare_data output above."
            )
            print(f"[colab] {detector}: NOT TRAINED - {reason}", flush=True)
            detectors_summary[f"detector_{detector}"] = {
                "status": "not_trained",
                "model_version": None,
                "reason": reason,
                "metrics": None,
            }
            continue

        print(f"[colab] step 3/4: training detector_{detector}", flush=True)
        train_rc, train_seconds = _run(
            [
                sys.executable,
                "-m",
                "ml.src.detection.train",
                "--data",
                str(data_yaml),
                "--epochs",
                str(EPOCHS),
                "--batch",
                str(BATCH),
                "--imgsz",
                str(IMGSZ),
                "--seed",
                str(SEED),
                "--patience",
                str(PATIENCE),
                "--project",
                str(runs_dir),
                "--name",
                f"{detector}_colab",
                "--copy-best-to",
                str(weights_path),
            ],
            REPO_DIR,
        )
        if train_rc != 0 or not weights_path.is_file():
            reason = (
                f"training failed (exit {train_rc}) or did not produce best.pt; "
                "no metrics are reported"
            )
            print(f"[colab] {detector}: NOT TRAINED - {reason}", flush=True)
            detectors_summary[f"detector_{detector}"] = {
                "status": "training_failed",
                "model_version": None,
                "reason": reason,
                "training_time_seconds": round(train_seconds, 2),
                "metrics": None,
            }
            continue

        print(f"[colab] step 4/4: evaluating detector_{detector} on TEST", flush=True)
        eval_json = artifacts_dir / f"eval_detector_{detector}.json"
        eval_rc, eval_seconds = _run(
            [
                sys.executable,
                "-m",
                "ml.src.detection.evaluate",
                "--data",
                str(data_yaml),
                "--weights",
                str(weights_path),
                "--label",
                f"detector_{detector}",
                "--imgsz",
                str(IMGSZ),
                "--batch",
                str(BATCH),
                "--conf",
                str(CONF_THRESHOLD),
                "--match-iou",
                str(MATCH_IOU),
                "--seed",
                str(SEED),
                "--output-json",
                str(eval_json),
            ],
            REPO_DIR,
        )
        metrics = None
        eval_error = None
        if eval_rc == 0 and eval_json.is_file():
            metrics = json.loads(eval_json.read_text(encoding="utf-8"))
        else:
            eval_error = f"evaluation exited {eval_rc}"

        size_bytes = weights_path.stat().st_size
        detectors_summary[f"detector_{detector}"] = {
            "status": "trained",
            "model_version": _detector_model_version(detector, generated_at),
            "weights": weights_path.name,
            "model_size_bytes": size_bytes,
            "model_size_mb": round(size_bytes / (1024 * 1024), 3),
            "training_time_seconds": round(train_seconds, 2),
            "evaluation_time_seconds": round(eval_seconds, 2),
            "evaluation_error": eval_error,
            "training_config": {
                "model": "yolov8n.pt",
                "epochs": EPOCHS,
                "batch": BATCH,
                "imgsz": IMGSZ,
                "seed": SEED,
                "patience": PATIENCE,
                "hsv_h": 0.0,
                "fliplr": 0.5,
            },
            "data_yaml": str(data_yaml.relative_to(REPO_DIR)),
            "metrics": metrics,
        }
        print(
            f"[colab] detector_{detector}: trained weights={weights_path} "
            f"size={size_bytes} bytes time={train_seconds:.2f}s metrics={metrics}",
            flush=True,
        )

    payload = {
        "generated_at": generated_at.isoformat(),
        "seed": SEED,
        "confidence_threshold": CONF_THRESHOLD,
        "match_iou_threshold": MATCH_IOU,
        "prepare_data_exit": prepare_rc,
        "prepare_data_seconds": round(prepare_seconds, 2),
        "runtime": _runtime_info(),
        "detectors": detectors_summary,
    }
    json_path = artifacts_dir / "detectors.json"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    zip_path = artifacts_dir / "detectors.zip"
    members = [json_path]
    for detector in DETECTORS:
        candidate = artifacts_dir / f"detector_{detector}.pt"
        if candidate.is_file():
            members.append(candidate)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as archive:
        for member in members:
            archive.write(member, arcname=member.name)
    print(f"[colab] wrote {json_path}", flush=True)
    print(f"[colab] wrote {zip_path} ({zip_path.stat().st_size} bytes)", flush=True)
    print(f"[colab] zip members: {[member.name for member in members]}", flush=True)

    try:
        from google.colab import files

        files.download(str(zip_path))
    except Exception:  # noqa: BLE001 - downloading only works inside Colab
        print(
            f"[colab] Download {zip_path} from the Colab file browser.",
            flush=True,
        )


if __name__ == "__main__":
    main()
