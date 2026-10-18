"""No-download smoke test; optional real pretrained inference, never training."""
import argparse
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np

from src.classifier import WasteClassifier
from src.detector import GarbageDetector
from src.inference import run_inference
from src.utils import ROOT, load_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--weights', help='Optional existing pretrained or fine-tuned local model')
    parser.add_argument('--device', default='cpu')
    args = parser.parse_args()
    cfg = load_config()
    classifier = WasteClassifier(cfg['class_mapping'])
    assert classifier.classify('plastic', 0.9) == 'PLASTIC'
    assert classifier.classify('bottle', 0.99) == 'UNKNOWN'
    if not args.weights:
        print('Configuration and classification smoke test passed. No model loaded; no training performed.')
        return 0
    detector = GarbageDetector(args.weights, cfg['class_mapping'], device=args.device, img_size=320)
    with tempfile.TemporaryDirectory(prefix='garbage-ai-smoke-') as temp:
        image = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.rectangle(image, (60, 60), (130, 180), (20, 180, 220), -1)
        path = Path(temp)/'synthetic.png'
        cv2.imwrite(str(path), image)
        run = run_inference(detector, str(path), ROOT/'outputs/smoke', show=False)
        assert (run/'result.json').is_file()
        video = Path(temp)/'synthetic.avi'
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'MJPG'), 10, (320, 240))
        if not writer.isOpened():
            raise RuntimeError('Smoke video writer unavailable')
        for _ in range(3):
            writer.write(image)
        writer.release()
        video_run = run_inference(detector, str(video), ROOT/'outputs/smoke', show=False)
        assert json.loads((video_run/'summary.json').read_text())['frames'] == 3
        print(f'Real model image/video smoke passed: {run}, {video_run}')
        print('Synthetic inputs only. This tests execution, not accuracy. No waste training performed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
