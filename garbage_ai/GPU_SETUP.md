# NVIDIA GPU training on this laptop

Hardware detected on 11 October 2026: NVIDIA GeForce RTX 3050 Laptop GPU,
4 GB VRAM, NVIDIA driver 616.56. The project's virtual environment initially
contains CPU-only PyTorch, so it cannot use this GPU. A separate existing
installation at `C:\Python313\python.exe` already has PyTorch 2.6.0+cu124 with
CUDA available. Use that explicit interpreter now:

```powershell
cd "C:\Users\charu\Desktop\Project\AI ROS\garbage_ai"
C:\Python313\python.exe -X utf8 scripts/smoke_test.py --weights yolov8n.pt --device 0
# After preparing and validating the splits:
C:\Python313\python.exe -X utf8 scripts/train.py --data datasets/waste/data.yaml --epochs 5 --batch 2 --imgsz 320 --device 0
```

This path bypasses an activated CPU-only venv. The duplicate CUDA wheel download
into `.venv` was cancelled because it was progressing slowly; the venv packages
were not replaced. No driver change is needed. The existing main Python
environment is shared; its unrelated dependency conflicts are recorded in
`VERIFICATION.md`.

For a future self-contained CUDA installation inside `.venv`, use these commands
from `garbage_ai` (a roughly 2.5 GB torch download is required):

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pip install -r requirements-cuda.txt
.\.venv\Scripts\python.exe -X utf8 -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"
.\.venv\Scripts\python.exe -X utf8 scripts/smoke_test.py --weights yolov8n.pt --device 0
```

The pinned torch/torchvision pair comes from the
[official PyTorch CUDA 12.4 installation instructions](https://pytorch.org/get-started/previous-versions/#v260).
The wheel supplies its CUDA runtime; a separate system CUDA toolkit is not
required for this standard PyTorch workflow. Always invoke the project's venv
Python or activate that venv to avoid using another installation.

Once the optional installation above and dataset preparation/validation succeed,
the equivalent venv command is:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/train.py --data datasets/waste/data.yaml --epochs 5 --batch 2 --imgsz 320 --device 0
```

This short run verifies training execution; it is not sufficient evidence of a
reliable five-class model. After reviewing data quality and class coverage, a
longer run can use `--epochs 100 --batch 2 --imgsz 640 --device 0`. If CUDA runs
out of memory, reduce batch to 1 or image size to 320. Keep the laptop plugged in.
Training logs should identify `CUDA:0` and the RTX 3050; `nvidia-smi` can show GPU
activity while training. Default `device: auto` also selects CUDA once available.

## Dataset dimension handling

All 1,500 expected TACO image paths exist, but existence does not prove their
contents match the annotation metadata. Preparation originally stopped at
`datasets/raw/TACO/data/batch_11/000004.jpg`: downloaded dimensions are 292x640,
while COCO metadata specifies 1824x4000. EXIF orientation was absent, so this is
not an automatic rotation discrepancy. Other files also have inconsistent or
swapped dimensions. The TACO source now explicitly uses `dimension_mismatch:
skip`: preparation excludes these files and records expected/actual dimensions
in `preparation_report.json`, without changing raw data or guessing box transforms.
Other COCO sources keep strict error behavior by default. Restore matching
originals or verify image/coordinate transformations to recover excluded data.

Only five organic annotations survive the current exclusion policy; improve
that coverage before expecting useful organic classification. No GPU waste
training has been claimed by this setup document.
