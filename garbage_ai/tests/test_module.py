import json
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import yaml

from src.classifier import WasteClassifier
from src.dataset_validator import parse_labels, validate_dataset
from src.detector import GarbageDetector
from src.inference import run_inference
from src.preparation import prepare_dataset
from src.tracking import ObjectTracker
from src.utils import CATEGORIES, ROOT, bbox_xyxy, load_config


def dump_yaml(path, value):
    path.write_text(yaml.safe_dump(value), encoding='utf-8')
    return path


@pytest.fixture
def classifier():
    return WasteClassifier(ROOT / 'config/class_mapping.yaml', 0.6)


@pytest.mark.parametrize('name,expected', [('Plastic', 'PLASTIC'), (' PAPER ', 'PAPER'), ('metal', 'METAL'), ('glass', 'GLASS'), ('organic', 'ORGANIC'), ('bottle', 'UNKNOWN'), ('chair', 'UNKNOWN')])
def test_class_mapping(classifier, name, expected):
    assert classifier.classify(name, 0.9) == expected


@pytest.mark.parametrize('confidence,expected', [(0.599, 'UNKNOWN'), (0.6, 'PLASTIC'), (0, 'UNKNOWN'), (1, 'PLASTIC')])
def test_threshold(classifier, confidence, expected):
    assert classifier.classify('plastic', confidence) == expected


@pytest.mark.parametrize('value', [float('nan'), float('inf'), -0.1, 1.1])
def test_bad_confidence(classifier, value):
    with pytest.raises(ValueError):
        classifier.classify('plastic', value)


@pytest.mark.parametrize('box', [[1, 2, 0, 4], [-1, 0, 4, 5], [1, 2, 3], [0, 0, float('nan'), 1], [0, 0, 0, 1]])
def test_bad_bbox(box):
    with pytest.raises(ValueError):
        bbox_xyxy(box)


def test_bbox():
    assert bbox_xyxy([1, 2, 3, 4]) == [1.0, 2.0, 3.0, 4.0]


@pytest.mark.parametrize('text', ['', '[]', 'model: [', 'model: 4'])
def test_bad_config(tmp_path, text):
    config = tmp_path / 'bad.yaml'
    config.write_text(text)
    with pytest.raises(ValueError):
        load_config(config)


def test_mapping_rejects_ambiguous_keys(tmp_path):
    path = dump_yaml(tmp_path / 'map.yaml', {'mapping': {'Plastic': 'PLASTIC', 'plastic': 'METAL'}})
    with pytest.raises(ValueError):
        WasteClassifier(path)


def test_missing_weights(tmp_path):
    with pytest.raises(FileNotFoundError, match='Train first'):
        GarbageDetector(tmp_path / 'absent.pt', ROOT / 'config/class_mapping.yaml')


class FakeDetector:
    def predict(self, image, timestamp=1234.0):
        return dict(timestamp=timestamp, image_width=image.shape[1], image_height=image.shape[0], inference_time_ms=2.0,
                    detections=[dict(class_name='plastic', category='PLASTIC', confidence=0.9, bbox=[2., 2., 20., 20.], timestamp=timestamp)])


def test_detector_result_format_and_low_confidence(classifier):
    # Test adapter behavior without importing/loading neural network weights.
    detector = GarbageDetector.__new__(GarbageDetector)
    detector.classifier = classifier
    detector.floor, detector.img_size, detector.device = 0.05, 64, 'cpu'
    box = SimpleNamespace(cls=np.array(0), conf=np.array(0.2), xyxy=np.array([[1, 2, 20, 30]]))
    detector.model = SimpleNamespace(predict=lambda *a, **kw: [SimpleNamespace(names={0: 'plastic'}, boxes=[box])])
    result = detector.predict(np.zeros((32, 32, 3), dtype=np.uint8), timestamp=100)
    json.dumps(result, allow_nan=False)
    assert result['detections'][0] == dict(class_name='plastic', category='UNKNOWN', confidence=0.2, bbox=[1., 2., 20., 30.], timestamp=100.)
    assert result['inference_time_ms'] >= 0
    with pytest.raises(ValueError):
        detector.predict(np.zeros((32, 32), dtype=np.uint8))


