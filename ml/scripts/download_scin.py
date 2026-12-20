"""Download the SCIN dataset subset used by SkinWise.

Official public access route only: the ``dx-scin-public-data`` Google Cloud
Storage bucket described in the SCIN README and demo notebook. No scraping.

The script downloads the two metadata CSVs, derives a coarse case-level label
from SCIN's own dermatologist condition labels, selects a deterministic
stratified subset of cases, and downloads their images. Images are
EXIF-oriented, downscaled to ``--max-dimension`` and re-encoded as JPEG to keep
the local subset practical. This modification is disclosed in the rights
manifest and in ``selection.json``.

Example:
    python -m ml.scripts.download_scin --max-cases 1500
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import math
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageOps

GCS_BASE = "https://storage.googleapis.com/dx-scin-public-data/"
CASES_KEY = "dataset/scin_cases.csv"
LABELS_KEY = "dataset/scin_labels.csv"
IMAGE_PATH_COLUMNS = ("image_1_path", "image_2_path", "image_3_path")
CONDITION_COLUMN = "dermatologist_skin_condition_on_label_name"
LABEL_COLUMN = "label"
LABEL_NAME_COLUMN = "label_name"

# Coarse "acne-related" grouping: acneiform and follicular conditions that a
# consumer would reasonably group with acne. Exact SCIN condition names observed
# in release 1.0.0; any name starting with "folliculitis" is also included.
ACNE_RELATED_TERMS = frozenset(
    {
        "acne",
        "acne keloidalis",
        "acne urticata",
        "acneiform eruption",
        "folliculitis",
        "agminate folliculitis",
        "folliculitis decalvans",
        "perifolliculitis",
        "rosacea",
        "perioral dermatitis",
    }
)
CLASS_NAMES = ("other", "acne_related")
LICENSE_URL = "https://github.com/google-research-datasets/scin/blob/main/LICENSE"
DATASET_URL = "https://github.com/google-research-datasets/scin"


def normalise_condition(name: str) -> str:
    return " ".join(str(name).strip().lower().split())


def parse_condition_list(raw: Any) -> list[str]:
    """Parse the list-like condition column, tolerating real CSV quirks."""
    if raw is None:
        return []
    if isinstance(raw, float) and math.isnan(raw):
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw]
    text = str(raw).strip()
    if not text or text.lower() == "nan":
        return []
    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return [text]
    if isinstance(parsed, (list, tuple)):
        return [str(item) for item in parsed]
    return [str(parsed)]


def derive_label(raw_conditions: Any) -> int | None:
    """Return 1 for acne-related, 0 for other, None when no label exists.

    SCIN cases without any dermatologist condition label are excluded rather
    than silently treated as "other".
    """
    names = [normalise_condition(name) for name in parse_condition_list(raw_conditions)]
    if not names:
        return None
    for name in names:
        if name in ACNE_RELATED_TERMS or name.startswith("folliculitis"):
            return 1
    return 0


def _download_bytes(session: requests.Session, url: str, attempts: int = 3) -> bytes:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            response = session.get(url, timeout=120)
            response.raise_for_status()
            return response.content
        except Exception as error:  # noqa: BLE001 - network/HTTP boundary, retried below
            last_error = error
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"failed to download {url}: {last_error}")


def download_metadata(out_dir: Path, session: requests.Session, refresh: bool) -> tuple[Path, Path]:
    meta_dir = out_dir / "metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for key, name in ((CASES_KEY, "scin_cases.csv"), (LABELS_KEY, "scin_labels.csv")):
        target = meta_dir / name
        if refresh or not target.exists() or target.stat().st_size == 0:
            print(f"downloading metadata {key}")
            target.write_bytes(_download_bytes(session, GCS_BASE + key))
        paths.append(target)
    return paths[0], paths[1]


def read_cases(cases_path: Path, labels_path: Path) -> list[dict[str, Any]]:
    import pandas as pd

    cases = pd.read_csv(cases_path, dtype={"case_id": str})
    labels = pd.read_csv(labels_path, dtype={"case_id": str})
    missing = {"case_id", *IMAGE_PATH_COLUMNS} - set(cases.columns)
    missing |= {"case_id", CONDITION_COLUMN} - set(labels.columns)
    if missing:
        raise ValueError(f"SCIN metadata is missing expected columns: {sorted(missing)}")

    merged = cases.merge(labels[["case_id", CONDITION_COLUMN]], on="case_id", how="left")
    records: list[dict[str, Any]] = []
    for row in merged.to_dict("records"):
        label = derive_label(row.get(CONDITION_COLUMN))
        if label is None:
            continue
        images = [
            (row.get(path_column), row.get(shot_column))
            for path_column, shot_column in zip(
                IMAGE_PATH_COLUMNS,
                ("image_1_shot_type", "image_2_shot_type", "image_3_shot_type"),
                strict=True,
            )
            if isinstance(row.get(path_column), str) and row.get(path_column)
        ]
        if not images:
            continue
        records.append(
            {
                "case_id": str(row["case_id"]),
                "label": label,
                "label_name": CLASS_NAMES[label],
                "image_paths": [path for path, _ in images],
                "shot_types": [shot for _, shot in images],
            }
        )
    return records


def select_cases(records: list[dict[str, Any]], max_cases: int, seed: int) -> list[dict[str, Any]]:
    """Deterministic stratified selection preserving the labelled prevalence."""
    if max_cases <= 0:
        raise ValueError("--max-cases must be positive")
    positives = sorted((r for r in records if r["label"] == 1), key=lambda r: r["case_id"])
    negatives = sorted((r for r in records if r["label"] == 0), key=lambda r: r["case_id"])
    rng = random.Random(seed)
    rng.shuffle(positives)
    rng.shuffle(negatives)

    total = len(positives) + len(negatives)
    n_take = min(max_cases, total)
    n_pos = min(len(positives), max(1, round(n_take * len(positives) / total)))
    n_neg = min(len(negatives), n_take - n_pos)
    if n_pos + n_neg < n_take:  # top up from whichever class has capacity
        n_pos = min(len(positives), n_take - n_neg)
        n_neg = min(len(negatives), n_take - n_pos)

    selected = positives[:n_pos] + negatives[:n_neg]
    return sorted(selected, key=lambda r: r["case_id"])


def save_resized_image(content: bytes, target: Path, max_dimension: int) -> tuple[int, int]:
    with Image.open(io.BytesIO(content)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((max_dimension, max_dimension), Image.LANCZOS)
        size = image.size
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=90, optimize=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".jpg.tmp")
    temp.write_bytes(buffer.getvalue())
    os.replace(temp, target)
    return size


def download_case_images(
    record: dict[str, Any], out_dir: Path, max_dimension: int, session: requests.Session
) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, source_path in enumerate(record["image_paths"], start=1):
        filename = f"{record['case_id']}_{index}.jpg"
        target = out_dir / "images" / filename
        if target.exists() and target.stat().st_size > 1024:
            rows.append(
                {
                    "case_id": record["case_id"],
                    LABEL_COLUMN: record["label"],
                    LABEL_NAME_COLUMN: record["label_name"],
                    "image_path": target.relative_to(out_dir).as_posix(),
                    "source_path": source_path,
                    "image_index": index,
                    "shot_type": record["shot_types"][index - 1],
                }
            )
            continue
        try:
            content = _download_bytes(session, GCS_BASE + source_path)
            width, height = save_resized_image(content, target, max_dimension)
            rows.append(
                {
                    "case_id": record["case_id"],
                    LABEL_COLUMN: record["label"],
                    LABEL_NAME_COLUMN: record["label_name"],
                    "image_path": target.relative_to(out_dir).as_posix(),
                    "source_path": source_path,
                    "image_index": index,
                    "shot_type": record["shot_types"][index - 1],
                    "width": width,
                    "height": height,
                }
            )
        except Exception as error:  # noqa: BLE001 - record per-image download failure
            errors.append(f"{record['case_id']} {source_path}: {error}")
    return rows, errors


def write_manifest(out_dir: Path, rows: list[dict[str, Any]], selection: dict[str, Any]) -> None:
    columns = [
        "case_id",
        LABEL_COLUMN,
        LABEL_NAME_COLUMN,
        "image_path",
        "source_path",
        "image_index",
        "shot_type",
    ]
    manifest_path = out_dir / "manifest.csv"
    temp = manifest_path.with_suffix(".csv.tmp")
    with temp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    os.replace(temp, manifest_path)
    (out_dir / "selection.json").write_text(
        json.dumps(selection, indent=2), encoding="utf-8"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-cases", type=int, default=1500, help="maximum number of cases to download (default: 1500)")
    parser.add_argument("--max-dimension", type=int, default=512, help="downscale images to this maximum side in pixels (default: 512)")
    parser.add_argument("--seed", type=int, default=42, help="selection seed (default: 42)")
    parser.add_argument("--workers", type=int, default=6, help="parallel image downloads (default: 6)")
    parser.add_argument("--out", type=Path, default=Path("ml/datasets/scin"), help="output directory")
    parser.add_argument("--refresh-metadata", action="store_true", help="re-download the metadata CSVs")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()

    try:
        cases_path, labels_path = download_metadata(out_dir, session, args.refresh_metadata)
        records = read_cases(cases_path, labels_path)
    except Exception as error:  # noqa: BLE001 - report metadata failure cleanly
        print(f"ERROR: could not prepare SCIN metadata: {error}", file=sys.stderr)
        return 1

    selected = select_cases(records, args.max_cases, args.seed)
    n_pos = sum(record["label"] for record in selected)
    n_neg = len(selected) - n_pos
    n_images_requested = sum(len(record["image_paths"]) for record in selected)
    print(
        f"eligible labelled cases: {len(records)} | selected: {len(selected)} "
        f"(acne_related={n_pos}, other={n_neg}) | images requested: {n_images_requested}"
    )

    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    started = time.perf_counter()
    completed = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(download_case_images, record, out_dir, args.max_dimension, requests.Session()): record
            for record in selected
        }
        for future in as_completed(futures):
            case_rows, case_errors = future.result()
            rows.extend(case_rows)
            errors.extend(case_errors)
            completed += 1
            if completed % 100 == 0 or completed == len(selected):
                print(f"processed {completed}/{len(selected)} cases, {len(rows)} images")

    rows.sort(key=lambda row: (row["case_id"], row["image_index"]))
    downloaded_cases = {row["case_id"] for row in rows}
    selection = {
        "dataset": "SCIN 1.0.0",
        "dataset_url": DATASET_URL,
        "license_url": LICENSE_URL,
        "attribution": (
            "Contains information from the SCIN dataset (Google LLC), used under the "
            "SCIN Data Use License; images resized and labels regrouped by SkinWise."
        ),
        "modification": (
            f"EXIF-oriented, downscaled to max {args.max_dimension}px, re-encoded as JPEG q90; "
            "dermatologist condition labels regrouped into other/acne_related."
        ),
        "label_rule": {
            "positive": "any dermatologist condition name in ACNE_RELATED_TERMS or starting with 'folliculitis'",
            "negative": "at least one dermatologist condition label, none acne-related",
            "excluded": "cases with an empty dermatologist condition label list",
            "terms": sorted(ACNE_RELATED_TERMS),
            "class_names": list(CLASS_NAMES),
        },
        "seed": args.seed,
        "max_cases": args.max_cases,
        "max_dimension": args.max_dimension,
        "eligible_cases": len(records),
        "selected_cases": len(selected),
        "downloaded_cases": len(downloaded_cases),
        "images": len(rows),
        "class_counts": {
            "acne_related": sum(row[LABEL_COLUMN] for row in rows),
            "other": sum(1 for row in rows if row[LABEL_COLUMN] == 0),
        },
        "download_seconds": round(time.perf_counter() - started, 1),
        "errors": errors,
    }
    write_manifest(out_dir, rows, selection)

    print(
        f"done: {len(downloaded_cases)} cases, {len(rows)} images, "
        f"{selection['download_seconds']}s, errors: {len(errors)}"
    )
    print(f"manifest: {(out_dir / 'manifest.csv').resolve()}")
    if errors:
        print(f"first errors: {errors[:5]}", file=sys.stderr)
    if len(downloaded_cases) < 2:
        print("ERROR: too few cases downloaded to train", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
