# Garbage detection AI module

For YOLO connected to your existing 9600-baud Arduino sorting sketch (fixed
pickup center, no ROS), see [YOLO_ARDUINO.md](YOLO_ARDUINO.md).

A standalone Python module that fine-tunes **YOLOv8n** to detect **PLASTIC,
PAPER, METAL, GLASS, ORGANIC**, then runs on images, videos, and webcams. Uncertain
or unmapped detections become `UNKNOWN`. No ROS2 is implemented. An optional,
separate supervised Uno/PCA9685 motion-test module is documented in
[HARDWARE_SETUP.md](HARDWARE_SETUP.md); automatic sorting/gripper control remains disabled.

**Local status (2026-10-18):** the prepared dataset and a fine-tuned
`models/best.pt` exist in this workspace; neither is intended for source control.
See [DETECTION_DIAGNOSIS.md](DETECTION_DIAGNOSIS.md) for measured performance
and limitations. Existing `yolov8n.pt` and `yolov8s.pt` are generic pretrained
weights, not the fine-tuned five-class waste model. Physical sorting is not verified.

## Detection and fine-tuning

YOLO predicts multiple object bounding boxes and class scores in one network
pass, then filters overlapping predictions. Pretrained weights have learned
general visual features and COCO classes. Fine-tuning adjusts those weights using
your annotated waste examples and a five-class detection head.

A generic `bottle` prediction does not establish whether its material is plastic
or glass; generic COCO names are deliberately not mapped to waste materials.
Even a fine-tuned category is a visual prediction, not verified physical material
identification. Mixed, dirty, transparent, or unfamiliar objects may be ambiguous.

## Structure

```text
main.py                     inference CLI
config/config.yaml          model, thresholds, training defaults
config/class_mapping.yaml   model class names -> standardized categories
config/taco_mapping.yaml    explicit original TACO names -> category / null
config/sources.example.yaml source conversion/merge manifest
config/data.yaml            dataset template
src/detector.py             BGR image -> structured detections
src/classifier.py           mapping and confidence policy
src/dataset_validator.py    labels, boxes, coverage, groups, duplicates
src/preparation.py          COCO/YOLO conversion, merge, grouped splitting
src/training.py             training and evaluation
src/inference.py            image/video/webcam workflow
src/camera.py               source parsing/capture
src/tracking.py             approximate IoU event deduplication
src/visualization.py        overlays
src/utils.py                configuration validation and paths
scripts/                    train, validate, predict, prepare/check, smoke
tests/                      automated tests
datasets/                   created by preparation, ignored by Git
models/                     best.pt after successful training
outputs/                    separate training/evaluation/inference runs
core/                       retained legacy prototype; unused by main.py
```

## Environment setup

