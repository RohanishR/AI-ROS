"""Category-only bridge for the user's existing 9600-baud Arduino sketch."""
import time

COMMANDS = {'METAL': 'metal', 'PLASTIC': 'plastic', 'PAPER': 'paper', 'GLASS': 'glass'}


class StableCategory:
    def __init__(self, threshold=0.7, frames=10, seconds=1.5):
        if not 0 < threshold <= 1 or frames < 1 or seconds < 0:
            raise ValueError('Invalid stability settings')
        self.threshold, self.frames, self.seconds = threshold, frames, seconds
        self.reset()

    def reset(self):
        self.category, self.count, self.since = None, 0, None
        self.reason = 'Waiting for one clear object'

    def update(self, detections, now=None):
        now = time.monotonic() if now is None else now
        # main.py retains proposals down to 0.05 for logging. Those hidden weak
        # guesses must not masquerade as additional objects in the sorting gate.
        detections = [d for d in detections if d.get('confidence', 0) >= min(0.25, self.threshold)]
        # Still reject multiple credible proposals, including UNKNOWN.
        if len(detections) != 1:
            self.reset()
            self.reason = ('No clear object (proposal confidence below 25%)' if not detections
                           else f'{len(detections)} proposals: show only one object')
            return None
        det = detections[0]
        category = det.get('category')
        if category not in COMMANDS or not det.get('confidence', 0) >= self.threshold:
            self.reset()
            self.reason = (f'{category}: unsupported/uncertain category' if category not in COMMANDS
                           else f'{category} {det["confidence"]:.0%}: needs {self.threshold:.0%} for arm')
            return None
        if category != self.category:
            self.category, self.count, self.since = category, 0, now
        self.count += 1
        ready = self.count >= self.frames and now - self.since >= self.seconds
        self.reason = (f'{category}: READY - press C to pick' if ready else
                       f'{category}: stable {self.count}/{self.frames} frames, {now-self.since:.1f}/{self.seconds:.1f}s')
        return category if ready else None


class LegacyArm:
    """Never retries commands. Completion is firmware-reported, not physical feedback."""
    def __init__(self, serial, timeout=180):
        self.serial, self.timeout = serial, timeout
        self.busy = False
        self.started = False
        self.buffer = b''

    def send(self, category):
        if self.busy:
            raise RuntimeError('Arm is busy')
        if category not in COMMANDS:
            raise ValueError('Unsupported category: no motion sent')
        self.serial.reset_input_buffer()
        self.buffer = b''
        self.serial.write((COMMANDS[category] + '\n').encode('ascii'))
        self.busy, self.started, self.sent_at = True, False, time.monotonic()

    def poll(self):
        if not self.busy:
            return False
        self.buffer += self.serial.read(min(self.serial.in_waiting, 4096))
        while b'\n' in self.buffer:
            raw, self.buffer = self.buffer.split(b'\n', 1)
            line = raw.decode('ascii', errors='replace').strip()
            if line:
                print(f'Arduino: {line}')
            if 'SORT CYCLE START' in line:
                self.started = True
            if 'controller ready' in line or 'Unknown command' in line:
                raise RuntimeError('Arduino reset or protocol mismatch during motion; inspect arm')
            if 'SORT CYCLE COMPLETE' in line and self.started:
                self.busy = False
                return True
        if len(self.buffer) > 8192:
            raise RuntimeError('Invalid serial response')
        if not self.started and time.monotonic() - self.sent_at > 5:
            raise TimeoutError('No SORT CYCLE START from Arduino within 5 seconds. No retry; inspect arm/firmware')
        if time.monotonic() - self.sent_at > self.timeout:
            raise TimeoutError('Arm completion missing. No retry; inspect hardware before restarting')
        return False
