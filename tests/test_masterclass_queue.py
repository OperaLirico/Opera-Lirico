"""Exercise the actual Actions writer against a disposable, offline, shallow remote."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

WRITER = Path(__file__).resolve().parents[1] / "scripts/save-masterclass-queue.sh"
QUEUE = "data/masterclass_candidates.json"
FIXTURE = """
import json, os, subprocess
from pathlib import Path
counter = Path('calls')
counter.write_text(counter.read_text()+'x' if counter.exists() else 'x')
queue = Path('data/masterclass_candidates.json')
rows = json.loads(queue.read_text())
if counter.read_text() == 'x':
    # Another writer finishes its work during the slow network phase.
    other = Path(os.environ['OTHER'])
    name = os.environ['CHANGE']
    (other/name).write_text(json.dumps(['reviewed']))
    subprocess.run(['git', 'commit', '-am', 'Concurrent update'], cwd=other, check=True)
    subprocess.run(['git', 'push', 'origin', 'main'], cwd=other, check=True)
queue.write_text(json.dumps(rows + ['fresh']))
"""


class QueueWriterTest(unittest.TestCase):
    def simulate(self, changed):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = dict(os.environ, GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                       GIT_AUTHOR_EMAIL="test@example.org", GIT_COMMITTER_EMAIL="test@example.org",
                       GIT_ALLOW_PROTOCOL="file", OTHER=str(root / 'other'), CHANGE=changed)
            def run(where, *cmd, check=True):
                return subprocess.run(cmd, cwd=where, env=env, text=True, capture_output=True,
                                      check=check, timeout=30)
            other = root / 'other'
            remote = root / 'remote.git'
            worker = root / 'worker'
            run(root, 'git', 'init', '--bare', '-b', 'main', str(remote))
            run(root, 'git', 'init', '-b', 'main', str(other))
            (other/'data').mkdir()
            (other/QUEUE).write_text("[]")
            (other/'elsewhere').write_text("old")
            (other/'discover_masterclasses.py').write_text(FIXTURE)
            (other/'disciplines.py').write_text("# classifier")
            run(other, 'git', 'add', '.')
            run(other, 'git', 'commit', '-m', 'Initial state')
            run(other, 'git', 'push', remote.as_uri(), 'main')
            run(other, 'git', 'remote', 'add', 'origin', remote.as_uri())
            run(root, 'git', 'clone', '--depth=1', remote.as_uri(), str(worker))
            result = run(worker, 'bash', str(WRITER), check=False)
            self.assertEqual(run(remote, 'git', 'show', 'main:'+changed).stdout.count('reviewed'), 1)
            saved = json.loads(run(remote, 'git', 'show', 'main:'+QUEUE).stdout)
            return result, (worker/'calls').read_text(), saved

    def test_unrelated_push_needs_one_collection(self):
        result, calls, saved = self.simulate('elsewhere')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((calls, saved), ('x', ['fresh']))

    def test_concurrent_review_forces_new_snapshot(self):
        result, calls, saved = self.simulate(QUEUE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((calls, saved), ('xx', ['reviewed', 'fresh']))

    def test_never_runs_new_code_from_a_changed_branch(self):
        result, calls, saved = self.simulate('disciplines.py')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Discovery code changed', result.stdout)
        self.assertEqual((calls, saved), ('x', []))