Ubuntu 22.04, starting in the repository root. Python 3.10+ is required; an
isolated Python 3.10/3.11 environment is recommended.

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip git libgl1 libglib2.0-0
cd garbage_ai
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
# CPU baseline; replace this line with the appropriate CUDA install if needed:
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m pip check
```

For NVIDIA CUDA, install a suitable GPU driver and use the installation command
from the [official PyTorch selector](https://pytorch.org/get-started/locally/)
instead of the CPU command. Choose the build compatible with your driver and
Python version. Verify GPU visibility:

```bash
nvidia-smi
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
```

Windows PowerShell, starting in the repository root:

```powershell
cd garbage_ai
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m pip check
```

If activation is blocked, invoke `.\.venv\Scripts\python.exe` directly. Replace
the CPU installation with the appropriate CUDA build when needed. Use GUI
`opencv-python` for webcam windows, not headless OpenCV. Install only one OpenCV
distribution in the environment. Training defaults to zero loader workers for
Windows compatibility.

All subsequent commands run from **garbage_ai/**. Paths in configuration files
are relative to the file's directory; command-line paths are relative to the
working directory. Default models/outputs remain anchored to this module.
The training weight name `yolov8n.pt` is a special pretrained-model alias;
other weight paths in configuration are resolved relative to that file.

## Dataset acquisition and annotation

Use object detection data with bounding boxes. Whole-image classification
datasets need box annotation before use. Capture representative deployment
lighting, backgrounds, scales, and occlusions. Annotate every relevant object
using CVAT, Label Studio, or another annotation tool and export YOLO detection
or COCO format. Review mixed-material category policy and ambiguous examples.
Keep video sequences, capture sessions, and repeated views of one physical item
in the same split.

### TACO acquisition

The [official TACO repository](https://github.com/pedropro/TACO) includes
annotations and a downloader; cloning alone does not fetch all images. Review
dataset and individual image licenses before redistribution.

```bash
mkdir -p datasets/raw
git clone https://github.com/pedropro/TACO.git datasets/raw/TACO
python -m pip install pillow requests tqdm
cd datasets/raw/TACO
python download.py
cd ../../..
```

On PowerShell replace `mkdir -p datasets/raw` with
`New-Item -ItemType Directory -Force datasets/raw`. The other commands are the
same. Expected files: `datasets/raw/TACO/data/annotations.json` and images under
`data/batch_*/`. Retry failed downloads following the official instructions.
For another provider's archive, extract locally and point the source manifest
to the actual image and annotation folders.

`config/taco_mapping.yaml` explicitly lists all 60 original TACO labels. It maps
plausible single-material categories and excludes ambiguous/composite labels
with `null`, including drink cartons, crisp packets, and unlabeled litter.
Review the mapping as a project annotation policy, not proof of pure material.
Unlisted labels are errors. An image containing an excluded or crowd annotation
is skipped in full to avoid treating a visible unlabeled object as background.
Skipped images are listed in the preparation report.

The TACO source enables `dimension_mismatch: skip`: downloaded resized or
rotated derivatives whose decoded dimensions disagree with the original COCO
metadata are excluded and listed with both dimensions in the report. Raw files
and annotations are preserved; boxes are not stretched or rotated by guesswork.
Other COCO sources default to `dimension_mismatch: error`. Restore matching
originals or verify coordinate transforms before recovering excluded images.
The TACO source also sets `invalid_box: skip_image` to exclude and report an
entire image if it has an invalid/out-of-bounds COCO box, retaining neither
partial annotations nor guessed box corrections. Default behavior remains
`invalid_box: error`; malformed YOLO input labels always fail parsing.

TACO may not provide enough usable organic objects or independent groups for
this five-class task. Missing coverage is reported and blocks training. Collect
or merge additional annotated examples rather than treating TACO as sufficient
automatically.

### Prepare and split

Review `config/sources.example.yaml`. The TACO example groups each batch
directory into one split. Audit related scenes across batches too; batch grouping
alone cannot prove independence. For explicit capture groups create a YAML file:

```yaml
batch_1/000000.jpg: session-001
batch_1/000001.jpg: session-001
batch_2/000000.jpg: session-002
```

Set `groups:` in the source manifest; it overrides `group_by_parent`. Include
every source image. Reuse group IDs across source datasets if they share scenes
or physical items. For genuinely independent images, explicitly set
`independent_images: true` after auditing near duplicates. A missing grouping
policy is rejected.

```bash
python scripts/prepare_dataset.py --manifest config/sources.example.yaml --dest datasets/waste --ratios 0.7 0.2 0.1 --seed 42
python scripts/check_dataset.py --data datasets/waste/data.yaml --report outputs/dataset_report.json
```

Preparation refuses existing destinations; use a new name when revising mapping
or splits. It writes `images/{train,val,test}`, matching `labels/{train,val,test}`,
`data.yaml`, `manifest.yaml` with group assignments, and
`preparation_report.json` with sources, hashes, skips, coverage, seed, and ratios.
Ratios are approximate by group count, not guaranteed by image count. A seeded
search seeks class coverage without separating a capture group.

Exact decoded-image duplicates, including copies across datasets, are rejected.
Cropping, recompression, or changed camera views may evade hashing: audit related
images and group them explicitly. Never augment before splitting. Freeze the
test set before experiments and do not tune hyperparameters on its scores. Do
not reshuffle an established benchmark test set when adding more data.

Generated `data.yaml` uses an absolute local path and this fixed order:

```yaml
path: /absolute/path/to/garbage_ai/datasets/waste
train: images/train
val: images/val
test: images/test
names: [PLASTIC, PAPER, METAL, GLASS, ORGANIC]
```

Each YOLO label row is `class_id x_center y_center width height`, normalized to
[0,1]. The whole box must be inside the image with positive width and height.
Validation detects missing labels, malformed rows, invalid/out-of-range IDs,
non-finite boxes, duplicate annotations, unreadable images, empty splits, missing
class coverage, group leakage, and exact duplicates. Empty annotations are
counted and warned; use them only for reviewed background images. Orphan labels
and instance imbalance above 10:1 are warned.

`check_dataset.py --allow-missing-classes` is diagnostic only. Training and
evaluation require all five classes in all three splits and an audited
`manifest.yaml` grouping record. Local `images/<split>` directories, including
nested files, are supported. Text-list splits and automatic dataset download
directives are intentionally unsupported.

### Merge compatible datasets

Add sources to the supplied manifest. A YOLO source needs `format: yolo`,
`images`, `labels`, its original ordered `names` list, an explicit mapping file,
and a grouping policy. Label directories mirror image directories. Source IDs
are converted through names into the common five-class ordering. COCO sources
need images, annotations, mapping, and grouping policy. Duplicates must be
reconciled manually. Preparation merges raw sources before splitting; it does
not silently preserve provider splits.

## Fine-tune and save checkpoints

```bash
python scripts/train.py --data datasets/waste/data.yaml --weights yolov8n.pt --epochs 100 --batch 8 --imgsz 640 --device auto --lr0 0.001 --patience 20
```

`auto` chooses the first CUDA GPU when available, otherwise CPU. Force `--device
cpu` or `--device 0`. The explicit pretrained training default `yolov8n.pt` may
download official weights if absent. Inference requires existing local weights
and never silently downloads them. Load only trusted model checkpoints.

Each run gets `outputs/train/train_<UTC timestamp>/` containing the requested
configuration, package versions, normalized dataset configuration, validation
report, status, Ultralytics `args.yaml`, `results.csv`, plots, and
`weights/best.pt` / `weights/last.pt`. AdamW is selected so `--lr0` is honored.
Early stopping uses validation performance.

Successful training copies the best model to **models/best.pt**. An existing
default model is backed up to `previous_export.pt` inside the new run before
replacement. Override the export with `--export path/to/best.pt`. Interrupted
or failed runs retain available logs/checkpoints and do not publish a successful
model. CUDA memory errors give instructions to reduce `--batch` (try 1), reduce
`--imgsz` (try 320), or use CPU; hyperparameters are not silently changed.

## Evaluation and interpretation

```bash
python scripts/validate.py --weights models/best.pt --data datasets/waste/data.yaml --split val --device auto
python scripts/validate.py --weights models/best.pt --data datasets/waste/data.yaml --split test --device auto
```

Evaluate validation during development and the frozen test set after model
selection. Weights must have five class names in the dataset's order; generic
COCO weights are rejected. Outputs under `outputs/evaluation/eval_<timestamp>/`
include `metrics.json`, per-class metrics, Ultralytics plots, Matplotlib
`per_class_ap.png`, dataset report, settings, and checkpoint hash. Missing
per-class values are null rather than invented measurements.

- Precision: how many predicted objects are correct.
- Recall: how many annotated objects were found.
- mAP50: mean class average precision at box IoU 0.50.
- mAP50-95: mean AP across IoU thresholds 0.50 to 0.95, stricter about box quality.

Precision/recall use Ultralytics' validation operating-point procedure and are
not necessarily measured at the application's 0.60 threshold. AP uses a low
prediction floor to measure the confidence curve. Inspect per-class scores and
confusion matrices; aggregate scores can hide weak organic/glass detection.

## Image, video, and webcam inference

After training has produced `models/best.pt`:

```bash
python main.py --source 0
python main.py --source path/to/image.jpg
python main.py --source path/to/video.mp4
python main.py --source 0 --weights models/best.pt --conf 0.7 --device auto
python main.py --source path/to/video.mp4 --no-show --max-frames 300
python scripts/predict.py --source path/to/image.jpg --weights models/best.pt
```

Webcams display by default: press **q**, **Esc**, or **Ctrl+C** to stop. Images
and files default to no display; `--show` enables it (images wait for a key).
Headless cameras use `--no-show` and Ctrl+C or `--max-frames`. Check Windows
camera privacy settings and try another index for USB/mobile cameras.

Unique `outputs/predict/predict_<timestamp>/` folders contain `annotated.jpg`
or `annotated.mp4`, `detections.jsonl`, `events.jsonl`, settings and summary;
images also have `result.json`. Media never overwrites the source. MP4V is used
for video. Webcam recordings use reported FPS (30 fallback); when inference is
slower, playback may run faster than wall time. JSON includes processing
timestamps and video source time offsets.

Overlays show accepted boxes, standardized class names, confidence, optional track
IDs, FPS, and inference time. Frame FPS measures inference plus tracking,
excluding drawing/encoding/display; it is not camera FPS. Inference timing wraps
model preprocessing, execution, and postprocessing.

Uncertain proposals are hidden in the overlay by default but are retained as
`UNKNOWN` in JSON. `--show-unknown` displays them explicitly as
`UNCERTAIN (guess: ...)`, not accepted categories. The overlay distinguishes the
number of accepted detections from uncertain proposals.

`detection_floor` (default 0.05) retains uncertain proposals. The acceptance
threshold (default 0.60, overridden by `--conf`) determines whether a mapped
category is accepted. Proposals below the floor are discarded by YOLO; retained
low-confidence or unmapped proposals return `UNKNOWN`.

The current config has a **PLASTIC-only threshold of 0.30**, measured against
the existing fine-tuned checkpoint's validation split. Other categories remain
at 0.60. Set `inference.category_thresholds` for category-specific thresholds;
`--conf` explicitly overrides all of them. Recheck thresholds after changing
weights. A lower threshold trades precision for recall; it does not teach a
missing class or fix wrong material predictions.

Reproduce the validation-only comparison (no thresholds fitted on the test set):

```bash
python scripts/analyze_confidence.py --weights models/best.pt --data datasets/waste/data.yaml --device 0
```

It saves `outputs/confidence_analysis.json` with one-to-one, class-aware box
matching at IoU 0.5. These operating-point metrics are not mAP and do not prove
accuracy on a different webcam scene. See `DETECTION_DIAGNOSIS.md` for the actual
observations and limits of the current model.

Class-aware IoU matching associates adjacent-frame boxes. Inference still runs
every frame; `detections.jsonl` keeps everything. `events.jsonl` emits new tracks
or category changes to reduce repeated downstream processing. This is approximate
identity: occlusion, crossings, camera movement, or long absence can change IDs.
Use `--no-track` to disable. Recording and logs grow linearly with duration.

## Python interface and future ROS2 integration

```python
import cv2
from src.detector import GarbageDetector
from src.utils import load_config

