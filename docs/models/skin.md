# Skin model artifact validation

**Validation date:** 2026-12-06  
**Status:** Runtime structure and synthetic probability checks passed; both stage mappings and preprocessing are documented. The cancer-type order below was provided by the project owner; the training label-generation files were not available for independent verification.

## Artifact inventory

| Intended stage | Local artifact | SHA-256 | Saved input | Output |
|---|---|---|---|---|
| Benign/malignant | `benign_&_malignant_model.keras` | `58eaa30eea97d4b25014a304a288ab32dcaeb153458507114217e01b8e2d20fd` | `(None, 300, 300, 3)`, float32 | 2-way softmax |
| Cancer type | `best_model_final.keras` | `a71aedac0c1b729aaaaaf2c68b916171f4fffee3a4f37581b2b590194aaf2d6f` | `(None, 300, 300, 3)`, float32 | 8-way softmax |

The role assignment matches the filenames and output widths. The files were saved with Keras 3.13.2 metadata. Both load and run with TensorFlow 2.22.0 / Keras 3.16.0 on this Windows CPU environment. The model archive configs show an EfficientNetB6 feature extractor and softmax output heads.

## Input pipeline found in the notebook

Notebook cells 10 and 18 decode three channels, resize to 300×300, and cast to float32. The tensor remains in the 0–255 pixel range; there is no external `/255` scaling in those functions. The saved EfficientNetB6 submodels each contain internal rescaling, normalization, and channel rescaling layers. Training augmentation (flips, rotations, crop, brightness, contrast, and saturation) is applied only to the training dataset and must not be applied during inference.

The downloaded ISIC 2019 dataset is described in the notebook as 224×224 JPEGs, which the notebook then resizes to 300×300. This validation did not inspect that dataset locally or independently reproduce the training pipeline.

## Synthetic runtime check

Both artifacts were loaded with `compile=False` and called with the same deterministic 300×300 RGB float32 coordinate gradient in the 0–255 range. For each artifact, the observed output had the expected width, contained finite values in `[0, 1]`, and summed to 1 within `1e-6`. This checks loadability and tensor/probability shape only. The synthetic tensor is not a skin image, and its output has no diagnostic meaning.

Re-run after installing the optional pinned runtime and keeping the ignored model files in the project root:

```powershell
Set-Location backend
pip install -r requirements-ml.txt
Set-Location ..
python scripts/validate_skin_artifacts.py
```

## Class order and limitations

- Binary model (`benign_&_malignant_model.keras`): index 0 → `benign`; index 1 → `malignant`. Notebook cell 40 sets `class_names = ['benign', 'malignant']`, and the following scikit-learn report applies these names to labels 0 and 1. The saved report support counts (3,122 and 678) match the two target counts in the notebook’s dataset summary after its held-out split. `binary_model_config.json` records the same order. The external label-generation CSV/code is not included for independent verification.
- Cancer-type model (`best_model_final.keras`), in output-index order as provided by the project owner: 0 → `akiec`, 1 → `bcc`, 2 → `bkl`, 3 → `df`, 4 → `mel`, 5 → `nv`, 6 → `scc`, 7 → `vasc`.
- The notebook’s type-training cells list nine names (`ak, akiec, bcc, bkl, df, mel, nv, scc, vasc`) and a nine-unit head, which conflicts with this artifact’s eight outputs and the owner-provided final mapping. The supplied mapping is recorded for this artifact; the absent label-transformation code and CSV prevent independent training-pipeline verification.
- This run did not evaluate a labeled public sample, re-run the notebook’s held-out test split, verify class-wise metrics, or establish clinical performance. No accuracy or safety claim is made.

## Inference module behavior

- Both model files are SHA-256 checked against the manifest before loading. A process-local registry cache constructs the module once per module code and model directory.
- Input must be a decoded HWC RGB `uint8` array. The shared preprocessing path resizes to 300×300 and casts to float32 without dividing by 255; file magic-byte, size, dimension, and metadata stripping checks belong to the separate image-intake task.
- Both classifiers consume the image only. Optional intake metadata is saved with the demo case for the workflow.
- In the default profile, the binary model runs first. The type model runs when the binary model's highest-probability class is `malignant`. If the binary model selects `benign`, type probabilities are omitted.
- Each evaluated stage is checked for finite, bounded probabilities that sum to 1. `needs_specialist` is set if any evaluated stage has a top probability below 0.60. The manifest high-risk alert is set if `mel`, `bcc`, or `scc` appears in the type model's top two at probability ≥ 0.25.
- The demo shows raw softmax scores and threshold-triggered flags on computer-generated images. Probability calibration, behavior on out-of-distribution inputs, and local clinical performance remain unverified.
- The prediction result carries per-stage model versions and SHA-256 values, a hashed input tensor, elapsed inference time, and the required “AI suggestion — requires clinician confirmation.” disclaimer. It does not create database records, generate a heatmap, or establish clinical performance.

## Optional disease-first demo profile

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

The notebook's training pipeline decodes three RGB channels, resizes with TensorFlow to 512 × 512 and passes float32 values in 0–255 to the first stage. The older malignancy and lesion-type classifiers continue to use 300 × 300 inputs. The notebook fine-tunes a checkpoint referenced from another Kaggle notebook. The checkpoint lineage and patient-level separation of the dataset splits have not been independently verified.

A synthetic-input smoke check verified six finite scores that sum to 1. Controlled tests cover malignant routing and disagreement between the group and malignancy models. The six groups cover the training dataset's label set. Clinical performance, probability calibration, and the ability to rule out cancer remain unverified.

The local `disease_first` profile runs the group classifier first. A top malignant group runs the binary malignancy model. The lesion-type classifier runs when both stages rank malignant first. A disagreement between the first two stages sets the existing specialist-review flag and skips lesion typing. The existing uncertainty threshold applies to every stage that ran. The two-stage profile remains the default, and saved cases retain their original scores and model versions.

## Image intake

- Upload bytes are validated using Pillow's decoded file format, then checked against the manifest's JPEG/PNG/WebP allowlist, 10 MiB byte limit, 224×224 minimum, and 40 megapixel ceiling. The dimension ceiling is checked before full pixel decoding; Pillow's decompression-bomb warning is treated as an error.
- Animated and transparent images are rejected. EXIF orientation is applied and image data is re-encoded without EXIF or other copied metadata before storage. Output is lossless for PNG/WebP and highest-quality JPEG.
- Objects use 256-bit random names and are uploaded to the configured private S3-compatible bucket without a public ACL or PHI-bearing object metadata. Storage and decoding run off the event loop. The storage service returns only object key, content hash, dimensions, byte size, and MIME type for tenant-scoped persistence by the case workflow.
- The storage adapter creates the bucket on first use when it is missing. Deployment must keep the bucket private and provide production credentials and an HTTPS endpoint.
