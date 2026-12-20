# SkinWise — SCIN Coarse Classification Model Report

**Date:** 2026-12-20
**Scope:** Milestone 3–4 (data pipeline + classification experiments), CPU only, seed 42.
**Dataset:** SCIN 1.0.0 subset — 1,500 cases / 3,237 images, downloaded from the official public GCS bucket.
**Rights:** `ml/DATASET_RIGHTS.md` and `docs/dataset_rights_manifest.md` — training and public demo permitted under the SCIN Data Use License with attribution.

> **This is not a medical model.** It separates a coarse, non-clinical "acne-related" image group from "other" skin conditions. It does not diagnose acne or any disease, is not clinically validated, and must not replace a dermatologist. Every user-facing result must carry the limitation notice from `ml/src/inference/response.py`.

---

## 1. What was built

- `ml/scripts/download_scin.py` — official GCS download, deterministic stratified subset, label derivation, image downscaling.
- `ml/src/data/dataset.py` — validated manifest loader and PyTorch dataset.
- `ml/src/data/split.py` — deterministic **group split by case ID**, stratified by label; rejects missing IDs and inconsistent labels.
- `ml/src/preprocessing/transforms.py` — 224×224 resize, ImageNet normalisation, train-only flip/rotation/brightness.
- `ml/src/training/train.py` + `ml/src/training/models.py` — training loop, class-weighted cross-entropy, validation-macro-F1 checkpoint selection, single final test evaluation.
- `ml/src/evaluation/metrics.py` — case-level aggregation plus labelled image-level metrics.
- `ml/src/inference/` — **reused the existing shared inference interface** created by the backend work; both checkpoints load through `ModelLoader` / `SkinConcernClassifier` (verified).
- `ml/tests/` — 37 tests (splits, transforms, model shapes, metrics, inference, download label rule).

---

## 2. Data and label definition

SCIN release 1.0.0 contains 5,033 cases. The reviewed metadata exposes **no participant ID**, only `case_id`, so all grouping is by case.

The real columns inspected were:

- `scin_cases.csv`: `case_id`, `image_1_path` … `image_3_path`, `related_category`, …
- `scin_labels.csv`: `dermatologist_skin_condition_on_label_name` (the schema doc calls it `..._label_name`; the released CSV uses `..._on_label_name`), `weighted_skin_condition_label`, gradability fields.

