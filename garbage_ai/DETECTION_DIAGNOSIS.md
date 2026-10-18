# Detection investigation — 18 October 2026

The user's live-view experience was that only paper was being detected usefully.
The five-class checkpoint and category mapping were inspected; no paper-only
class filter or class-ID remapping bug was found.

The recorded 2,065-frame webcam run contained accepted PAPER 419 times,
PLASTIC 128 times, METAL 270 times, and GLASS 9 times at the old 0.60 threshold.
These are repeated frame detections, not distinct objects or verified correct
predictions. It also contained 9,247 UNKNOWN proposals whose raw guesses were
previously displayed beside UNKNOWN; that presentation could be confusing.

## Changes and measured tradeoff

Ran the existing `models/best.pt` against all 145 validation images using CUDA
and 640-pixel input. Compared thresholds 0.10–0.90 using class-aware, one-to-one
IoU >= 0.50 matching. This analysis did not select thresholds using test labels.
Full results: `outputs/confidence_analysis.json`.

For PLASTIC (175 validation objects), the previous 0.60 threshold produced
59 true positives, 29 false positives, precision 0.670, recall 0.337, and F1 0.449.
At 0.30 it produced 88 true positives, 71 false positives, precision 0.553,
recall 0.503, and F1 0.527. The config now applies 0.30 to PLASTIC only. Other
classes retain 0.60; lowering their thresholds did not provide a sufficiently
convincing improvement on these small validation samples. `--conf` overrides
the whole policy when explicitly requested. Recalibrate after changing weights.

The default overlay now hides UNKNOWN proposals; `--show-unknown` restores them
with an explicit UNCERTAIN/guess label. JSON still retains every proposal. This
display change does not change model predictions, claim higher accuracy, or
erase uncertain detections from structured results.

## Model limitations remain

The previously saved test evaluation reports mAP50 0.213 and mAP50-95 0.157.
This checkpoint was trained on 713 plastic, 111 paper, 265 metal, 31 glass, and
only 3 organic instances. Organic test recall was zero, with only one organic
test example. More epochs or threshold changes cannot supply missing diversity.

The filtering/display change improves plastic sensitivity on validation data,
but does not establish a complete fix for webcam recognition. Reliable detection
of all five categories requires representative, box-annotated webcam/workspace
images, especially glass and organic, then fine-tuning and independent evaluation.
Keep all frames/views of a capture session in one split. Do not label every
unknown object as paper or infer its true material from a generic COCO class.
No new weights were trained or substituted during this investigation.

Verification: **78 automated tests passed**, including category-specific
thresholds, global override behavior, unknown handling, and one-to-one matching.
The updated CLI successfully ran the actual five-class checkpoint on the
existing test image using CUDA. Reapplying the new acceptance policy to saved
webcam proposals accepts PLASTIC 587 times instead of 128; PAPER, METAL, and
GLASS counts remain unchanged. These replay counts are not labeled accuracy
measurements. A new live-camera scene has not been evaluated here.

Run the updated app with the same camera used in the saved run:

```powershell
C:\Python313\python.exe -X utf8 main.py --source 1 --weights models/best.pt --device 0
```
