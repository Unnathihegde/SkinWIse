"""SkinWise environment smoke test.

Run this with the project virtual environment interpreter:

    .venv\\Scripts\\python.exe scripts\\env_smoke_test.py

It verifies that:
  1. every key library can be imported and reports a version;
  2. only the headless OpenCV distribution is installed;
  3. PyTorch can report CUDA availability and run a small tensor operation;
  4. OpenCV can run a small image operation.

The script prints a readable report and exits with a non-zero status if any
check fails. It does not download datasets, model weights, or train anything.
"""

from __future__ import annotations

import importlib
import platform
import re
import sys
from importlib import metadata

# (distribution name on PyPI, import name, group)
KEY_PACKAGES: list[tuple[str, str, str]] = [
    # base
    ("numpy", "numpy", "base"),
    ("pandas", "pandas", "base"),
    ("pillow", "PIL", "base"),
    ("pyyaml", "yaml", "base"),
    ("tqdm", "tqdm", "base"),
    # ml
    ("matplotlib", "matplotlib", "ml"),
    ("seaborn", "seaborn", "ml"),
    ("scikit-learn", "sklearn", "ml"),
    ("torch", "torch", "ml"),
    ("torchvision", "torchvision", "ml"),
    ("opencv-python-headless", "cv2", "ml"),
    ("ultralytics", "ultralytics", "ml"),
    ("jupyter", "jupyter", "ml"),
    ("ipykernel", "ipykernel", "ml"),
    # backend
    ("fastapi", "fastapi", "backend"),
    ("uvicorn", "uvicorn", "backend"),
    ("pydantic", "pydantic", "backend"),
    ("pydantic-settings", "pydantic_settings", "backend"),
    ("sqlalchemy", "sqlalchemy", "backend"),
    ("alembic", "alembic", "backend"),
    ("psycopg", "psycopg", "backend"),
    ("argon2-cffi", "argon2", "backend"),
    ("python-multipart", "multipart", "backend"),
    ("pyjwt", "jwt", "backend"),
    # dev
    ("pytest", "pytest", "dev"),
    ("pytest-cov", "pytest_cov", "dev"),
    ("httpx", "httpx", "dev"),
    ("ruff", "ruff", "dev"),
]

# OpenCV GUI and headless distributions both provide the same `cv2` package.
GUARDED_OPENCV_PACKAGES = ("opencv-python", "opencv-python-headless")


