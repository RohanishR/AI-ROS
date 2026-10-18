"""Strict local YOLO detection dataset validation."""
import hashlib
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .utils import CATEGORIES, read_yaml, resolve

EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff', '.webp'}


def image_hash(path):
    image = cv2.imread(str(path))
    if image is None:
        raise ValueError(f'Unreadable image: {path}')
    return hashlib.sha256(str(image.shape).encode() + image.tobytes()).hexdigest()


def parse_labels(path, class_count):
    if not Path(path).is_file():
        raise ValueError(f'Missing label: {path}; use an empty file only for verified background images')
    boxes = []
    for line_number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        try:
            fields = line.split()
            if len(fields) != 5:
                raise ValueError('expected class x_center y_center width height')
            values = np.asarray([float(x) for x in fields])
            cls, x, y, w, h = values
            if not np.isfinite(values).all() or cls != int(cls) or not 0 <= cls < class_count:
                raise ValueError('invalid class ID or non-finite value')
            if not 0 < w <= 1 or not 0 < h <= 1 or x-w/2 < -1e-6 or y-h/2 < -1e-6 or x+w/2 > 1+1e-6 or y+h/2 > 1+1e-6:
                raise ValueError('box must have positive size and lie within normalized image bounds')
            row = (int(cls), float(x), float(y), float(w), float(h))
            if row in boxes:
                raise ValueError('duplicate annotation')
            boxes.append(row)
        except (ValueError, OverflowError) as exc:
            raise ValueError(f'{path}:{line_number}: {exc}') from exc
    return boxes


def dataset_spec(path):
    path = Path(path).resolve()
    data = read_yaml(path)
    names = data.get('names')
    if isinstance(names, dict):
        if set(names) != set(range(len(names))):
            raise ValueError('names IDs must be contiguous integers starting at zero')
        names = [names[i] for i in range(len(names))]
    if names != list(CATEGORIES):
        raise ValueError(f'data.yaml names must be exactly {list(CATEGORIES)} in that order')
    if 'download' in data:
        raise ValueError('Automatic dataset download directives are not accepted; prepare local data first')
    root = resolve(data.get('path', '.'), path.parent)
    splits = {}
    for split in ('train', 'val', 'test'):
        if not isinstance(data.get(split), str):
            raise ValueError(f'{split} must reference an image directory')
        folder = resolve(data[split], root)
        if not folder.is_dir() or folder.parent.name != 'images':
            raise ValueError(f'{split}: expected existing <root>/images/<split> directory: {folder}')
        splits[split] = folder
    return root, names, splits


def validate_dataset(path, require_all_classes=True):
    root, names, splits = dataset_spec(path)
    report = dict(errors=[], warnings=[], splits={}, groups_checked=False)
    hashes, group_splits = {}, {}
    manifest = root / 'manifest.yaml'
    groups = read_yaml(manifest).get('groups', {}) if manifest.exists() else {}
    report['groups_checked'] = bool(groups)
    if not groups:
        report['warnings'].append('No capture groups manifest: exact duplicates checked, related scenes/video frames require manual audit')
    for split, folder in splits.items():
        images = sorted(p for p in folder.rglob('*') if p.suffix.lower() in EXTENSIONS)
        counts, empty = Counter(), 0
        if not images:
            report['errors'].append(f'{split}: no images')
        expected_labels = set()
        for image in images:
            label = folder.parent.parent / 'labels' / folder.name / image.relative_to(folder).with_suffix('.txt')
            expected_labels.add(label.resolve())
            try:
                digest = image_hash(image)
                if digest in hashes:
                    report['errors'].append(f'Duplicate image/leakage: {image} and {hashes[digest]}')
                else:
                    hashes[digest] = str(image)
                boxes = parse_labels(label, len(names))
                counts.update(names[row[0]] for row in boxes)
                empty += not boxes
                if groups:
                    group = groups.get(image.relative_to(root).as_posix())
                    if not isinstance(group, str) or not group:
                        report['errors'].append(f'Missing capture group: {image}')
                    elif group in group_splits and group_splits[group] != split:
                        report['errors'].append(f'Capture group leaks across splits: {group}')
                    else:
                        group_splits[group] = split
            except (ValueError, OSError) as exc:
                report['errors'].append(str(exc))
        labels_dir = folder.parent.parent / 'labels' / folder.name
        for orphan in labels_dir.rglob('*.txt'):
            if orphan.resolve() not in expected_labels:
                report['warnings'].append(f'Orphan label: {orphan}')
        report['splits'][split] = dict(images=len(images), empty_annotations=empty, instances={n: counts[n] for n in names})
        if empty:
            report['warnings'].append(f'{split}: {empty} empty annotations; verify these are intentional backgrounds')
        missing = [n for n in names if counts[n] == 0]
        if missing:
            report['errors' if require_all_classes else 'warnings'].append(f'{split}: missing categories {missing}')
        nonzero = [v for v in counts.values() if v]
        if nonzero and max(nonzero)/min(nonzero) > 10:
            report['warnings'].append(f'{split}: class imbalance exceeds 10:1')
    report['valid'] = not report['errors']
    return report