cfg = load_config()
detector = GarbageDetector(cfg['model']['path'], cfg['class_mapping'],
                           confidence_threshold=cfg['inference']['confidence_threshold'],
                           category_thresholds=cfg['inference'].get('category_thresholds', {}),
                           device='auto')
image = cv2.imread('test.jpg')  # nonempty uint8 BGR H x W x 3
result = detector.predict(image)  # optional timestamp=<capture Unix seconds>
for detection in result['detections']:
    print(detection)
```

The JSON-serializable frame includes `timestamp`, `image_width`, `image_height`,
`inference_time_ms`, and `detections`. Illustrative detection schema (not an
observed model result):

```json
{"class_name":"plastic","category":"PLASTIC","confidence":0.91,
 "bbox":[10.0,20.0,80.0,100.0],"timestamp":1700000000.0}
```

Boxes are xyxy image pixels; timestamps are Unix seconds. The detector adapter
does not open cameras, draw, track, or import ROS2. A future node can convert a
camera message to BGR, pass capture time, call `predict`, and publish fields.
Use one inference worker per detector instance and avoid stale camera queues.
Caller-side tracking is available through `ObjectTracker.update(detections)`.

**Do not estimate real-world 3D coordinates from bounding boxes alone.** Future
positioning requires camera calibration and depth information, a calibrated
plane, or another suitable positioning method. No physical positions or robotic
commands are produced here.

## Tests and smoke procedure

These need no dataset download, camera, or trained model:

```bash
python -m pytest -q
python scripts/smoke_test.py
python main.py --help
python scripts/train.py --help
python scripts/validate.py --help
```

Tests cover mappings, thresholds, unknowns, malformed config, boxes, missing
weights, grouped preparation, duplicate leakage, COCO conversion, result
serialization, image/video encoding, tracking, and train/evaluation adapters.
Training/evaluation unit tests use mocks, not learned models or measured accuracy.
Temporary synthetic data is used only as test fixtures.

If local pretrained weights already exist, exercise real inference:

```bash
python scripts/smoke_test.py --weights yolov8n.pt --device cpu
python scripts/smoke_test.py --weights yolov8n.pt --device 0
```

This processes a synthetic image and three-frame video, saving artifacts under
`outputs/smoke`. It checks execution, not waste accuracy, and performs no training.
Do not rename COCO weights to `models/best.pt` and treat them as a waste model.

## Hardware and troubleshooting

A modern laptop CPU can run the module, but CPU training can be slow. Start
with YOLOv8n and small batches; an NVIDIA GPU with several GB of VRAM is useful.
Actual memory and speed depend on input, batch, driver, and hardware. Allow disk
space for raw data, copied splits, checkpoints, plots, and recordings.

| Problem | Action |
|---|---|
| Missing best.pt | Prepare/train or pass trusted five-class weights. |
| Missing class coverage | Add annotated examples in independent groups; inspect preparation reports. |
| Duplicate/related images | Reconcile copies and assign related captures to one group across sources. |
| CUDA unavailable | Check driver and PyTorch build, or use `--device cpu`. |
| GPU out of memory | Reduce batch/imgsz or use CPU. |
| Camera unavailable | Check index, privacy permissions, cable, and other applications. |
| GUI error | Use `--no-show`, or GUI OpenCV in a desktop session. |
| Video codec error | Check readable input, supported codec, and writable output. |
| All UNKNOWN | Inspect model names/mapping; COCO object names intentionally remain unknown. |
| Poor accuracy | Review annotations and deployment coverage; lowering thresholds is not fine-tuning. |
| Dependency conflicts | Use a fresh virtual environment with one OpenCV distribution. |

The implementation uses [Ultralytics training](https://docs.ultralytics.com/modes/train/)
and [validation](https://docs.ultralytics.com/modes/val/) interfaces, pinned to
Ultralytics 8.3.235. Review library and dataset licenses before distribution.
Passing local tests does not establish reliable material identification or
production robotics safety.
