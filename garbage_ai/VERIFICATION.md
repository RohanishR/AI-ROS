# Implementation verification — 10 October 2026

This record distinguishes execution checks from actual waste-model training.

## Environment used

Windows, Python 3.13.5; existing packages were reused. No dependencies were
installed or upgraded during implementation.

| Package | Observed version |
|---|---|
| PyTorch | 2.6.0+cu124 |
| Ultralytics | 8.3.235 |
| OpenCV | 5.0.0 |
| NumPy | 2.2.6 |
| PyYAML | 6.0.3 |
| pytest | 9.1.1 |
| Matplotlib | 3.10.6 |

CUDA was available. The README provides a clean-environment setup; this shared
Python environment is not dependency-clean. `pip check` reported pre-existing
missing `opencv-python-headless` requirements for albucore/albumentations and
an incompatible huggingface-hub version for transformers. These unrelated shared
packages were not changed. Use a fresh environment for reproducible training.

## Checks performed

- Automated suite: **66 tests passed**. Covers category mapping, confidence
  boundaries, unknown handling, invalid boxes/config, missing model weights,
  duplicate labels, capture groups/leakage, source conversion/merging, empty
  annotations, missing coverage, inference schema, image/video outputs,
  camera error cleanup, tracking, CLI failures, and train/evaluation adapters.
- Real pretrained `yolov8n.pt` loading and inference on a synthetic image and
  three-frame video passed on **CPU and CUDA**. Outputs were saved beneath
  `outputs/smoke/`.
- The actual inference CLI processed the existing `data/raw_data/test.jpeg`
  using pretrained YOLOv8n on CPU and saved annotated output plus structured
  detections under `outputs/predict/`.
- All seven application/dataset/train/evaluation entry-point help commands ran.
- Python compilation and Git whitespace checks passed.
- Original TACO category metadata was inspected: the explicit mapping covers
  its 60 original names. The official image downloader was inspected to verify
  acquisition commands. No full image dataset was downloaded.

Training/evaluation adapter tests use mocks and temporary fixture files; their
numbers are assertions about code behavior, not measured model performance.
Synthetic images are temporary tests, not a waste dataset.

## Not performed / remaining inputs

- No usable local five-class detection dataset was available or prepared.
- **No waste-model training or accuracy evaluation was completed.**
- **No `models/best.pt` exists yet.** Successful training will create it and
  retain the original at `outputs/train/train_<timestamp>/weights/best.pt`.
- Live webcam capture/display and Ubuntu execution were not tested physically.
- Long training runs, real CUDA-memory exhaustion, and trained-checkpoint
  evaluation remain to be exercised after acquiring data. OOM handling and
  checkpoint export were tested with mocks.

Next: obtain/annotate data, review mapping and capture groups, run preparation
and validation, then the README's training command. Test-set metrics should be
reported only after evaluating the resulting five-class checkpoint.

## Follow-up — 11 October 2026: local TACO preparation

The user downloaded all 1,500 TACO image paths. Full preparation found 238
dimension mismatches (including resized and orientation-inconsistent files) and
invalid boxes near image boundaries. Added explicit source policies to skip
and audit dimension-mismatched images and images with invalid boxes; strict
error handling remains the default for other sources. Raw downloads and original
annotations were not changed, and no coordinate transforms were guessed.

Preparation completed successfully at `datasets/waste/data.yaml` with zero
validation errors, exact-duplicate checks, and capture-group checks:

| Split | Images | Organic instances |
|---|---:|---:|
| train | 548 | 3 |
| val | 145 | 1 |
| test | 97 | 1 |

The preparation report records 710 skipped source images: 238 dimension
mismatches, 6 invalid-box images, and 466 excluded/crowd-category images. Some
issues overlap, so exclusions are counted once at their first applicable check.
All five classes are present in each split; severe imbalance remains. The
organic sample is too small for dependable learning or performance estimates.

The updated automated suite passed **70 tests**. GPU forward/backward execution
and pretrained YOLO smoke checks were previously verified with
`C:\Python313\python.exe` (PyTorch 2.6.0+cu124, RTX 3050). The separate `.venv`
still has CPU-only PyTorch. No waste-model training has been performed by this
preparation fix, and no new best checkpoint or accuracy is claimed.
