# Brain MRI slice model

The supplied `mri.keras` archive is pinned to SHA-256 `f661fcec05bc3641921461eb1fcaa1f3d2a5b68b57bce5a1ef23714c765974c8` and saved with predictions as version `brain-mri-f661fcec05bc`.

## Input and outputs

The notebook evaluates individual 2D JPEG slices. The demo accepts one JPEG or PNG, with a 64 × 64 minimum, 10 MiB byte limit, and four-megapixel limit. The upload uses the private raster-image pipeline, which validates and re-encodes the content without file metadata. The worker resizes to 299 × 299 RGB using nearest-neighbor interpolation and scales pixels to float32 in [0, 1], following the notebook's evaluation generator. Visit metadata is kept with the case.

The notebook's directory iterator assigns the following output order.

| Index | Label |
| --- | --- |
| 0 | Glioma |
| 1 | Meningioma |
| 2 | No tumor |
| 3 | Pituitary tumor |

The Keras 2.13.1 archive uses a legacy model configuration. The worker reconstructs the Xception graph and classifier from the notebook, loads the pinned layer weights, and leaves the original archive untouched. The implementation uses the locally installed TensorFlow runtime and downloads no weights at startup.

## Evidence and limits

The notebook reports 94.38% accuracy on its 800-image test set. This is an author-reported result. The local checks verify loading, preprocessing, and numerical outputs on synthetic images. Patient-level separation, external performance, calibration, MRI sequence suitability, and behavior on unfamiliar inputs remain unverified. The score flag uses the demo's provisional threshold of 0.60. The demo does not issue an urgent clinical recommendation from this model.

The demo handles a single slice. DICOM, NIfTI, study ZIPs, volume interpretation, and heatmaps are outside this model integration. A score for the “No tumor” class does not rule out a tumor and all outputs require clinician confirmation.

## Local activation

Store the artifact at the repository root or in `MODELS_DIR`. Set `DEMO_MRI_ENABLED=true` and `DEMO_ACCESS_PLAN=paid_demo` in the local API and worker configuration. The demo worker can serve both modules or run separately with `--module brain_mri`. Assign the reviewing demo clinician to Brain MRI under Clinic administration.
