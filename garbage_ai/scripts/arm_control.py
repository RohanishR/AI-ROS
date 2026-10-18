"""Preview by default. --execute opens a serial port only after confirmation."""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.arm import ArmLink, motion_plan
from src.utils import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--category', required=True)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/arm.yaml')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--port', help='e.g. COM3 or /dev/ttyACM0')
    args = parser.parse_args()
    try:
        plan = motion_plan(args.config, args.category)
        print('ARM MOTION TEST ONLY: no gripping, release, or camera-triggered motion.')
        for label, command, pose in plan:
            print(f'{label}: {command}; S0..S4 = {pose}')
        if not args.execute:
            print('DRY RUN: serial port was not opened; nothing moved.')
            return
        if not args.port:
            raise ValueError('--execute requires --port')
        import serial
        print('Opening USB may reset the Uno and disable PWM. Support the unloaded arm.')
        if input('Type SUPPORTED to open the port: ').strip() != 'SUPPORTED':
            return
        with serial.Serial(args.port, 115200, timeout=0.2, write_timeout=1) as transport:
            time.sleep(2)
            transport.reset_input_buffer()
            link = ArmLink(transport)
            try:
                link.command('HELLO')
                print('Confirm calibrated firmware, clear workspace, unloaded arm physically at home.')
                print('Home = [90, 90, 180, 20, 100]. Channel 5 must be disconnected/secured.')
                if input('Type HOME to enable channels 0–4: ').strip() != 'HOME':
                    return
                link.command('INIT_HOME')
                for label, command, _ in plan:
                    if input(f'{label}: Enter to move, anything else to stop: ').strip():
                        break
                    link.command(command)
            finally:
                link.stop()
                print('STOP sent: holds last commanded pose; does NOT remove servo power.')
    except (ValueError, OSError, RuntimeError, TimeoutError, ImportError) as exc:
        parser.exit(2, f'Arm error: {exc}\n')
    except (KeyboardInterrupt, EOFError):
        parser.exit(130, '\nInterrupted. Inspect/support arm before restarting.\n')


if __name__ == '__main__':
    main()
