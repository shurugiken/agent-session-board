"""Create a temporary board through the CLI without touching any live registry."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(dir=root) as folder:
    result = subprocess.run([sys.executable, '-B', str(root / 'board.py'), '--board', str(Path(folder) / 'board.json'),
                             'set', 'session-a', '--doing', 'Review a support script'], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    json.loads(result.stdout)
    print(result.stdout, end='')
