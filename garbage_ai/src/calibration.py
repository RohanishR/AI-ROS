"""Validation-only confidence analysis; never fit thresholds on test data."""
from collections import Counter
from pathlib import Path

import cv2

from .dataset_validator import EXTENSIONS, dataset_spec, parse_labels
from .tracking import iou
from .utils import CATEGORIES, device_name, write_json


def match_predictions(predictions, targets, threshold, match_iou=0.5):
    """Class-aware, confidence-ordered, one-to-one box matching."""
    available = set(range(len(targets)))
    tp, fp = Counter(), Counter()
    for det in sorted(predictions, key=lambda d: d['confidence'], reverse=True):
        if det['confidence'] < threshold:
            continue
        cls = det['class_name']
        matches = [(iou(det['bbox'], targets[i]['bbox']), i) for i in available
                   if targets[i]['class_name'] == cls]
        score, index = max(matches, default=(0, None))
        if score >= match_iou:
            available.remove(index)
            tp[cls] += 1
        else:
            fp[cls] += 1
    return tp, fp


def scores(tp, fp, support):
    precision = tp/(tp+fp) if tp+fp else 0.0
    recall = tp/support if support else 0.0
    return dict(tp=tp, fp=fp, fn=support-tp, support=support, precision=precision,
                recall=recall, f1=2*precision*recall/(precision+recall) if precision+recall else 0.0)


def analyze_confidence(weights, data, output, device='auto', imgsz=640):
    from ultralytics import YOLO
    if not Path(weights).is_file():
        raise FileNotFoundError(weights)
    _, names, splits = dataset_spec(data)
    model = YOLO(str(weights))
    if [model.names[i].upper() for i in range(len(model.names))] != names:
        raise ValueError('Checkpoint class ordering does not match dataset')
    folder = splits['val']
    images = sorted(p for p in folder.rglob('*') if p.suffix.lower() in EXTENSIONS)
    if not images:
        raise ValueError('Validation split is empty')
    thresholds = [round(i/100, 2) for i in range(10, 91, 5)]
    tp = {t: Counter() for t in thresholds}
    fp = {t: Counter() for t in thresholds}
    support = Counter()
    device = device_name(device)
    for index, path in enumerate(images):
        image = cv2.imread(str(path))
        if image is None:
            raise ValueError(f'Unreadable validation image: {path}')
        height, width = image.shape[:2]
        label = folder.parent.parent/'labels'/folder.name/path.relative_to(folder).with_suffix('.txt')
        targets = [dict(class_name=names[c], bbox=[(x-w/2)*width, (y-h/2)*height, (x+w/2)*width, (y+h/2)*height])
                   for c,x,y,w,h in parse_labels(label, len(names))]
        support.update(t['class_name'] for t in targets)
        result = model.predict(image, conf=0.1, imgsz=imgsz, device=device, verbose=False)[0]
        predictions = [dict(class_name=result.names[int(b.cls.item())].upper(),
                            confidence=float(b.conf.item()), bbox=b.xyxy[0].tolist()) for b in result.boxes]
        for threshold in thresholds:
            matched, false = match_predictions(predictions, targets, threshold)
            tp[threshold].update(matched)
            fp[threshold].update(false)
        if (index+1) % 25 == 0:
            print(f'Validation threshold analysis: {index+1}/{len(images)}', flush=True)
    rows = []
    for t in thresholds:
        rows.append(dict(threshold=t, overall=scores(sum(tp[t].values()), sum(fp[t].values()), sum(support.values())),
                         per_class={n: scores(tp[t][n], fp[t][n], support[n]) for n in CATEGORIES}))
    report = dict(split='val', images=len(images), weights=str(Path(weights).resolve()), imgsz=imgsz,
                  matching_iou=0.5, results=rows,
                  note='Operating-point estimates on validation data, not AP or proof of webcam accuracy. Small classes are unreliable.')
    write_json(output, report)
    return report
