# SkinWise Detection Report (YOLOv8n)

**Date:** 2026-12-20
**Scope:** Two separate single-class YOLOv8n detectors for SkinWise:
`detector_acne` (class `acne`) and `detector_dark_circle` (class `dark_circle`).
**Status:** Template. All detector metrics and artefact sizes read **NOT YET TRAINED**
until a real `ml/artifacts/detectors.json` from a completed Colab run is supplied.

> **Not a medical device.** These detectors are for non-medical cosmetic
> information/demo use only. They must never diagnose a skin disease, replace a
> dermatologist, or imply a cosmetic product treats a medical condition.

---

## 1. Dataset and rights summary

Full evidence, page observations, restrictions, and attribution requirements are in
`ml/DATASET_RIGHTS.md` and `ml/configs/detection_sources.yaml`.

| Detector | Configured source | Decision | Reason |
|---|---|---|---|
| `detector_acne` | `acne-detection-lhbzl/acne-detection-zukbx` (v4) | REJECTED | Treated as ACNE04-derived: preview filenames use the distinctive `levle0_...` to `levle3_...` scheme and classes match ACNE04; page publishes no description. |
| `detector_acne` | `acne-project-2auvb/acne-detection-v1` (v1) | REJECTED | Treated as ACNE04-derived: same `levle0_...` to `levle3_...` filename scheme and ACNE04 lesion classes. |
| `detector_dark_circle` | `kartik-weather/darkcircle-c2czb` (v1) | ACCEPTED (demo/portfolio only) | No ACNE04 mention/pattern observed. Only dark-circle classes remapped to `dark_circle`; other classes dropped. |
| `detector_dark_circle` | `skin-condition-detection/dark-circles-19mqw` (v1) | ACCEPTED (demo/portfolio only) | No ACNE04 mention/pattern observed. Single class remapped to `dark_circle`. |

**Rights finding:** CC BY 4.0 label is community-assigned; original photo provenance
unverified; demo and portfolio use only, attribution required.

- **Accepted acne detection datasets:** none. `detector_acne` cannot be trained until
  a permitted dataset with verified provenance is added and marked `accepted`.
- **Attribution for accepted dark-circle sources:**
  `"darkcircle" detection dataset by kartik weather, Roboflow Universe, licensed CC BY 4.0`;
  `"Dark Circles" detection dataset by skin condition detection, Roboflow Universe, licensed CC BY 4.0`.

---

## 2. Data preparation pipeline

Implemented in `ml/src/detection/prepare_data.py`:

- Downloads accepted sources in YOLOv8 format via the `roboflow` package using
  `ROBOFLOW_API_KEY` from the environment (cached exports are reused).
- Class handling: all acne lesion classes merge to one class `acne`; dark-circle
  aliases map to one class `dark_circle`; unmatched class names raise instead of
  being silently dropped.
- Label validation for every file: non-empty, exactly 5 columns, integer class id
  in range, finite values in `[0, 1]`, positive width/height, box inside the image,
  and at least 1 pixel wide/tall.
- Deduplication before splitting: exact byte duplicates removed by SHA-256, then
  mirror-invariant 64-bit dHash clusters removed at Hamming distance ≤ 6.
- Deterministic source-stratified train/val/test split with seed 42 after
  deduplication; a defensive check rejects any near-duplicate crossing splits.
- Writes `data_acne.yaml` and `data_dark_circle.yaml` plus `manifest.csv` and a
  preparation report under the git-ignored `ml/datasets/detection/` directory.

Preparation counts (real run): NOT YET TRAINED (awaiting Roboflow download with a
private `ROBOFLOW_API_KEY` and, for acne, an accepted dataset).

---

## 3. Training protocol

Implemented in `ml/src/detection/train.py` and driven by
`ml/colab/train_detectors.py`:

- Model: Ultralytics `yolov8n.pt` (pretrained), single class, `imgsz=640`.
- Seed: 42 (`deterministic=True`), CPU or GPU selected by the runtime.
- Default Colab schedule: 60 epochs, batch 16, early-stopping patience 15.
- Augmentation: `hsv_h=0.0` (no hue jitter so skin tone/lesion redness is
  preserved), `fliplr=0.5` (horizontal flip is acceptable for dark circles and
  faces), `flipud=0.0`.
- Saves `best.pt`; Colab copies it to `ml/artifacts/detector_acne.pt` /
  `ml/artifacts/detector_dark_circle.pt`.

---

## 4. Evaluation protocol

Implemented in `ml/src/detection/evaluate.py`:

- Evaluates the **TEST split only**; refuses data YAMLs without a test split and
  refuses non-single-class datasets.
- Reports precision, recall, F1, mAP50, and mAP50-95.
- Precision, recall, F1, true positives, false positives, and false negatives are
  computed by greedy confidence-ordered box matching at confidence 0.25 and
  IoU 0.50. mAP50 and mAP50-95 come from Ultralytics validation with its full
  confidence range (`conf=0.001`).

---

## 5. Results

Source of truth after training: real `ml/artifacts/detectors.json`; nothing below
may be filled from predictions, estimates, or the non-skin plumbing smoke test.

| Detector | Status | Precision | Recall | F1 | mAP50 | mAP50-95 | FP @ conf 0.25 | FN @ conf 0.25 |
|---|---|---|---|---|---|---|---|---|
| `detector_acne` | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED |
| `detector_dark_circle` | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED |

### Model artefacts and training time

| Detector | Weights | Size | Training time | Run date |
|---|---|---|---|---|
| `detector_acne` | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED |
| `detector_dark_circle` | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED |

### Test-set counts

| Detector | Test images | Ground-truth boxes | Predictions @ conf 0.25 |
|---|---|---|---|
| `detector_acne` | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED |
| `detector_dark_circle` | NOT YET TRAINED | NOT YET TRAINED | NOT YET TRAINED |

---

## 6. Pipeline verification (non-skin smoke test)

A local CPU smoke test verified the plumbing end to end on a temporary 12-image
COCO-128 export (non-skin, CC BY 4.0 per its README): label validation, dedup,
seeded splitting, one YOLOv8n epoch, and test-split evaluation all ran. That run
is not a SkinWise detector, its temporary artefacts were deleted, and none of its
numbers are used in this report. SkinWise detector preparation and training remain
**NOT YET TRAINED**.

---

## 7. Limitations

- No SkinWise detection model has been trained or evaluated yet.
- No accepted acne detection dataset exists in the configured sources; the two
  acne projects are rejected as ACNE04-derived. Do not bypass this rejection.
- Accepted dark-circle datasets are community-uploaded under a community-assigned
  CC BY 4.0 label; original photo rights/provenance are unverified. Use is limited
  to demo/portfolio with attribution.
- Coarse single-class outputs are informational only: `acne` boxes do not classify
  lesion type/severity, and `dark_circle` boxes do not diagnose any condition.
- This is not a medical device and has not been clinically validated.

---

## 8. Reproduce in Google Colab

1. Upload or clone the repository to `/content/SkinWise` (or set
   `SKINWISE_REPO_DIR`).
2. Select a GPU runtime.
3. Add `ROBOFLOW_API_KEY` to Colab Secrets and enable notebook access.
4. Paste `ml/colab/train_detectors.py` into one cell and run it.
5. Download `detectors.zip`, unzip its contents into local `ml/artifacts/`, and
   provide the resulting `detectors.json` to fill in Section 5.

For acne, first add a permitted, provenance-verified detection dataset to
`ml/configs/detection_sources.yaml` (record its rights in `ml/DATASET_RIGHTS.md`)
before rerunning.
