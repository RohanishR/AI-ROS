import sys

import main
import scripts.yolo_sort as sorting


def test_sort_reuses_main_detector(monkeypatch):
    sentinel = object()
    recorded = {}

    def detector(*args, **kwargs):
        recorded['detector_config'] = kwargs
        return sentinel

    def run(argv, detector):
        recorded['argv'] = argv
        assert detector is sentinel

    monkeypatch.setattr(main, 'GarbageDetector', detector)
    monkeypatch.setattr(sorting, 'main', run)
    monkeypatch.setattr(sys, 'argv', ['main.py', '--sort'])
    assert main.main() == 0
    assert recorded['argv'] == ['--source', '0', '--conf', '0.4']
    assert recorded['detector_config']['category_thresholds'] == {'PLASTIC': 0.3}


def test_plain_main_defaults_to_camera_without_arm(monkeypatch):
    monkeypatch.setattr(main, 'GarbageDetector', lambda *a, **kw: object())
    calls = []
    monkeypatch.setattr(main, 'run_inference', lambda detector, source, *a, **kw: calls.append(source))
    monkeypatch.setattr(sys, 'argv', ['main.py'])
    assert main.main() == 0
    assert calls == ['0']


def test_c_only_flow_without_terminal_prompt(monkeypatch, capsys):
    import cv2
    import numpy as np
    from src.yolo_sorting import StableCategory
    from src import visualization

    class Camera:
        def isOpened(self): return True
        def read(self): return True, np.zeros((80, 120, 3), dtype=np.uint8)
        def release(self): pass

    class Detector:
        def predict(self, frame):
            return {'detections': [{'category': 'PLASTIC', 'confidence': 0.48}]}

    keys = iter([ord('C'), -1, ord('c'), ord('q')])
    monkeypatch.setattr(sorting, 'StableCategory', lambda threshold: StableCategory(threshold, frames=1, seconds=0))
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *a: Camera())
    monkeypatch.setattr(cv2, 'imshow', lambda *a: None)
    monkeypatch.setattr(cv2, 'waitKey', lambda *a: next(keys))
    monkeypatch.setattr(cv2, 'destroyAllWindows', lambda: None)
    monkeypatch.setattr(visualization, 'annotate', lambda frame, *a, **kw: frame)
    monkeypatch.setattr('builtins.input', lambda *a: (_ for _ in ()).throw(AssertionError('Unexpected prompt')))
    sorting.main([], detector=Detector())
    # The same object cannot retrigger until the pickup view has cleared.
    assert capsys.readouterr().out.count('DRY RUN: would send plastic') == 1
