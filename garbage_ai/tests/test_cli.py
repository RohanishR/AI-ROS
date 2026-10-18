import subprocess
import sys

import pytest

from src.utils import ROOT


@pytest.mark.parametrize('script,args,message', [
    ('main.py', ['--source', 'does-not-exist.jpg'], 'Input file does not exist'),
    ('main.py', ['--source', '0', '--weights', 'absent.pt', '--no-show'], 'Model weights missing'),
    ('scripts/train.py', ['--data', 'absent.yaml', '--device', 'cpu'], 'Cannot read YAML'),
    ('scripts/validate.py', ['--data', 'absent.yaml', '--weights', 'absent.pt'], 'Model weights missing'),
    ('scripts/check_dataset.py', ['--data', 'absent.yaml'], 'Cannot read YAML'),
    ('scripts/prepare_dataset.py', ['--manifest', 'absent.yaml', '--dest', 'absent-dataset'], 'Cannot read YAML'),
])
def test_cli_clear_errors(script, args, message, tmp_path):
    # Run outside the project to also verify script imports/default paths.
    if script == 'scripts/train.py':
        args = [*args, '--project', str(tmp_path/'train')]
    result = subprocess.run([sys.executable, str(ROOT/script), *args], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2
    assert message in result.stderr
    assert 'Traceback' not in result.stderr
