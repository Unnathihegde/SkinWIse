# Dataset Rights Manifest — SCIN

**Status:** verified 2026-12-20. Classification training and public demo permitted under the SCIN Data Use License, with attribution. Evidence summary: `ml/DATASET_RIGHTS.md`.

| Field | Value |
|-------|-------|
| Dataset | SCIN (Skin Condition Image Network), release 1.0.0 |
| Licensor | Google LLC |
| Source | https://github.com/google-research-datasets/scin |
| Download route | Public GCS bucket `dx-scin-public-data` over HTTPS (`https://storage.googleapis.com/dx-scin-public-data/...`); official demo notebook uses the same bucket |
| Licence | SCIN Data Use License — https://github.com/google-research-datasets/scin/blob/main/LICENSE |
| Training | Permitted: §2(a)(1)(b) produce/reproduce/Share Adapted Material; §2(a)(4) technical modifications |
| Public demo | Permitted: §2(a)(1) reproduce/Share Licensed Material and Adapted Material; no field-of-use limit |
| Attribution | Required by §3(a)(1): creator, copyright, licence notice, disclaimer, URI, indicate modifications, link licence |
| Restrictions | §3(b) no re-identification or re-linking of data subjects. No other restriction in the licence. |
| Privacy | Images are consented, de-identified donations of skin conditions. Treated as sensitive; stored only under git-ignored `ml/datasets/`, never served publicly. |
| Citation | Ward A, et al. JAMA Netw Open. 2024;7(11):e2446615. doi:10.1001/jamanetworkopen.2024.46615 |
| Known data issues | 15 duplicate images (42 occurrences); 48 cases marked gradable without a condition label; 1 missing image file (issue #1). |
| Local modification | Images decoded, EXIF-oriented, resized to max 512 px and re-encoded as JPEG q90 to keep the subset practical; labels regrouped into `acne_related` / `other`. Recorded in `selection.json`. |
| Used for | Coarse two-class classification experiment only. No bounding boxes; SCIN labels are not lesion boxes. |

## Attribution text

> Contains information from the SCIN dataset (Google LLC), used under the SCIN Data Use License; images resized and labels regrouped by SkinWise.

## Prohibited uses

- Re-identifying or re-linking any data subject.
- Treating the model as a medical device, diagnostic tool, or clinically validated treatment guide.
- Presenting SCIN case labels as lesion bounding boxes.
