import pytest
from src.yolo_sorting import StableCategory, LegacyArm


def detection(category='METAL', confidence=0.9):
    return {'category': category, 'confidence': confidence}


def test_stability_requires_frames_and_time():
    gate = StableCategory(frames=2, seconds=1)
    assert gate.update([detection()], now=0) is None
    assert gate.update([detection()], now=0.1) is None
    assert gate.update([detection()], now=1) == 'METAL'
    assert gate.update([detection('PAPER')], now=2) is None


@pytest.mark.parametrize('objects', [[], [detection('UNKNOWN')], [detection('ORGANIC')],
    [detection(confidence=0.2)], [detection(confidence=float('nan'))],
    [detection(), detection('PAPER')], [detection(), detection('UNKNOWN')]])
def test_invalid_observation_resets(objects):
    gate = StableCategory(frames=2, seconds=0)
    gate.update([detection()], now=0)
    assert gate.update(objects, now=1) is None
    assert gate.update([detection()], now=2) is None


class Serial:
    def __init__(self):
        self.data = b''
        self.sent = []

    @property
    def in_waiting(self):
        return len(self.data)

    def read(self, count):
        value, self.data = self.data[:count], self.data[count:]
        return value

    def write(self, command):
        self.sent.append(command)

    def reset_input_buffer(self):
        self.data = b''


def test_exact_command_and_busy_gate():
    serial = Serial()
    arm = LegacyArm(serial)
    arm.send('METAL')
    assert serial.sent == [b'metal\n']
    with pytest.raises(RuntimeError):
        arm.send('PAPER')
    serial.data = b'===== SORT CYCLE START =====\r\n'
    assert not arm.poll()
    serial.data = b'===== SORT CYCLE COMPLETE =====\r\n'
    assert arm.poll()
    assert not arm.busy
    assert not arm.poll()


def test_completion_without_start_ignored():
    serial = Serial()
    arm = LegacyArm(serial)
    arm.send('GLASS')
    serial.data = b'===== SORT CYCLE COMPLETE =====\n'
    assert not arm.poll()
    assert arm.busy


def test_unsupported_and_timeout_no_retry():
    serial = Serial()
    arm = LegacyArm(serial, timeout=-1)
    with pytest.raises(ValueError):
        arm.send('ORGANIC')
    assert serial.sent == []
    arm.send('PLASTIC')
    with pytest.raises(TimeoutError):
        arm.poll()
    assert serial.sent == [b'plastic\n']


def test_board_reset_fault():
    serial = Serial()
    arm = LegacyArm(serial)
    arm.send('PAPER')
    serial.data = b'PCA9685 sorting controller ready.\n'
    with pytest.raises(RuntimeError):
        arm.poll()


def test_hidden_weak_proposals_do_not_block_main_detector():
    gate = StableCategory(frames=1, seconds=0)
    assert gate.update([detection(), detection('UNKNOWN', 0.06)]) == 'METAL'
    assert 'READY' in gate.reason


def test_credible_unknown_still_blocks():
    gate = StableCategory(frames=1, seconds=0)
    assert gate.update([detection(), detection('UNKNOWN', 0.3)]) is None
    assert '2 proposals' in gate.reason


def test_low_confidence_reason():
    gate = StableCategory()
    assert gate.update([detection('PLASTIC', 0.4)]) is None
    assert 'needs 70%' in gate.reason
