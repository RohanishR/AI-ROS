"""Convert/merge COCO or YOLO sources, then split capture groups."""
import json
import math
import random
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import yaml

from .dataset_validator import EXTENSIONS, image_hash, parse_labels, validate_dataset
from .utils import CATEGORIES, read_yaml, resolve, write_json


def inside(root, relative):
    path = resolve(relative, root)
    if not path.is_relative_to(root):
        raise ValueError(f'Image path escapes source directory: {relative}')
    return path


def collect_sources(manifest_path):
    manifest_path = Path(manifest_path).resolve()
    sources = read_yaml(manifest_path).get('sources')
    if not isinstance(sources, list) or not sources:
        raise ValueError('Manifest requires a nonempty sources list')
    records, skipped, seen, source_names = [], [], {}, set()
    for source in sources:
        name = source['name']
        if name in source_names:
            raise ValueError(f'Duplicate source name {name}')
        source_names.add(name)
        base = manifest_path.parent
        images = resolve(source['images'], base)
        mapping = read_yaml(resolve(source['mapping'], base))['mapping']
        if any(v is not None and v not in CATEGORIES for v in mapping.values()):
            raise ValueError('Dataset mapping targets must be a standard category or null')
        groups = read_yaml(resolve(source['groups'], base)) if source.get('groups') else None
        if groups is None and not source.get('group_by_parent') and not source.get('independent_images'):
            raise ValueError(f'{name}: supply groups, group_by_parent: true, or explicitly confirm independent_images: true after a scene/near-duplicate audit')
        candidates = []
        invalid_box_policy = source.get('invalid_box', 'error')
        if invalid_box_policy not in ('error', 'skip_image'):
            raise ValueError(f'{name}: invalid_box must be error or skip_image')
        if source['format'] == 'coco':
            dimension_policy = source.get('dimension_mismatch', 'error')
            if dimension_policy not in ('error', 'skip'):
                raise ValueError(f'{name}: dimension_mismatch must be error or skip')
            coco = json.loads(resolve(source['annotations'], base).read_text(encoding='utf-8'))
            names = {c['id']: c['name'] for c in coco['categories']}
            annotations = defaultdict(list)
            ids = {im['id'] for im in coco['images']}
            if len(ids) != len(coco['images']):
                raise ValueError('Duplicate COCO image IDs')
            for ann in coco['annotations']:
                if ann['image_id'] not in ids:
                    raise ValueError('Annotation references an unknown image ID')
                annotations[ann['image_id']].append(ann)
            for im in coco['images']:
                path = inside(images, im['file_name'])
                decoded = cv2.imread(str(path))
                if decoded is None:
                    raise ValueError(f'Missing or unreadable COCO image: {path}')
                if decoded.shape[:2] != (im['height'], im['width']):
                    expected = [im['width'], im['height']]
                    actual = [int(decoded.shape[1]), int(decoded.shape[0])]
                    if dimension_policy == 'skip':
                        skipped.append(dict(source=name, image=im['file_name'],
                                            reason='COCO dimension mismatch',
                                            annotation_size=expected, decoded_size=actual))
                        continue
                    raise ValueError(f'Incorrect COCO dimensions: {path}; annotation {expected}, decoded {actual}. '
                                     'Restore the matching original, or explicitly set dimension_mismatch: skip '
                                     'in this source manifest to exclude and report inconsistent images.')
                rows = []
                for ann in annotations[im['id']]:
                    if ann.get('iscrowd', 0):
                        rows.append((None, ()))
                        continue
                    x, y, w, h = ann['bbox']
                    rows.append((names[ann['category_id']], ((x+w/2)/im['width'], (y+h/2)/im['height'], w/im['width'], h/im['height'])))
                candidates.append((path, rows))
        elif source['format'] == 'yolo':
            names = source['names']
            if not isinstance(names, list) or not names or len(set(names)) != len(names):
                raise ValueError('YOLO source names must be a unique ordered list')
            labels = resolve(source['labels'], base)
            for path in sorted(images.rglob('*')):
                if path.suffix.lower() in EXTENSIONS:
                    rows = parse_labels(labels / path.relative_to(images).with_suffix('.txt'), len(names))
                    candidates.append((path, [(names[c], (x, y, w, h)) for c, x, y, w, h in rows]))
        else:
            raise ValueError(f'Unsupported source format: {source["format"]}')
        if not candidates:
            raise ValueError(f'No images found for source {name}')
        for path, rows in candidates:
            relative = path.relative_to(images).as_posix()
            group = groups.get(relative) if groups is not None else (f'{name}:{Path(relative).parent.as_posix()}' if source.get('group_by_parent') else f'{name}:{relative}')
            if not isinstance(group, str) or not group:
                raise ValueError(f'Missing/invalid capture group for {relative}')
            converted, excluded, invalid_image = [], False, False
            for label, box in rows:
                if label is None:
                    excluded = True
                    continue
                if label not in mapping:
                    raise ValueError(f'No explicit mapping for {label!r} in source {name}; add target category or null')
                category = mapping[label]
                x, y, w, h = box
                if not all(math.isfinite(v) for v in box) or min(w, h) <= 0 or min(x-w/2, y-h/2) < -1e-6 or max(x+w/2, y+h/2) > 1+1e-6:
                    if invalid_box_policy == 'skip_image':
                        # Exclude the complete image: retaining its other boxes
                        # would turn this annotated object into a false background.
                        skipped.append(dict(source=name, image=relative, reason='invalid bounding box',
                                            class_name=label, normalized_box=[v if math.isfinite(v) else str(v) for v in box]))
                        invalid_image = True
                        break
                    raise ValueError(f'Invalid source bounding box in {path}: {box}')
                if category is None:
                    excluded = True
                    continue
                converted.append((CATEGORIES.index(category), *box))
            if invalid_image:
                continue
            if excluded:
                skipped.append(dict(source=name, image=relative, reason='excluded or crowd annotation'))
                continue
            digest = image_hash(path)
            if digest in seen:
                raise ValueError(f'Duplicate input image: {path} and {seen[digest]}; reconcile annotations and remove duplicate')
            seen[digest] = str(path)
            records.append(dict(path=path, boxes=converted, group=group, hash=digest,
                                source=name, relative=relative, explicit_group=groups is not None or bool(source.get('group_by_parent'))))
    return records, skipped