def normalize_dist_name(name: str) -> str:
    """Normalize a distribution name per PEP 503 (lowercase, single dashes)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def installed_distribution_names() -> set[str]:
    """Return the normalized names of all installed distributions."""
    names: set[str] = set()
    for dist in metadata.distributions():
        raw_name = dist.metadata.get("Name")
        if raw_name:
            names.add(normalize_dist_name(raw_name))
    return names


def check_imports() -> tuple[list[str], dict[str, str]]:
    """Import every key package and collect versions and failures."""
    failures: list[str] = []
    versions: dict[str, str] = {}

    print("=" * 72)
    print("KEY LIBRARY IMPORTS")
    print("=" * 72)
    print(f"{'group':8s} {'distribution':24s} {'module':18s} {'version':14s} status")
    print("-" * 72)

    for dist_name, module_name, group in KEY_PACKAGES:
        status = "OK"
        try:
            module = importlib.import_module(module_name)
            try:
                version = metadata.version(dist_name)
            except metadata.PackageNotFoundError:
                version = str(getattr(module, "__version__", "unknown"))
            versions[dist_name] = version
        except Exception as exc:  # noqa: BLE001 - report every failure, then exit non-zero
            version = "-"
            status = f"FAIL ({type(exc).__name__}: {exc})"
            failures.append(f"import {dist_name} ({module_name}): {type(exc).__name__}: {exc}")

        print(f"{group:8s} {dist_name:24s} {module_name:18s} {version:14s} {status}")

    return failures, versions


def check_opencv_conflict() -> list[str]:
    """Ensure exactly one OpenCV distribution is installed (the headless one)."""
    failures: list[str] = []
    installed = installed_distribution_names()
    present = [name for name in GUARDED_OPENCV_PACKAGES if name in installed]

    print()
    print("=" * 72)
    print("OPENCV DISTRIBUTION CHECK")
    print("=" * 72)
    print("installed OpenCV distributions: " + (", ".join(present) if present else "none"))

    if "opencv-python-headless" not in installed:
        failures.append("opencv-python-headless is not installed")
    if "opencv-python" in installed:
        failures.append(
            "opencv-python (GUI build) is installed alongside opencv-python-headless; "
            "keep only the headless build"
        )
    if not failures:
        print("OK: exactly one OpenCV distribution is installed (headless).")

    return failures


def check_torch() -> list[str]:
    """Report CUDA availability and run a small tensor operation."""
    failures: list[str] = []
    print()
    print("=" * 72)
    print("PYTORCH CHECK")
    print("=" * 72)
    try:
        import torch

        cuda_available = torch.cuda.is_available()
        print(f"torch version: {torch.__version__}")
        print(f"torch.cuda.is_available(): {cuda_available}")
        print(f"torch.version.cuda: {torch.version.cuda}")

        a = torch.tensor([[1.0, 2.0], [3.0, 4.0]])
        b = torch.tensor([[5.0, 6.0], [7.0, 8.0]])
        result = a @ b
        expected = torch.tensor([[19.0, 22.0], [43.0, 50.0]])

        if tuple(result.shape) != (2, 2):
            raise AssertionError(f"unexpected tensor shape: {tuple(result.shape)}")
        if not torch.allclose(result, expected):
            raise AssertionError(f"unexpected matmul result: {result.tolist()}")

        print(f"tensor matmul: {a.tolist()} @ {b.tolist()} = {result.tolist()} OK")
    except Exception as exc:  # noqa: BLE001 - report failure, then exit non-zero
        failures.append(f"torch check: {type(exc).__name__}: {exc}")
        print(f"FAIL: {type(exc).__name__}: {exc}")

    return failures


def check_cv2() -> list[str]:
    """Run a small OpenCV operation on a synthetic image."""
    failures: list[str] = []
    print()
    print("=" * 72)
    print("OPENCV CHECK")
    print("=" * 72)
    try:
        import cv2
        import numpy as np

        # Synthetic 10x10 BGR image with a 6-row x 4-column bright rectangle.
        image = np.zeros((10, 10, 3), dtype=np.uint8)
        image[2:8, 3:7] = (255, 100, 50)

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        resized = cv2.resize(gray, (20, 20), interpolation=cv2.INTER_NEAREST)
        non_zero = int(np.count_nonzero(resized))

        if gray.shape != (10, 10):
            raise AssertionError(f"unexpected grayscale shape: {gray.shape}")
        if resized.shape != (20, 20):
            raise AssertionError(f"unexpected resized shape: {resized.shape}")
        # 6 * 4 = 24 bright pixels; nearest-neighbour 2x upscale gives 96.
        if non_zero != 96:
            raise AssertionError(f"expected 96 non-zero pixels, got {non_zero}")

        print(f"cv2 version: {cv2.__version__}")
        print(f"cv2 module: {cv2.__file__}")
        print(
            f"image op: BGR {image.shape} -> gray {gray.shape} -> "
            f"resized {resized.shape}; non-zero pixels={non_zero} OK"
        )
    except Exception as exc:  # noqa: BLE001 - report failure, then exit non-zero
        failures.append(f"cv2 check: {type(exc).__name__}: {exc}")
        print(f"FAIL: {type(exc).__name__}: {exc}")

    return failures


def main() -> int:
    print("SkinWise environment smoke test")
    print(f"interpreter: {sys.executable}")
    print(f"python: {sys.version.splitlines()[0]}")
    print(f"platform: {platform.platform()}")
    print()

    all_failures: list[str] = []

    # Keep this runtime guard even though the project venv is pinned to 3.11:
    # it catches the script being run with the system Python by mistake.
    if sys.version_info[:2] < (3, 11):  # noqa: UP036
        all_failures.append(f"Python 3.11+ required, found {sys.version.split()[0]}")

    import_failures, _versions = check_imports()
    all_failures.extend(import_failures)
    all_failures.extend(check_opencv_conflict())
    all_failures.extend(check_torch())
    all_failures.extend(check_cv2())

    print()
    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)
    if all_failures:
        print(f"FAILED: {len(all_failures)} check(s) failed")
        for failure in all_failures:
            print(f"  - {failure}")
        return 1

    print("PASS: all environment checks succeeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
