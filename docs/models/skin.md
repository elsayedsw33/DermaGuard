# Skin model artifact validation

**Validation date:** 2026-12-08

**Status:** Runtime structure and synthetic probability checks passed. The project owner supplied the lesion-type class order. Independent verification of that order is pending.

## Artifact inventory

| Intended stage | Local artifact | SHA-256 | Saved input | Output |
|---|---|---|---|---|
| Skin disease group | `new_skin.2.keras` | `1cd3d1a741cbd01cae10ef6871c7413e78fe518125c4160d69e6f8378df2d8d8` | `(None, 512, 512, 3)`, float32 | 6-way softmax |
| Lesion type | `best_model_final.keras` | `a71aedac0c1b729aaaaaf2c68b916171f4fffee3a4f37581b2b590194aaf2d6f` | `(None, 300, 300, 3)`, float32 | 8-way softmax |

Both artifacts load and run with TensorFlow 2.22.0 and Keras 3.16.0 on the Windows CPU environment. The model archive configs show an EfficientNetB6 feature extractor and softmax output heads.

## Input pipeline found in the notebook

The lesion-type notebook uses three RGB channels resized to 300×300. Skin v2 uses three RGB channels resized to 512×512. Both take float32 pixels in the 0–255 range and rescale internally. The inference pipeline uses only the deterministic resize and cast.

The downloaded ISIC 2019 dataset is described in the notebook as 224×224 JPEGs, which the notebook then resizes to 300×300. This validation did not inspect that dataset locally or independently reproduce the training pipeline.

## Synthetic runtime check

Both artifacts were loaded with `compile=False` and evaluated on a deterministic RGB float32 coordinate gradient resized to the expected input dimensions. Their outputs had the expected widths, contained finite values in `[0, 1]`, and summed to 1 within the test tolerance. The gradient is a technical fixture for tensor and probability checks.

Re-run after installing the optional pinned runtime and keeping the ignored model files in the project root:

```powershell
Set-Location backend
pip install -r requirements-ml.txt
Set-Location ..
python scripts/validate_skin_artifacts.py
```

## Class order and limitations

- Lesion-type model (`best_model_final.keras`), in output-index order as provided by the project owner: 0 → `akiec`, 1 → `bcc`, 2 → `bkl`, 3 → `df`, 4 → `mel`, 5 → `nv`, 6 → `scc`, 7 → `vasc`.
- The notebook’s type-training cells list nine names (`ak, akiec, bcc, bkl, df, mel, nv, scc, vasc`) and a nine-unit head, which conflicts with this artifact’s eight outputs and the owner-provided final mapping. The supplied mapping is recorded for this artifact; the absent label-transformation code and CSV prevent independent training-pipeline verification.
- This run did not evaluate a labeled public sample, re-run the notebook’s held-out test split, verify class-wise metrics, or establish clinical performance. No accuracy or safety claim is made.

## Inference module behavior

- Both model files are SHA-256 checked against the manifest before loading. A process-local registry cache constructs the module once per module code and model directory.
- Input must be a decoded HWC RGB `uint8` array. Shared preprocessing resizes to each artifact's configured dimensions and casts to float32 in the 0–255 range. The image-intake path validates the file and strips embedded metadata.
- Both classifiers consume the image only. Optional intake metadata is saved with the demo case for the workflow.
- Skin v2 runs first in both the default profile and the existing `disease_first` configuration. A top `benign` or `malignant` group runs the lesion-type model directly. The other groups skip lesion typing. Saved predictions keep their original scores, model versions, and stages.
- Each evaluated stage is checked for finite, bounded probabilities that sum to 1. `needs_specialist` is set if any evaluated stage has a top probability below 0.60. The manifest high-risk alert is set if `mel`, `bcc`, or `scc` appears in the type model's top two at probability ≥ 0.25.
- The demo shows raw softmax scores and threshold-triggered flags on computer-generated images. Probability calibration, behavior on out-of-distribution inputs, and local clinical performance remain unverified.
- The prediction result carries per-stage model versions and SHA-256 values, a hashed input tensor, elapsed inference time, and the required “AI suggestion — requires clinician confirmation.” disclaimer. It does not create database records, generate a heatmap, or establish clinical performance.

## Skin v2 group classes

`new_skin.2.keras` was supplied alongside the local `new_skin.2.ipynb` notebook. It has a 512 × 512 RGB input, an EfficientNetB6 backbone with internal rescaling, and six softmax outputs. SHA-256 `1cd3d1a741cbd01cae10ef6871c7413e78fe518125c4160d69e6f8378df2d8d8` pins this artifact. Run `python scripts/validate_skin_artifacts.py --disease-only` from the repository root to check it on a synthetic tensor.

The notebook assigns labels in this output order. The artifact carries the output shape and weights. The index-to-label mapping comes from the notebook's numbered training folders and the directory loader's alphabetical order.

| Output index | Notebook label | Demo label |
| --- | --- | --- |
| 0 | `1. Enfeksiyonel` | Infection-related |
| 1 | `2. Ekzama` | Eczema |
| 2 | `3. Akne` | Acne |
| 3 | `4. Pigment` | Pigmentation |
| 4 | `5. Benign` | Benign |
| 5 | `6. Malign` | Malignant |

The notebook fine-tunes a checkpoint referenced from another Kaggle notebook. The checkpoint lineage and patient-level separation of the dataset splits have not been independently verified.

Controlled tests verify direct routing for both lesion groups, skipped lesion typing for the other four groups, and threshold-driven review flags. Clinical performance, probability calibration, and the ability to rule out cancer remain unverified.

## Image intake

- Upload bytes are validated using Pillow's decoded file format, then checked against the manifest's JPEG/PNG/WebP allowlist, 10 MiB byte limit, 224×224 minimum, and 40 megapixel ceiling. The dimension ceiling is checked before full pixel decoding; Pillow's decompression-bomb warning is treated as an error.
- Animated and transparent images are rejected. EXIF orientation is applied and image data is re-encoded without EXIF or other copied metadata before storage. Output is lossless for PNG/WebP and highest-quality JPEG.
- Objects use 256-bit random names and are uploaded to the configured private S3-compatible bucket without a public ACL or PHI-bearing object metadata. Storage and decoding run off the event loop. The storage service returns only object key, content hash, dimensions, byte size, and MIME type for tenant-scoped persistence by the case workflow.
- The storage adapter creates the bucket on first use when it is missing. Deployment must keep the bucket private and provide production credentials and an HTTPS endpoint.
