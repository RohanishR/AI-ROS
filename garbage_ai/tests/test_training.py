import json
import sys
from types import SimpleNamespace

import pytest

from src import training


def stub_preflight(monkeypatch):
    monkeypatch.setattr(training, 'device_name', lambda device: 'cpu')
    monkeypatch.setattr(training, 'checked_data', lambda data, run: run/'data.yaml')


def test_training_passes_options_and_saves_best(tmp_path, monkeypatch):
    stub_preflight(monkeypatch)
    calls = {}
    class Model:
        def __init__(self, weights):
            calls['weights'] = weights
        def train(self, **kwargs):
            calls.update(kwargs)
            best = tmp_path/'runs'/kwargs['name']/'weights/best.pt'
            best.parent.mkdir()
            best.write_bytes(b'test checkpoint, not a real model')
    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    export = tmp_path/'best.pt'
    export.write_bytes(b'previous checkpoint')
    run = training.train_model('data.yaml', epochs=2, batch=1, device='cpu', lr0=0.002, project=tmp_path/'runs', export=export)
    assert calls['weights'] == 'yolov8n.pt' and calls['optimizer'] == 'AdamW'
    assert calls['lr0'] == 0.002 and calls['batch'] == 1 and calls['epochs'] == 2
    assert export.read_bytes() == b'test checkpoint, not a real model'
    assert (run/'previous_export.pt').read_bytes() == b'previous checkpoint'
    assert json.loads((run/'status.json').read_text())['status'] == 'completed'
    assert (run/'run_config.json').is_file()


def test_oom_has_actionable_error_and_failure_record(tmp_path, monkeypatch):
    stub_preflight(monkeypatch)
    class Model:
        def __init__(self, weights):
            pass
        def train(self, **kwargs):
            raise RuntimeError('CUDA out of memory')
    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    with pytest.raises(RuntimeError, match='Reduce --batch'):
        training.train_model('data.yaml', project=tmp_path, export=tmp_path/'best.pt')
    status = json.loads(next(tmp_path.glob('train_*/status.json')).read_text())
    assert status['status'] == 'failed'
    assert not (tmp_path/'best.pt').exists()


def test_eval_per_class_metrics(tmp_path, monkeypatch):
    stub_preflight(monkeypatch)
    weights = tmp_path/'best.pt'
    weights.write_bytes(b'test only')
    class Model:
        def __init__(self, weights):
            self.names = dict(enumerate(training.CATEGORIES))
        def val(self, **kwargs):
            assert kwargs['split'] == 'test' and kwargs['conf'] == 0.001
            return SimpleNamespace(box=SimpleNamespace(ap_class_index=[0,1,2,3,4], mp=0.7, mr=0.6, map50=0.5, map=0.4,
                                                       class_result=lambda i: (0.7, 0.6, 0.5, 0.4)))
    monkeypatch.setitem(sys.modules, 'ultralytics', SimpleNamespace(YOLO=Model))
    run, report = training.evaluate_model(weights, 'data.yaml', project=tmp_path/'eval')
    assert len(report['per_class']) == 5
    assert report['mAP50_95'] == 0.4
    assert (run/'per_class_ap.png').is_file()
    assert json.loads((run/'metrics.json').read_text()) == report
