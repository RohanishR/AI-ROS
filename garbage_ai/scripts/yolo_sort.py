"""YOLO -> existing Arduino sketch. Dry run unless --execute is supplied."""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.utils import ROOT, load_config
from src.yolo_sorting import LegacyArm, StableCategory


def main(argv=None, detector=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=int, default=0, help='Webcam index')
    parser.add_argument('--device', default='auto')
    parser.add_argument('--config', type=Path, default=ROOT / 'config/config.yaml')
    parser.add_argument('--conf', type=float, default=0.4)
    parser.add_argument('--port')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--show-unknown', action='store_true')
    args = parser.parse_args(argv)
    transport = capture = None
    try:
        stability = StableCategory(args.conf)
        if args.execute and not args.port:
            raise ValueError('--execute requires --port COMx')
        import cv2
        from src.detector import GarbageDetector
        from src.visualization import annotate
        if detector is None:
            cfg = load_config(args.config)
            detector = GarbageDetector(cfg['model']['path'], cfg['class_mapping'],
                                   confidence_threshold=args.conf,
                                   detection_floor=min(0.25, args.conf), device=args.device,
                                   img_size=cfg['model']['img_size'])
        arm = None
        if args.execute:
            import serial
            print('Use your working lowercase-command sketch at 9600 baud, NOT garbage_arm.ino.')
            print('Opening USB can reset Uno. Support the arm. Verify its actual starting pose matches')
            print('your sketch current[] = [90,120,90,10,100,30]. Keep the sweep clear.')
            print('The old sketch cannot process STOP during motion. Have a physical cutoff ready.')
            transport = serial.Serial(args.port, 9600, timeout=0.2, write_timeout=1)
            # Help is read-only, and checks against the incompatible newer firmware.
            time.sleep(2)
            transport.reset_input_buffer()
            transport.write(b'help\n')
            deadline, reply = time.monotonic() + 5, b''
            while time.monotonic() < deadline:
                reply += transport.readline()
                if b'Robotic arm sorting controller' in reply:
                    break
            else:
                raise RuntimeError('Expected working sketch at 9600 baud; no motion sent')
            transport.timeout = 0
            arm = LegacyArm(transport)
        capture = cv2.VideoCapture(args.source)
        if not capture.isOpened():
            raise RuntimeError(f'Cannot open camera {args.source}')
        state = 'OBSERVING'
        print('Camera window: C = confirm stable category and pick from center; Q = quit. No READY/N required.')
        print('DRY RUN: no serial motion.' if not arm else 'LIVE: C can start a full arm cycle.')
        while True:
            ok, frame = capture.read()
            if not ok:
                raise RuntimeError('Camera stopped delivering frames')
            candidate = None
            if state == 'BUSY':
                if arm.poll():
                    print('Arduino reports cycle complete. Replace object; press C again when its category is stable.')
                    stability.reset()
                    state = 'OBSERVING'
            else:
                result = detector.predict(frame)
                if state == 'OBSERVING':
                    candidate = stability.update(result['detections'])
                frame = annotate(frame, result, show_unknown=args.show_unknown)
            status = (stability.reason if state == 'OBSERVING' else
                      'Arm cycle running - wait' if state == 'BUSY' else
                      'Click this window; C confirms a stable category')
            message = f'{state} | {status}'
            cv2.putText(frame, message, (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
            cv2.imshow('YOLO fixed pickup - LIVE' if arm else 'YOLO fixed pickup - DRY RUN', frame)
            key = cv2.waitKey(1) & 0xff
            if key in (ord('C'), ord('Q')):
                key += 32
            if key in (ord('q'), 27):
                break
            if key == ord('c') and candidate and state == 'OBSERVING':
                print(f'Operator confirmed {candidate}; object must be at calibrated pickup center.')
                if arm:
                    arm.send(candidate)
                    print(f'SENT to Arduino: {candidate.lower()} (waiting for SORT CYCLE START)')
                    state = 'BUSY'
                else:
                    print(f'DRY RUN: would send {candidate.lower()} (no arm connected).')
                    state = 'OBSERVING'
                stability.reset()
            elif key == ord('c'):
                print('No command sent: ' + (stability.reason if state == 'OBSERVING' else
                                           'arm busy'))
    except (ValueError, OSError, RuntimeError, ImportError, TimeoutError) as exc:
        parser.exit(2, f'Sorting error: {exc}\n')
    except (KeyboardInterrupt, EOFError):
        print('\nStopped Python.')
    finally:
        if transport is not None:
            print('Closing serial DOES NOT stop an Arduino cycle already running. Use physical cutoff if needed.')
            transport.close()
        if capture is not None:
            capture.release()
        if 'cv2' in locals():
            cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