def prepare_dataset(manifest, destination, ratios=(0.7, 0.2, 0.1), seed=42):
    if len(ratios) != 3 or any(not math.isfinite(r) or r <= 0 for r in ratios) or abs(sum(ratios)-1) > 1e-6:
        raise ValueError('Three positive split ratios must sum to 1')
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError(f'Destination already exists; use a new path: {destination}')
    records, skipped = collect_sources(manifest)
    groups = defaultdict(list)
    for record in records:
        groups[record['group']].append(record)
    if len(groups) < 3:
        raise ValueError('Need at least three independent capture groups for train/val/test')
    keys = sorted(groups)
    rng = random.Random(seed)
    best, best_score = None, -1
    ntrain = min(len(keys)-2, max(1, round(len(keys)*ratios[0])))
    nval = min(len(keys)-ntrain-1, max(1, round(len(keys)*ratios[1])))
    # Try deterministic assignments for class coverage; never divide a group.
    for _ in range(256):
        rng.shuffle(keys)
        chunks = (keys[:ntrain], keys[ntrain:ntrain+nval], keys[ntrain+nval:])
        score = sum(len({row[0] for k in chunk for rec in groups[k] for row in rec['boxes']}) for chunk in chunks)
        if score > best_score:
            best_score, best = score, [list(c) for c in chunks]
        if score == 15:
            break
    manifest_groups, provenance = {}, []
    for split, chunk in zip(('train', 'val', 'test'), best):
        (destination / 'images' / split).mkdir(parents=True)
        (destination / 'labels' / split).mkdir(parents=True)
        for group in chunk:
            for rec in groups[group]:
                stem = rec['hash']
                target = destination / 'images' / split / (stem + rec['path'].suffix.lower())
                shutil.copy2(rec['path'], target)
                label = destination / 'labels' / split / (stem+'.txt')
                label.write_text(''.join(f'{c} {x:.8f} {y:.8f} {w:.8f} {h:.8f}\n' for c,x,y,w,h in rec['boxes']), encoding='utf-8')
                manifest_groups[target.relative_to(destination).as_posix()] = group
                provenance.append(dict(source=rec['source'], original=rec['relative'], hash=stem, group=group, split=split))
    data = dict(path=str(destination), train='images/train', val='images/val', test='images/test', names=list(CATEGORIES))
    (destination / 'data.yaml').write_text(yaml.safe_dump(data, sort_keys=False), encoding='utf-8')
    (destination / 'manifest.yaml').write_text(yaml.safe_dump(dict(groups=manifest_groups)), encoding='utf-8')
    report = validate_dataset(destination / 'data.yaml')
    dimension_skips = sum(item['reason'] == 'COCO dimension mismatch' for item in skipped)
    if dimension_skips:
        report['warnings'].append(f'{dimension_skips} source images excluded for COCO dimension mismatches; '
                                  'see skipped entries in preparation_report.json. Raw images were not changed.')
    invalid_skips = sum(item['reason'] == 'invalid bounding box' for item in skipped)
    if invalid_skips:
        report['warnings'].append(f'{invalid_skips} source images excluded for invalid bounding boxes; '
                                  'see skipped entries in preparation_report.json.')
    report['source_images_skipped'] = len(skipped)
    if any(not rec['explicit_group'] for rec in records):
        report['warnings'].append('Some groups default to individual images. Audit near duplicates and assign capture groups before trusting split independence.')
    write_json(destination / 'preparation_report.json', dict(validation=report, skipped=skipped, seed=seed, ratios=ratios, provenance=provenance))
    return report
