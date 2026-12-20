# SCIN dataset rights — evidence (checked 2026-12-20)
- Source: Google SCIN, https://github.com/google-research-datasets/scin (public GCS bucket `dx-scin-public-data`).
- Licence: "SCIN Data Use License", https://github.com/google-research-datasets/scin/blob/main/LICENSE — a CC-BY-4.0-style public licence, not a research-only agreement.
- (a) Training permitted: Section 2(a)(1)(b) grants the right to "produce, reproduce, and Share Adapted Material"; Section 2(a)(4) allows technical modifications. No clause limits training, commercial use, or field of use.
- (b) Public demo permitted: Section 2(a)(1) grants the right to "reproduce and Share the Licensed Material" and Adapted Material, with no non-commercial or field-of-use limit; model weights and outputs are treated here as Adapted Material.
- (c) Attribution required when sharing material or adapted material (Section 3(a)(1)): retain creator identification, copyright notice, licence notice, warranty disclaimer and URI; "indicate if You modified" it; link the licence.
- Restriction: Section 3(b) forbids re-identification/re-linking of data subjects; no other use restriction was found.
- Access: official public HTTPS, e.g. https://storage.googleapis.com/dx-scin-public-data/dataset/scin_cases.csv — no authentication or scraping.
- Schema: https://github.com/google-research-datasets/scin/blob/main/dataset_schema.md
- Citation: Ward et al., JAMA Netw Open 2024, doi:10.1001/jamanetworkopen.2024.46615
- **Decision:** training a coarse acne-related classifier and publicly demoing it is permitted, with attribution.
- **Attribution used by SkinWise:** "Contains information from the SCIN dataset (Google LLC), used under the SCIN Data Use License; images resized and labels regrouped by SkinWise."
- **Known data issues:** 15 duplicate images (42 occurrences); 48 cases marked gradable without a condition label; 1 missing image file (HTTP 404).
- **Local modification:** Images decoded, EXIF-oriented, resized to max 512 px and re-encoded as JPEG q90; labels regrouped into `acne_related` / `other` (recorded in `selection.json`).
- **Prohibited uses:** Do not re-identify or re-link any data subject; do not treat the model as a medical device, diagnostic tool, or clinically validated treatment guide; do not present SCIN case labels as lesion bounding boxes.
- This is a documented reading of the licence, not legal advice.

## Detection datasets — Roboflow Universe (checked 2026-12-20)

Rights finding for the Roboflow-hosted detection sources in `ml/configs/detection_sources.yaml`:

**CC BY 4.0 label is community-assigned; original photo provenance unverified; demo and portfolio use only, attribution required**

All four project pages were checked on 2026-12-20. None publishes a project description and none explicitly says it is derived from ACNE04. Every page displays `License: CC BY 4.0` with Roboflow Universe citation metadata.

| Source | Page-reported images | Classes reported on page | Says derived from ACNE04 | Decision |
|---|---|---|---|---|
| `acne-detection-lhbzl/acne-detection-zukbx` (v4) | 1,705 images in project header; model card lists dataset version 4 with 4,433 images | blackheads, dark spot, nodules, papules, pustules, whiteheads | No explicit statement (description not published). Preview filenames use `levle0_...` through `levle3_...`, the distinctive ACNE04 naming/severity-level scheme, and the classes match ACNE04. | **REJECTED** as ACNE04-derived, conservative provenance judgement. Do not download or train on it. |
| `acne-project-2auvb/acne-detection-v1` (v1) | 1,419 images | comedone, nodule, papule, pustule | No explicit statement (description not published). Preview filenames use `levle0_...` through `levle3_...`, matching ACNE04 naming, with matching lesion classes. | **REJECTED** as ACNE04-derived, conservative provenance judgement. Do not download or train on it. |
| `kartik-weather/darkcircle-c2czb` (v1) | 458 images in project header; model card lists dataset version 1 with 1,100 images | Acne, dark_circle, darkcircle, Eyebag, pigmentation, spots, Wrinkle | No. Preview filenames are timestamp/eye-image names; no ACNE04-style names observed. | **ACCEPTED for demo/portfolio only** with attribution. Only dark-circle classes are mapped to the single `dark_circle` class; other classes are dropped. Community-uploaded; CC BY 4.0 is community-assigned; original photo provenance unverified. |
| `skin-condition-detection/dark-circles-19mqw` (v1) | 1,114 images | Puffy Eyes - v3 Dark Circle (one class) | No. Preview filenames are generic eye-image names; no ACNE04-style names observed. | **ACCEPTED for demo/portfolio only** with attribution. Single class remapped to `dark_circle`. Community-uploaded; CC BY 4.0 is community-assigned; original photo provenance unverified. |

Restrictions and required attribution for any SkinWise detector trained on the accepted sources:

- Attribution required: `"darkcircle" detection dataset by kartik weather, Roboflow Universe, licensed CC BY 4.0` and `"Dark Circles" detection dataset by skin condition detection, Roboflow Universe, licensed CC BY 4.0`.
- Do not present models trained on these sources as clinically validated or as medical devices. Use is limited to demo/portfolio/research demonstration; original photo provenance is not verified and the CC BY 4.0 label is community-assigned. Re-check rights before any public redistribution beyond attribution.
- Both listed acne projects are rejected and excluded from preparation; there is currently **no accepted acne detection dataset**. `detector_acne` must remain untrained until a permitted source with verified provenance is supplied.
- Download procedure: `ml/src/detection/prepare_data.py` uses the `roboflow` Python package with a private `ROBOFLOW_API_KEY` and YOLOv8 export format. Raw exports are stored under the git-ignored `ml/datasets/detection/raw/` directory and are never committed.

### Local pipeline smoke test only (not a SkinWise training dataset)

- Source: Roboflow `coco-128` demo export (COCO 128, derived from COCO; downloaded from the demo link embedded in `roboflow==1.7.5`).
- Licence stated in the export's `README.dataset.txt`: CC BY 4.0.
- Use: transient local CPU smoke test of the label-validation, dedup/split, one-epoch YOLOv8n training, and evaluation plumbing only, on 12 images in a temporary directory.
- Restrictions: not a skin dataset; never used or reported as a SkinWise detector, no model or derived dataset kept, no metrics used in `ml/DETECTION_REPORT.md`. Deleted after the smoke run.
