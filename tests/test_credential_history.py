"""Synthetic regression checks, with temporary Git repositories only."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.check_credential_history import scan


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE)


class HistoryGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        git(self.root, "init", "-b", "main")
        git(self.root, "config", "user.email", "test@example.invalid")
        git(self.root, "config", "user.name", "Synthetic Test")

    def commit(self, content):
        (self.root / "sample.txt").write_bytes(content)
        git(self.root, "add", "sample.txt")
        git(self.root, "commit", "-m", "synthetic fixture")

    def test_clean_history(self):
        self.commit(b"YOUTUBE_API_KEY=placeholder")
        self.assertEqual(scan(self.root), (1, 0))

    def test_removed_key_is_still_detected_and_not_printed(self):
        fake = b"AI" + b"za" + b"Z" * 35
        self.commit(fake)
        self.commit(b"placeholder")
        self.assertEqual(scan(self.root), (2, 1))
        script = Path(__file__).resolve().parents[1] / "scripts/check_credential_history.py"
        result = subprocess.run([sys.executable, str(script), "--repo", str(self.root)], capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(fake, result.stdout + result.stderr)

    def test_shallow_clone_is_rejected(self):
        self.commit(b"one")
        self.commit(b"two")
        with tempfile.TemporaryDirectory() as target:
            subprocess.run(["git", "clone", "--depth", "1", self.root.as_uri(), target], check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            with self.assertRaises(ValueError):
                scan(Path(target))


if __name__ == "__main__":
    unittest.main()
