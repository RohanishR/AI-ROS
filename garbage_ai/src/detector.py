"""Model adapter: no cameras, UI, ROS, or physical position estimation."""
import time
from pathlib import Path

import numpy as np

from .classifier import WasteClassifier
from .utils import bbox_xyxy, device_name, integer, number


class GarbageDetector:
    def __init__(self, weights, mapping_path, confidence_threshold=0.6,
                 detection_floor=0.05, device='auto', img_size=640, category_thresholds=None):
        weights = Path(weights)
        if not weights.is_file():
            raise FileNotFoundError(f'Model weights missing: {weights}. Train first or supply --weights /path/to/best.pt')
        self.classifier = WasteClassifier(mapping_path, confidence_threshold, category_thresholds)
        lowest_threshold = min([confidence_threshold, *self.classifier.category_thresholds.values()])
        self.floor = number(detection_floor, 'detection_floor', 0, lowest_threshold)
        self.img_size = integer(img_size, 'img_size', 32)
        self.device = device_name(device)
        self.metadata = dict(weights=str(weights.resolve()), mapping=str(Path(mapping_path).resolve()),
                             confidence_threshold=confidence_threshold, detection_floor=self.floor,
                             device=self.device, img_size=self.img_size)
        self.metadata['category_thresholds'] = self.classifier.category_thresholds
        from ultralytics import YOLO
        try:
            self.model = YOLO(str(weights), task='detect')
        except Exception as exc:
            raise RuntimeError(f'Cannot load model {weights}: {exc}. Use a valid trusted YOLOv8 detection checkpoint.') from exc
        if self.model.task != 'detect':
            raise ValueError('Weights must be an object detection model')

    def predict(self, image, timestamp=None):
        """Accept uint8 BGR HxWx3; return a JSON-serializable frame result.

        timestamp is Unix seconds (capture time if supplied). Coordinates are
        image pixels, xyxy. A category is a visual prediction, not material proof.
        This instance should be used by one inference worker at a time.
        """
        if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3 or min(image.shape[:2]) == 0:
            raise ValueError('Expected a nonempty uint8 BGR image with shape HxWx3')
        timestamp = time.time() if timestamp is None else number(timestamp, 'timestamp', 0)
        start = time.perf_counter()
        results = self.model.predict(image, conf=self.floor, imgsz=self.img_size, device=self.device, verbose=False)
        elapsed = (time.perf_counter() - start) * 1000
        detections = []
        for result in results:
            for box in result.boxes:
                name = result.names[int(box.cls.item())]
                confidence = float(box.conf.item())
                detections.append(dict(class_name=name, category=self.classifier.classify(name, confidence),
                                       confidence=confidence, bbox=bbox_xyxy(box.xyxy[0].tolist()), timestamp=float(timestamp)))
        return dict(timestamp=float(timestamp), image_width=int(image.shape[1]), image_height=int(image.shape[0]),
                    inference_time_ms=elapsed, detections=detections)
