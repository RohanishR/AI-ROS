import pytest
import subprocess
import sys

from src.arm import ArmLink, motion_plan
from src.utils import ROOT

CONFIG = ROOT / 'config/arm.yaml'


@pytest.mark.parametrize('category,angle', [('metal', 130), ('PLASTIC', 180), ('GLASS', 0)])
def test_plan(category, angle):
    plan = motion_plan(CONFIG, category)
    assert plan[0][2] == [90, 150, 180, 20, 100]
    assert plan[1][2] == [angle, 150, 180, 20, 100]
    assert plan[2][2] == [angle, 90, 180, 20, 100]
    assert plan[-1][2] == [90, 90, 180, 20, 100]
    assert all(len(pose) == 5 for _, _, pose in plan)
    assert [step[1] for step in plan] == ['LIFT', f'ROTATE {angle}', 'LOWER', 'LIFT', 'ROTATE 90', 'LOWER']


@pytest.mark.parametrize('category', ['UNKNOWN', 'PAPER', 'ORGANIC', 'bottle'])
def test_unconfirmed_rejected(category):
    with pytest.raises(ValueError):
        motion_plan(CONFIG, category)


class FakeSerial:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.sent = []

    def write(self, data):
        self.sent.append(data)

    def readline(self):
        return next(self.replies, b'')


def test_matching_completion_required():
    serial = FakeSerial([b'DONE LOWER\n', b'DONE LIFT\n'])
    ArmLink(serial).command('LIFT')
    assert serial.sent == [b'LIFT\n']


def test_error_no_retry():
    serial = FakeSerial([b'ERR NOT_ARMED\n'])
    with pytest.raises(RuntimeError, match='NOT_ARMED'):
        ArmLink(serial).command('LIFT')
    assert serial.sent == [b'LIFT\n']


def test_timeout_and_stop():
    serial = FakeSerial([])
    link = ArmLink(serial)
    with pytest.raises(TimeoutError):
        link.command('LIFT', timeout=0)
    link.stop()
    assert serial.sent == [b'LIFT\n', b'STOP\n']


def test_command_injection():
    with pytest.raises(ValueError):
        ArmLink(FakeSerial([])).command('HELLO\nINIT_HOME')


def test_cli_preview_never_requires_serial_port():
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/arm_control.py'), '--category', 'GLASS'],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert 'DRY RUN' in result.stdout
    assert 'ROTATE 0' in result.stdout


def test_cli_blocks_unknown_before_execution():
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/arm_control.py'), '--category', 'UNKNOWN',
         '--execute', '--port', 'NOT_A_PORT'], capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert 'cannot move' in result.stderr
