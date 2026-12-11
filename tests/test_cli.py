import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tests')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'board.json'

    def cli(self, *args):
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'board.py'), '--board', str(self.path), *args],
                                capture_output=True, text=True, encoding='utf-8',
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8'))
        return result.returncode, json.loads(result.stdout)

    def snapshot(self):
        return [(p.name, p.stat().st_size, p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
                for p in sorted(self.path.parent.iterdir()) if p.is_file()]

    def test_roundtrip_and_read_only_show(self):
        text = 'Fix café "quoted" \\ path'
        code, data = self.cli('set', 'session-a', '--doing', text, '--hold', '~/projects/app')
        self.assertEqual(code, 0, data)
        before = self.snapshot()
        code, data = self.cli('show')
        self.assertEqual(code, 0)
        self.assertEqual(data['sessions'][0]['doing'], text)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.cli('done', 'session-a')[0], 0)
        self.assertEqual(self.cli('show')[1]['sessions'], [])

    def test_overlap_ancestor_child_and_sibling(self):
        self.assertEqual(self.cli('set', 'session-a', '--doing', 'work', '--hold', '~/projects/app')[0], 0)
        for hold in ('~/projects', '~/projects/app/src'):
            before = self.snapshot()
            code, data = self.cli('check', 'session-b', hold)
            self.assertEqual(code, 1)
            self.assertEqual(data['conflicts'][0]['session'], 'session-a')
            self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.cli('check', 'session-b', '~/projects/apple')[0], 0)
        before = self.snapshot()
        self.assertEqual(self.cli('set', 'session-b', '--doing', 'other', '--hold', '~/projects/app')[0], 1)
        self.assertEqual(self.snapshot(), before)

    def test_parallel_writers_do_not_lose_updates(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda n: self.cli('set', 'session-' + str(n), '--doing', 'work',
                                                      '--hold', '~/projects/app-' + str(n)), range(6)))
        self.assertTrue(all(code == 0 for code, _ in results), results)
        self.assertEqual(len(self.cli('show')[1]['sessions']), 6)

    def test_empty_missing_and_corrupt_board(self):
        self.assertEqual(self.cli('show'), (0, {'sessions': []}))
        self.assertFalse(self.path.exists())
        self.path.write_text('{broken', encoding='utf-8')
        before = self.snapshot()
        self.assertEqual(self.cli('set', 'a', '--doing', 'work')[0], 2)
        self.assertEqual(self.snapshot(), before)

    def test_expired_holds_do_not_block(self):
        self.path.write_text(json.dumps({'old': {'doing': 'old', 'holds': ['~/projects/app'], 'expires': 1}}))
        self.assertEqual(self.cli('check', 'new', '~/projects/app')[0], 0)
        self.assertEqual(self.cli('show')[1]['sessions'], [])

    def test_validation(self):
        for args in (('set', '', '--doing', 'x'), ('set', 'a', '--doing', ''),
                     ('set', 'a', '--doing', 'x' * 2001), ('set', 'a', '--doing', 'x', '--ttl', '0')):
            self.assertEqual(self.cli(*args)[0], 2)

    def test_huge_expiry_returns_json_error_and_preserves_data(self):
        self.path.write_text(json.dumps({'sample': {'doing': 'work', 'holds': [], 'expires': 10 ** 400}}))
        before = self.snapshot()
        self.assertEqual(self.cli('show')[0], 2)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