def test_image_inference_outputs(tmp_path):
    source = tmp_path / 'image.png'
    cv2.imwrite(str(source), np.zeros((64, 64, 3), dtype=np.uint8))
    run = run_inference(FakeDetector(), str(source), tmp_path / 'out', show=False)
    result = json.loads((run / 'result.json').read_text())
    assert result['detections'][0]['category'] == 'PLASTIC'
    assert cv2.imread(str(run / 'annotated.jpg')) is not None
    assert json.loads((run / 'summary.json').read_text())['frames'] == 1


def test_video_inference_and_dedup(tmp_path):
    path = tmp_path / 'clip.avi'
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 10, (64, 64))
    assert writer.isOpened()
    for i in range(3):
        writer.write(np.full((64, 64, 3), i*20, dtype=np.uint8))
    writer.release()
    run = run_inference(FakeDetector(), str(path), tmp_path / 'out', show=False)
    assert len((run / 'detections.jsonl').read_text().splitlines()) == 3
    assert len((run / 'events.jsonl').read_text().splitlines()) == 1
    cap = cv2.VideoCapture(str(run / 'annotated.mp4'))
    assert cap.read()[0]
    cap.release()


def test_invalid_source(tmp_path):
    with pytest.raises(FileNotFoundError):
        run_inference(FakeDetector(), str(tmp_path/'absent.jpg'))


def test_tracker_identity_expiry_and_category_change():
    tracker = ObjectTracker(max_age=1)
    detections = FakeDetector().predict(np.zeros((32, 32, 3)))['detections']
    first = tracker.update(detections)[0]
    identity = first['track_id']
    second = dict(first, category='UNKNOWN')
    tracker.update([second])
    assert second['track_id'] == identity and second['category_changed'] and not second['is_new']
    tracker.update([])
    third = dict(first)
    tracker.update([third])
    assert third['track_id'] != identity


@pytest.fixture
def raw_manifest(tmp_path):
    images, labels = tmp_path / 'raw/images', tmp_path / 'raw/labels'
    images.mkdir(parents=True)
    labels.mkdir()
    groups = {}
    for i in range(12):
        cv2.imwrite(str(images/f'{i}.png'), np.full((64, 64, 3), i*15, dtype=np.uint8))
        (labels/f'{i}.txt').write_text(''.join(f'{c} 0.5 0.5 0.5 0.5\n' for c in range(5)))
        groups[f'{i}.png'] = f'session-{i//2}'
    groups_path = dump_yaml(tmp_path / 'groups.yaml', groups)
    mapping = dump_yaml(tmp_path / 'mapping.yaml', {'mapping': {c: c for c in CATEGORIES}})
    return dump_yaml(tmp_path / 'sources.yaml', {'sources': [dict(name='fixture', format='yolo', images=str(images), labels=str(labels), names=list(CATEGORIES), mapping=str(mapping), groups=str(groups_path))]})


def test_prepare_and_validate_group_splits(tmp_path, raw_manifest):
    destination = tmp_path / 'prepared'
    report = prepare_dataset(raw_manifest, destination)
    assert report['valid'] and report['groups_checked']
    data = validate_dataset(destination/'data.yaml')
    assert sum(s['images'] for s in data['splits'].values()) == 12
    assert all(all(n > 0 for n in s['instances'].values()) for s in data['splits'].values())
    with pytest.raises(ValueError, match='already exists'):
        prepare_dataset(raw_manifest, destination)


@pytest.mark.parametrize('row', ['0 0.1 0.1 0.5 0.5', '5 0.5 0.5 0.2 0.2', '0 nan 0.5 0.2 0.2', '0 0.5 0.5 0 0.2', '0.5 0.5 0.5 0.2 0.2', '0 0.5 0.5 0.2'])
def test_invalid_yolo_boxes(tmp_path, row):
    path = tmp_path / 'label.txt'
    path.write_text(row)
    with pytest.raises(ValueError):
        parse_labels(path, 5)


def test_missing_empty_and_duplicate_labels(tmp_path):
    path = tmp_path/'label.txt'
    with pytest.raises(ValueError, match='Missing label'):
        parse_labels(path, 5)
    path.write_text('')
    assert parse_labels(path, 5) == []
    path.write_text('0 0.5 0.5 0.2 0.2\n'*2)
    with pytest.raises(ValueError, match='duplicate annotation'):
        parse_labels(path, 5)


def test_dataset_leakage_and_missing_label(tmp_path, raw_manifest):
    destination = tmp_path/'prepared'
    prepare_dataset(raw_manifest, destination)
    source = next((destination/'images/train').glob('*.png'))
    target = next((destination/'images/test').glob('*.png'))
    target.write_bytes(source.read_bytes())
    label = next((destination/'labels/val').glob('*.txt'))
    label.unlink()
    report = validate_dataset(destination/'data.yaml')
    assert not report['valid']
    assert any('Duplicate image' in e for e in report['errors'])
    assert any('Missing label' in e for e in report['errors'])


