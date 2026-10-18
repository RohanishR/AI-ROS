"""Supervised fixed-station motion only; no gripper, IK or automatic sorting."""
import time

from .utils import read_yaml, number


def motion_plan(config, category):
    category = category.strip().upper()
    cfg = read_yaml(config)
    if category not in ('METAL', 'PLASTIC', 'GLASS', 'PAPER', 'ORGANIC'):
        raise ValueError('UNKNOWN/unrecognized categories cannot move the arm')
    target = cfg.get('bins', {}).get(category)
    if target is None:
        raise ValueError(f'{category} position is not confirmed; motion disabled')
    number(target, 'bin angle', 0, 180)
    # Firmware deliberately accepts only these verified-by-user arm poses.
    if cfg.get('home') != [90, 90, 180, 20, 100] or cfg.get('clearance') != [90, 150, 180, 20, 100]:
        raise ValueError('Pose changes require matching firmware calibration review')
    if isinstance(target, bool) or not isinstance(target, int):
        raise ValueError('Bin angle must be an integer')
    return [
        ('Lift at pickup', 'LIFT', [90, 150, 180, 20, 100]),
        ('Rotate while raised', f'ROTATE {target}', [target, 150, 180, 20, 100]),
        ('Lower at bin (NO gripper release)', 'LOWER', [target, 90, 180, 20, 100]),
        ('Lift before returning', 'LIFT', [target, 150, 180, 20, 100]),
        ('Rotate back while raised', 'ROTATE 90', [90, 150, 180, 20, 100]),
        ('Return to pickup pose', 'LOWER', [90, 90, 180, 20, 100]),
    ]


class ArmLink:
    """Line-based request/reply; no retries of movement commands.

    A DONE reply means the commanded interpolation ended, NOT measured arrival.
    Transport is a pyserial Serial object (or fake for tests).
    """
    def __init__(self, transport):
        self.transport = transport

    def command(self, command, timeout=15):
        if '\n' in command or '\r' in command:
            raise ValueError('Commands must be a single line')
        self.transport.write((command + '\n').encode('ascii'))
        deadline = time.monotonic() + timeout
        heartbeat = time.monotonic()
        while time.monotonic() < deadline:
            if time.monotonic() - heartbeat >= 0.5:
                self.transport.write(b'PING\n')
                heartbeat = time.monotonic()
            reply = self.transport.readline().decode('ascii', errors='replace').strip()
            if reply == f'DONE {command}':
                return
            if reply.startswith('ERR'):
                raise RuntimeError(reply)
        raise TimeoutError(f'No completion for {command}; do not retry before inspection')

    def stop(self):
        # Best effort; firmware independently stops interpolation on watchdog expiry.
        self.transport.write(b'STOP\n')
