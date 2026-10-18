import cv2
import numpy as np
import pytest

from src.calibration import match_predictions, scores
from src.classifier import WasteClassifier
from src.utils import ROOT, load_config
from src.visualization import annotate


def test_thresholds_are_category_specific_and_unknown_stays_unknown():
    classifier = WasteClassifier(ROOT/'config/class_mapping.yaml', 0.6, {'PLASTIC': 0.3})
    assert classifier.classify('plastic', 0.3) == 'PLASTIC'
    assert classifier.classify('plastic', 0.299) == 'UNKNOWN'
    assert classifier.classify('paper', 0.3) == 'UNKNOWN'
    assert classifier.classify('metal', 0.6) == 'METAL'
    assert classifier.classify('glass', 0.6) == 'GLASS'
    assert classifier.classify('organic', 0.6) == 'ORGANIC'
    assert classifier.classify('bottle', 1) == 'UNKNOWN'


@pytest.mark.parametrize('overrides', [{'plastic': 0.3}, {'PLASTIC': -1}, {'PLASTIC': float('nan')}, ['PLASTIC']])
def test_invalid_category_thresholds(overrides):
    with pytest.raises(ValueError):
        WasteClassifier(ROOT/'config/class_mapping.yaml', category_thresholds=overrides)


def test_explicit_global_threshold_can_disable_category_overrides():
    cfg = load_config()
    classifier = WasteClassifier(cfg['class_mapping'], 0.8, {})
    assert classifier.classify('plastic', 0.7) == 'UNKNOWN'


def test_matching_is_one_to_one_and_class_aware():
    target = [dict(class_name='PLASTIC', bbox=[0, 0, 10, 10])]
    predictions = [dict(class_name='PLASTIC', confidence=0.9, bbox=[0, 0, 10, 10]),
                   dict(class_name='PLASTIC', confidence=0.8, bbox=[0, 0, 10, 10]),
                   dict(class_name='PAPER', confidence=0.95, bbox=[0, 0, 10, 10]),
                   dict(class_name='METAL', confidence=0.1, bbox=[0, 0, 10, 10])]
    tp, fp = match_predictions(predictions, target, threshold=0.3)
    assert tp == {'PLASTIC': 1}
    assert fp == {'PLASTIC': 1, 'PAPER': 1}
    assert scores(0, 0, 0)['f1'] == 0


def test_unknown_guesses_are_hidden_unless_requested(monkeypatch):
    labels = []
    monkeypatch.setattr(cv2, 'putText', lambda image, text, *args: labels.append(text))
    result = dict(inference_time_ms=1, detections=[
        dict(category='UNKNOWN', class_name='PAPER', confidence=0.1, bbox=[1, 30, 10, 40]),
        dict(category='PLASTIC', class_name='PLASTIC', confidence=0.5, bbox=[20, 30, 40, 50])])
    image = np.zeros((100, 300, 3), dtype=np.uint8)
    annotate(image, result)
    assert any('PLASTIC' in label for label in labels)
    assert not any('PAPER' in label for label in labels)
    assert any('accepted 1 | uncertain 1' in label for label in labels)
    labels.clear()
    annotate(image, result, show_unknown=True)
    assert any('UNCERTAIN (guess: PAPER' in label for label in labels)
