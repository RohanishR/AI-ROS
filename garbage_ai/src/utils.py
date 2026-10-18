import json
import math
from pathlib import Path

import yaml


class UniqueKeyLoader(yaml.SafeLoader):
    """Reject silent YAML key overwrites in configuration and mappings."""


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise ValueError(f'Duplicate YAML key: {key}')
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = ('PLASTIC', 'PAPER', 'METAL', 'GLASS', 'ORGANIC')


def read_yaml(path):
    try:
        value = yaml.load(Path(path).read_text(encoding='utf-8'), Loader=UniqueKeyLoader)
    except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        raise ValueError(f'Cannot read YAML {path}: {exc}') from exc
    if not isinstance(value, dict):
        raise ValueError(f'{path}: expected a YAML mapping')
    return value


def number(value, name, low, high=float('inf')):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f'{name} must be a finite number in [{low}, {high}]')
    return value


def integer(value, name, low=1):
    number(value, name, low)
    if not isinstance(value, int):
        raise ValueError(f'{name} must be an integer')
    return value


def resolve(path, base=ROOT):
    p = Path(path)
    return p.resolve() if p.is_absolute() else (base / p).resolve()


def load_config(path=None):
    path = Path(path or ROOT / 'config/config.yaml').resolve()
    cfg = read_yaml(path)
    try:
        for key in ('model', 'inference', 'training'):
            if not isinstance(cfg[key], dict):
                raise ValueError(f'{key} must be a mapping')
        cfg['model']['path'] = str(resolve(cfg['model']['path'], path.parent))
        cfg['class_mapping'] = str(resolve(cfg['class_mapping'], path.parent))
        integer(cfg['model']['img_size'], 'model.img_size', 32)
        number(cfg['inference']['confidence_threshold'], 'confidence_threshold', 0, 1)
        number(cfg['inference']['detection_floor'], 'detection_floor', 0, 1)
        if cfg['inference']['detection_floor'] > cfg['inference']['confidence_threshold']:
            raise ValueError('detection_floor must not exceed confidence_threshold')
        thresholds = cfg['inference'].get('category_thresholds', {})
        if not isinstance(thresholds, dict):
            raise ValueError('inference.category_thresholds must be a mapping')
        for category, threshold in thresholds.items():
            if category not in CATEGORIES:
                raise ValueError(f'Invalid threshold category: {category}')
            number(threshold, f'{category} threshold', cfg['inference']['detection_floor'], 1)
        for name in ('epochs', 'batch', 'patience'):
            integer(cfg['training'][name], name)
        number(cfg['training']['lr0'], 'lr0', 1e-9, 1)
        integer(cfg['training']['seed'], 'seed', 0)
        for section in ('training', 'inference'):
            if not isinstance(cfg[section]['device'], (str, int)):
                raise ValueError(f'{section}.device must be auto, cpu, or a GPU index')
        if not isinstance(cfg['training']['weights'], str) or not cfg['training']['weights']:
            raise ValueError('training.weights must be a nonempty path or yolov8n.pt')
        if cfg['training']['weights'] != 'yolov8n.pt':
            cfg['training']['weights'] = str(resolve(cfg['training']['weights'], path.parent))
    except (KeyError, TypeError) as exc:
        raise ValueError(f'Invalid configuration {path}: missing or malformed {exc}') from exc
    return cfg


def device_name(requested):
    import torch
    requested = str(requested)
    if requested == 'auto':
        return '0' if torch.cuda.is_available() else 'cpu'
    if requested in ('cuda', 'cuda:0'):
        requested = '0'
    if requested != 'cpu' and (not requested.isdigit() or not torch.cuda.is_available() or int(requested) >= torch.cuda.device_count()):
        raise ValueError(f'Device {requested!r} unavailable; use --device cpu or auto')
    return requested


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding='utf-8')


def bbox_xyxy(box):
    if len(box) != 4:
        raise ValueError('Bounding box must contain four xyxy coordinates')
    x1, y1, x2, y2 = [number(v, 'bbox coordinate', 0) for v in box]
    if x2 <= x1 or y2 <= y1:
        raise ValueError('Bounding box must have positive width and height')
    return [float(x1), float(y1), float(x2), float(y2)]
