import json
import logging
import math
import time
from pathlib import Path

import cv2

from .camera import open_capture, source_kind
from .tracking import ObjectTracker
from .training import new_run
from .utils import ROOT, write_json
from .visualization import annotate

LOGGER = logging.getLogger(__name__)


def run_inference(detector, source, output=ROOT / 'outputs/predict', show=None, max_frames=None, track=True, show_unknown=False):
    kind = source_kind(source)
    show = kind == 'camera' if show is None else show
    if max_frames is not None and max_frames < 1:
        raise ValueError('max_frames must be positive')
    run = new_run(output, 'predict')
    capture = writer = None
    tracker = ObjectTracker() if track and kind != 'image' else None
    count, start = 0, time.perf_counter()
    write_json(run / 'run_config.json', dict(source=str(source), kind=kind, show=show, show_unknown=show_unknown,
                                            tracking=bool(tracker), model=getattr(detector, 'metadata', {})))
    try:
        with (run / 'detections.jsonl').open('w', encoding='utf-8') as results_file, (run / 'events.jsonl').open('w', encoding='utf-8') as events_file:
            if kind == 'image':
                frame = cv2.imread(str(source))
                if frame is None:
                    raise ValueError(f'Cannot decode image: {source}')
                result = detector.predict(frame)
                result.update(frame_index=0, fps=1/max(time.perf_counter()-start, 1e-9))
                if not cv2.imwrite(str(run / 'annotated.jpg'), annotate(frame, result, show_unknown)):
                    raise OSError('Failed to save annotated image')
                results_file.write(json.dumps(result, allow_nan=False)+'\n')
                write_json(run / 'result.json', result)
                for det in result['detections']:
                    events_file.write(json.dumps(det, allow_nan=False)+'\n')
                count = 1
                if show:
                    cv2.imshow('Garbage AI - any key to close', annotate(frame, result, show_unknown))
                    cv2.waitKey(0)
            else:
                capture, _ = open_capture(source)
                fps_in = capture.get(cv2.CAP_PROP_FPS)
                if not math.isfinite(fps_in) or fps_in <= 0:
                    fps_in = 30.0
                total_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
                while max_frames is None or count < max_frames:
                    tick = time.perf_counter()
                    ok, frame = capture.read()
                    if not ok:
                        if count == 0 or kind == 'camera':
                            raise RuntimeError('Camera disconnected or source contains no decodable frames')
                        if total_frames > 0 and count < total_frames-1:
                            raise RuntimeError(f'Video decoding stopped early at frame {count}/{int(total_frames)}')
                        break
                    result = detector.predict(frame)
                    result.update(frame_index=count, source_time_seconds=count/fps_in if kind == 'video' else None)
                    if tracker:
                        tracker.update(result['detections'])
                    result['fps'] = 1/max(time.perf_counter()-tick, 1e-9)
                    if writer is None:
                        writer = cv2.VideoWriter(str(run / 'annotated.mp4'), cv2.VideoWriter_fourcc(*'mp4v'), fps_in, (frame.shape[1], frame.shape[0]))
                        if not writer.isOpened():
                            raise RuntimeError('Cannot open MP4 output writer; check OpenCV codec support and output permissions')
                    annotated = annotate(frame, result, show_unknown)
                    writer.write(annotated)
                    results_file.write(json.dumps(result, allow_nan=False)+'\n')
                    for det in result['detections']:
                        if not tracker or det['is_new'] or det['category_changed']:
                            events_file.write(json.dumps(dict(frame_index=count, **det), allow_nan=False)+'\n')
                    count += 1
                    if show:
                        cv2.imshow('Garbage AI - q or Esc to stop', annotated)
                        if cv2.waitKey(1) & 0xFF in (ord('q'), 27):
                            break
        write_json(run / 'summary.json', dict(status='completed', frames=count, elapsed_seconds=time.perf_counter()-start))
    except BaseException as exc:
        write_json(run / 'summary.json', dict(status='interrupted' if isinstance(exc, KeyboardInterrupt) else 'failed', frames=count, error=str(exc)))
        raise
    finally:
        if capture is not None:
            capture.release()
        if writer is not None:
            writer.release()
        if show:
            cv2.destroyAllWindows()
    LOGGER.info('Processed %d frames; results: %s', count, run)
    return run