**Label rule (case level, from SCIN's own dermatologist condition list):**

- `acne_related = 1` if **any** condition in `dermatologist_skin_condition_on_label_name` is in the acneiform/follicular set: `acne`, `acne keloidalis`, `acne urticata`, `acneiform eruption`, `folliculitis` (and subtypes), `agminate folliculitis`, `folliculitis decalvans`, `perifolliculitis`, `rosacea`, `perioral dermatitis`.
- `acne_related = 0` if the case has at least one dermatologist condition and none match.
- Cases with an **empty** dermatologist label list are excluded (not silently labelled "other").

This is deliberately coarse: it groups acne with follicular/acneiform conditions, not a dermatological diagnosis.

| Item | Value |
|---|---|
| Total SCIN cases | 5,033 |
| Cases with a usable dermatologist label | 3,061 |
| Selected subset (cap, seed 42) | 1,500 cases (185 acne-related, 1,315 other) |
| Images downloaded | 3,237 (396 acne-related, 2,841 other) |
| Images per case | 511 cases with 1, 241 with 2, 748 with 3 |
| Download time / errors | 891.6 s; 1 error — SCIN's known missing image (HTTP 404) |
| Local image format | EXIF-oriented, max 512 px, JPEG q90 (108.8 MB total) |

**Modification disclosure:** images were downscaled and re-encoded, and labels regrouped. This is stated in `selection.json`, the rights manifest, and the attribution text.

---

## 3. Splitting and evaluation protocol

- Group split by `case_id`; all images of a case are in exactly one split.
- Deterministic seed 42; stratified by label; 70/15/15.
- Groups with missing IDs or inconsistent labels raise `ValueError` (tested).
- Split sizes: **1,050 / 225 / 225 cases**, **2,251 / 504 / 482 images**.
- Class weights are computed from the training split only: `[0.5659, 4.2958]` for `[other, acne_related]`.
- Checkpoint selection uses **validation case-level macro-F1** only.
- The test split was evaluated **once**, after training, with the selected checkpoint. Test data was never used for selection.
- Primary metrics are **case-level** (image probabilities averaged per case); image-level metrics are reported separately and labelled.

---

## 4. Experiments

Both experiments used AdamW, class-weighted cross-entropy, batch size 32, 224×224 inputs, and the same split.

| | Small CNN from scratch | MobileNetV2 transfer learning |
|---|---|---|
| Initialisation | random | ImageNet-1K pretrained (`mobilenet_v2-b0353104.pth`) |
| Schedule | 10 epochs max | 8 epochs: 2 frozen backbone, then last 3 feature blocks + head |
| LR | 1e-3 | 1e-3 head; 1e-4 backbone after unfreezing |
| Time budget | 600 s | 1,800 s (CLI override) |
| Config | `ml/configs/cnn_scratch.yaml` | `ml/configs/mobilenet_v2.yaml` |

### 4.1 Training actually completed

| | Small CNN | MobileNetV2 |
|---|---|---|
| Epochs completed / configured | **5 / 10** | **8 / 8** |
| Best epoch (val case macro-F1) | 2 | 5 |
| Best validation case macro-F1 | 0.4668 | 0.6447 |
| Best validation image macro-F1 | 0.4627 | 0.6128 |
| Real training time (train + per-epoch validation) | **616.6 s** | **1,432.2 s** |
| Stopped by time budget | yes (before epoch 6) | no |
| Parameters | 23,714 | 2,226,434 |
| Checkpoint size | 0.099 MB | 9.13 MB |
| CPU forward, batch 1 (mean of 30) | 12.31 ms/image | 69.28 ms/image |
| CPU end-to-end test inference, batch 32 | 18.25 ms/image | 43.41 ms/image |

The small CNN's 120 s epochs were slower than planned, so the 600 s budget stopped it after 5 epochs. This is reported as-is, not extrapolated.

---

## 5. Test results (real, single evaluation)

### 5.1 Case-level — **primary**

| Model | Accuracy | Precision (macro) | Recall (macro) | F1 (macro) | Acne precision | Acne recall | Acne F1 | Cases (acne) |
|---|---|---|---|---|---|---|---|---|
| Small CNN | 0.8756 | 0.4378 | 0.5000 | **0.4668** | 0.0000 | 0.0000 | 0.0000 | 225 (28) |
| MobileNetV2 | 0.8089 | 0.6634 | 0.7836 | **0.6882** | 0.3684 | 0.7500 | 0.4941 | 225 (28) |

Case-level confusion matrices (rows = true `[other, acne_related]`, columns = predicted):

- Small CNN: `[[197, 0], [28, 0]]`
- MobileNetV2: `[[161, 36], [7, 21]]`

### 5.2 Image-level — **secondary, not the primary metric**

| Model | Accuracy | Precision (macro) | Recall (macro) | F1 (macro) | Acne precision | Acne recall | Acne F1 | Images (acne) |
|---|---|---|---|---|---|---|---|---|
| Small CNN | 0.8672 | 0.4336 | 0.5000 | **0.4644** | 0.0000 | 0.0000 | 0.0000 | 482 (64) |
| MobileNetV2 | 0.7842 | 0.6509 | 0.7631 | **0.6695** | 0.3507 | 0.7344 | 0.4747 | 482 (64) |

Image-level confusion matrices:

- Small CNN: `[[418, 0], [64, 0]]`
- MobileNetV2: `[[331, 87], [17, 47]]`

### 5.3 Honest interpretation

- **The small CNN collapsed to the majority class.** It predicted `other` for every test case. Its 0.8756 accuracy is exactly the base rate (197/225) and is misleading; macro-F1 0.4668 is the majority-class baseline. It did not learn the acne-related class within 5 CPU epochs.
- **MobileNetV2 learned a useful but weak signal.** Case-level macro-F1 0.6882, with 21 of 28 acne-related cases found, but 36 of 197 other cases were false positives (acne precision 0.3684). Accuracy is *lower* than the CNN because the model actually predicts the minority class.
- These numbers come from one 1,500-case subset, one seed, and a small positive test set (28 cases). They are not a claim of clinical or production accuracy.

---

## 6. Limitations

1. **Not a medical model.** It predicts a coarse image grouping; it does not diagnose acne, rosacea, folliculitis, or any disease, and it is not clinically validated.
2. **The split is case-level, not participant-independent.** SCIN's reviewed schema exposes `case_id` but no participant ID, so the same person could theoretically contribute multiple cases across splits. Participant-independent performance is unknown and must not be claimed.
3. **The label is coarse and non-clinical.** "Acne-related" includes acne, folliculitis subtypes, rosacea, and perioral dermatitis, based on *any* dermatologist label in the case (not the top-weighted label). It is not a severity grade and not a diagnosis.
4. **Class imbalance and small positive support.** 12.3% of cases are positive; the test split has only 28 positive cases. Confidence intervals are wide; a few cases move macro-F1 materially.
5. **One subset, one seed.** 1,500 of 5,033 cases, seed 42, no hyperparameter search, no cross-validation, no external test set. The subset was stratified but not otherwise curated.
6. **CPU-only, small budgets.** The CNN was stopped by its 600 s budget at epoch 5; the MobileNetV2 used 1,432 s for 8 epochs. Longer training may change results.
7. **Image modification.** Local images are 512 px JPEG q90, not the original PNGs. This reduces detail and is a documented modification.
8. **Data issues.** SCIN documents 15 duplicate images, 48 gradable cases without labels, and one missing image; the missing file was skipped (HTTP 404).
9. **Preprocessing mismatch is minor but real.** Training uses PIL `Resize((224,224))`; the shared backend inference path uses OpenCV `INTER_AREA` to 224. Both use ImageNet mean/std, but pixel resampling differs slightly.
10. **No detection.** SCIN case labels are not lesion boxes; no detector was trained.

---

## 7. Artifacts and reproduction

Selected model (by validation case-level macro-F1: MobileNetV2 0.6447 > CNN 0.4668):

- `ml/artifacts/model.pt` — MobileNetV2 state_dict (loads through the shared `ModelLoader`)
- `ml/artifacts/labels.json`, `ml/artifacts/config.json`, `ml/artifacts/metrics.json`, `ml/artifacts/split.csv`

Per-experiment artifacts (git-ignored): `ml/artifacts/cnn_scratch/`, `ml/artifacts/mobilenet_v2/` with `model.pt`, `labels.json`, `config.json`, `metrics.json`, `split.csv`, `train_log.txt`.

```powershell
# from the repository root, with .venv active
python -m ml.scripts.download_scin --max-cases 1500 --seed 42
python -m ml.src.training.train --config ml/configs/cnn_scratch.yaml
python -m ml.src.training.train --config ml/configs/mobilenet_v2.yaml --time-budget-seconds 1800
python -m pytest ml/tests -v
```

## 8. Attribution

> Contains information from the SCIN dataset (Google LLC), used under the SCIN Data Use License; images resized and labels regrouped by SkinWise.

Citation: Ward A, et al. Creating an Empirical Dermatology Dataset Through Crowdsourcing With Web Search Advertisements. *JAMA Netw Open.* 2024;7(11):e2446615. doi:10.1001/jamanetworkopen.2024.46615