def test_duplicate_input_rejected(tmp_path, raw_manifest):
    images = tmp_path/'raw/images'
    (images/'1.png').write_bytes((images/'0.png').read_bytes())
    with pytest.raises(ValueError, match='Duplicate input'):
        prepare_dataset(raw_manifest, tmp_path/'prepared')


def test_unmapped_dataset_class_rejected(tmp_path, raw_manifest):
    dump_yaml(tmp_path/'mapping.yaml', {'mapping': {'PLASTIC': 'PLASTIC'}})
    with pytest.raises(ValueError, match='No explicit mapping'):
        prepare_dataset(raw_manifest, tmp_path/'prepared')


def test_duplicate_yaml_key(tmp_path):
    path = tmp_path/'config.yaml'
    path.write_text('model: {}\nmodel: {}\n')
    with pytest.raises(ValueError, match='Duplicate YAML key'):
        load_config(path)


@pytest.mark.parametrize('field,value', [('confidence_threshold', -1), ('confidence_threshold', 1.1), ('detection_floor', 0.8)])
def test_invalid_threshold_config(tmp_path, field, value):
    data = yaml.safe_load((ROOT/'config/config.yaml').read_text())
    data['inference'][field] = value
    config = dump_yaml(tmp_path/'config.yaml', data)
    with pytest.raises(ValueError):
        load_config(config)


def test_group_leakage_and_empty_coverage(tmp_path, raw_manifest):
    destination = tmp_path/'prepared'
    prepare_dataset(raw_manifest, destination)
    groups_path = destination/'manifest.yaml'
    manifest = yaml.safe_load(groups_path.read_text())
    train_image = next(p for p in manifest['groups'] if p.startswith('images/train/'))
    test_image = next(p for p in manifest['groups'] if p.startswith('images/test/'))
    manifest['groups'][test_image] = manifest['groups'][train_image]
    dump_yaml(groups_path, manifest)
    for label in (destination/'labels/val').glob('*.txt'):
        label.write_text('')
    report = validate_dataset(destination/'data.yaml')
    assert not report['valid']
    assert any('Capture group leaks' in e for e in report['errors'])
    assert any('missing categories' in e for e in report['errors'])
    assert report['splits']['val']['empty_annotations'] > 0


def test_unavailable_camera_releases_capture(monkeypatch):
    from src.camera import open_capture
    released = []
    capture = SimpleNamespace(isOpened=lambda: False, release=lambda: released.append(True))
    monkeypatch.setattr(cv2, 'VideoCapture', lambda source: capture)
    with pytest.raises(RuntimeError, match='Cannot open camera'):
        open_capture('0')
    assert released == [True]


def test_camera_disconnect_cleans_resources(tmp_path, monkeypatch):
    from src import inference
    released = []
    capture = SimpleNamespace(get=lambda prop: 30, read=lambda: (False, None), release=lambda: released.append(True))
    monkeypatch.setattr(inference, 'open_capture', lambda source: (capture, 'camera'))
    with pytest.raises(RuntimeError, match='disconnected'):
        run_inference(FakeDetector(), '0', tmp_path/'out', show=False)
    assert released == [True]
    summary = json.loads(next((tmp_path/'out').glob('*/summary.json')).read_text())
    assert summary['status'] == 'failed'


def test_merge_compatible_sources(tmp_path, raw_manifest):
    manifest = yaml.safe_load(raw_manifest.read_text())
    source = manifest['sources'][0]
    images, labels = tmp_path/'extra/images', tmp_path/'extra/labels'
    images.mkdir(parents=True)
    labels.mkdir()
    cv2.imwrite(str(images/'extra.png'), np.full((64, 64, 3), 251, dtype=np.uint8))
    (labels/'extra.txt').write_text('0 0.5 0.5 0.2 0.2\n')
    manifest['sources'].append(dict(name='extra', format='yolo', images=str(images), labels=str(labels),
                                    names=['PLASTIC'], mapping=source['mapping'], independent_images=True))
    dump_yaml(raw_manifest, manifest)
    report = prepare_dataset(raw_manifest, tmp_path/'prepared')
    assert report['valid']
    assert sum(s['images'] for s in report['splits'].values()) == 13
