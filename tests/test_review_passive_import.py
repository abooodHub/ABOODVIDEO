import os
from pathlib import Path
import subprocess
import sys


def test_import_does_not_open_or_recover_existing_queue(tmp_path):
    profile = tmp_path / 'ABOODVIDEO Studio'
    profile.mkdir()
    queue = profile / 'jobs.db'
    queue.write_bytes(b'untouched queue sentinel')
    env = os.environ.copy()
    env['LOCALAPPDATA'] = str(tmp_path)
    env['PYTHONUTF8'] = '1'
    result = subprocess.run(
        [sys.executable, '-c', 'import studio.core.batch_runner'],
        cwd=Path(__file__).resolve().parents[1], env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert queue.read_bytes() == b'untouched queue sentinel'
    assert not (profile / 'jobs.db-wal').exists()
