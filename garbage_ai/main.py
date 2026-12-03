"""Command-line entry point for the standalone AI module."""
import argparse
import logging
import cv2

from src.camera import source_kind
from src.detector import GarbageDetector
from src.inference import run_inference
from src.utils import ROOT, load_config


def main():
    parser = argparse.ArgumentParser(description='Waste object detection (visual prediction, not verified material identification)')
    parser.add_argument('--source', default='0', help='Camera index, webcam, image, or recorded video path (default: 0)')
    parser.add_argument('--sort', action='store_true', help='Use this YOLO detector with supervised Arduino sorting')
    parser.add_argument('--port', help='Arduino serial port, e.g. COM3 (sorting only)')
    parser.add_argument('--execute', action='store_true', help='Enable real Arduino commands; requires --sort and (--port or --ros)')
    parser.add_argument('--ros', action='store_true', help='Publish detections to ROS 2 topic /detected_waste instead of direct serial')
    parser.add_argument('--topic', default='/detected_waste', help='ROS 2 topic name (default: /detected_waste)')
    parser.add_argument('--arm-conf', type=float, default=0.4, help='Extra confidence gate for arm commands; does not change YOLO display')
    parser.add_argument('--config', default=str(ROOT / 'config/config.yaml'))
    parser.add_argument('--weights', help='Existing local fine-tuned weights')
    parser.add_argument('--conf', type=float, help='Override all category thresholds with one confidence value')
    parser.add_argument('--device', help='auto, cpu, or CUDA device index')
    parser.add_argument('--imgsz', type=int)
    parser.add_argument('--output', default=str(ROOT / 'outputs/predict'))
    parser.add_argument('--show', action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument('--track', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--max-frames', type=int)
    parser.add_argument('--show-unknown', action='store_true', help='Display uncertain model guesses for debugging (JSON always retains them)')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    try:
        if (args.execute or args.port) and not args.sort:
            raise ValueError('--execute/--port require --sort')
        if args.sort:
            if not args.source.isdigit():
                raise ValueError('Sorting requires a live camera index, e.g. --source 0')
            if args.show is False:
                raise ValueError('Sorting requires the camera window for N/C confirmation')
            if args.execute and not (args.port or args.ros):
                raise ValueError('--execute requires --port COMx or --ros')
            if not 0 < args.arm_conf <= 1:
                raise ValueError('--arm-conf must be in (0, 1]')
        source_kind(args.source)
        cfg = load_config(args.config)
        confidence = cfg['inference']['confidence_threshold'] if args.conf is None else args.conf
        category_thresholds = cfg['inference'].get('category_thresholds', {}) if args.conf is None else {}
        detector = GarbageDetector(args.weights or cfg['model']['path'], cfg['class_mapping'],
                                   confidence_threshold=confidence,
                                   detection_floor=min(cfg['inference']['detection_floor'], confidence),
                                   device=args.device or cfg['inference']['device'],
                                   img_size=cfg['model']['img_size'] if args.imgsz is None else args.imgsz,
                                   category_thresholds=category_thresholds)
        logging.info('Class acceptance threshold: %s; category overrides: %s', confidence, category_thresholds)
        if args.sort:
            from scripts.yolo_sort import main as sorting_main
            options = ['--source', args.source, '--conf', str(args.arm_conf)]
            if args.execute:
                options += ['--execute']
                if args.port:
                    options += ['--port', args.port]
            if args.ros:
                options += ['--ros', '--topic', args.topic]
            if args.show_unknown:
                options += ['--show-unknown']
            sorting_main(options, detector=detector)
            return 0
        run = run_inference(detector, args.source, args.output, args.show, args.max_frames, args.track,
                            show_unknown=args.show_unknown)
        print(f'Results saved to {run}')
        return 0
    except KeyboardInterrupt:
        print('Inference stopped; completed output frames are saved.')
        return 130
    except (ValueError, OSError, RuntimeError, cv2.error) as exc:
        parser.exit(2, f'Inference error: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
