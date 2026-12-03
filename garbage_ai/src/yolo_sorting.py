"""Category-only bridge for the user's existing 9600-baud Arduino sketch."""
import time

COMMANDS = {'METAL': 'metal', 'PLASTIC': 'plastic', 'PAPER': 'paper', 'GLASS': 'glass'}


class PickupTrigger:
    """One automatic/manual trigger, then require a clear scene before rearming."""
    def __init__(self):
        self.wait_clear = False
        self.clear_since = None

    def observe_clear(self, detections, now):
        if not self.wait_clear:
            return
        if any(d.get('confidence', 0) >= 0.25 for d in detections):
            self.clear_since = None
        elif self.clear_since is None:
            self.clear_since = now
        elif now - self.clear_since >= 1:
            self.wait_clear = False
            self.clear_since = None

    def fire(self, candidate, since, now, manual=False):
        if self.wait_clear or not candidate or since is None:
            return False
        if not manual and now - since < 3:
            return False
        self.wait_clear = True
        self.clear_since = None
        return True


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


class RosArm:
    """Publishes detected waste category to ROS 2 topic /detected_waste."""

    def __init__(self, topic='/detected_waste', cooldown=5.0):
        try:
            import rclpy
            from std_msgs.msg import String
        except ImportError as exc:
            raise RuntimeError(
                'ROS 2 (rclpy/std_msgs) is not available. '
                'Make sure ROS 2 is sourced (e.g. source /opt/ros/jazzy/setup.bash).'
            ) from exc

        if not rclpy.ok():
            rclpy.init()

        self.rclpy = rclpy
        self.String = String
        self.node = rclpy.create_node('waste_detection_publisher')
        self.publisher = self.node.create_publisher(String, topic, 10)
        self.topic = topic
        self.cooldown = cooldown
        self.busy = False
        self.cycle_finished = False
        self.sent_at = 0.0

        # Subscribe to arm status if available
        self.status_sub = self.node.create_subscription(
            String,
            '/arm_status',
            self._status_callback,
            10
        )
        self.node.get_logger().info(f'ROS 2 publisher node ready on {topic}')

    def _status_callback(self, msg):
        status = msg.data.strip().upper()
        if status in ('IDLE', 'SORT_COMPLETE', 'READY'):
            self.cycle_finished = True

    def send(self, category):
        if category not in COMMANDS:
            raise ValueError(f'Unsupported category: {category}')
        command_str = COMMANDS[category].lower()
        msg = self.String()
        msg.data = command_str
        self.publisher.publish(msg)
        self.rclpy.spin_once(self.node, timeout_sec=0.01)
        self.busy = True
        self.cycle_finished = False
        self.sent_at = time.monotonic()
        self.node.get_logger().info(f'Published waste category: {command_str}')

    def poll(self):
        if not self.busy:
            return False
        self.rclpy.spin_once(self.node, timeout_sec=0.001)
        if self.cycle_finished or (time.monotonic() - self.sent_at >= self.cooldown):
            self.busy = False
            self.cycle_finished = False
            return True
        return False

    def close(self):
        try:
            if hasattr(self, 'node') and self.node:
                self.node.destroy_node()
            if hasattr(self, 'rclpy') and self.rclpy.ok():
                self.rclpy.shutdown()
        except Exception:
            pass

