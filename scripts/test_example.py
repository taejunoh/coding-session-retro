"""Exercise the standalone example outside the repository."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class SessionExample(unittest.TestCase):
    def test_offline_replay(self):
        example = Path(__file__).resolve().parents[1] / "examples/session.py"
        if not example.is_file():
            self.skipTest("Example omitted from this installation")
        with tempfile.TemporaryDirectory() as cwd:
            output = subprocess.check_output([sys.executable, "-I", "-B", str(example)],
                                             cwd=cwd, text=True)
            self.assertEqual(list(Path(cwd).iterdir()), [])
        self.assertRegex(output, r"Test runs\s+3\b")
        self.assertRegex(output, r"Failure signals\s+2\b")
        self.assertRegex(output, r"Retries with same output\s+1\b")
        self.assertNotIn("test_login.TestLogin", output)
        readme = example.parents[1] / "README.md"
        if readme.is_file():
            self.assertIn("```text\n" + output + "```", readme.read_text(encoding="utf-8"))
