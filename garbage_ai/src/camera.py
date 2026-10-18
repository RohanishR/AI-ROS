from pathlib import Path

import cv2

from .dataset_validator import EXTENSIONS


def source_kind(source):
    if str(source).lower() == 'webcam' or str(source).isdigit():
        return 'camera'
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f'Input file does not exist: {source}')
    return 'image' if path.suffix.lower() in EXTENSIONS else 'video'


def open_capture(source):
    kind = source_kind(source)
    value = (0 if str(source).lower() == 'webcam' else int(source)) if kind == 'camera' else str(source)
    capture = cv2.VideoCapture(value)
    if not capture.isOpened():
        capture.release()
        raise RuntimeError(f'Cannot open {kind} {source!r}. Check camera permissions/index or file codec.')
    return capture, kind
