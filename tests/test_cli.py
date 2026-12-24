import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from pullpin.cli import main
from test_drill import DRILL

ROOT = Path(__file__).parent.parent


class CommandLineTest(unittest.TestCase):
    def call(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(argument) for argument in arguments])
        return code, out.getvalue(), err.getvalue()

    def drill(self, text=DRILL):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "drill.toml"
        path.write_text(text)
        return path

    def test_prints_a_readable_report(self):
        code, out, _ = self.call("run", self.drill())
        self.assertEqual(code, 0)
        self.assertIn("Without the key", out)
        self.assertIn("BREAKS", out)

    def test_prints_json_when_asked(self):
        _, out, _ = self.call("run", self.drill(), "--json")
        self.assertEqual(json.loads(out)["drill"], "tiny")

    def test_records_a_result_and_lists_it_again(self):
        path = self.drill('subject = { name = "Tiny", version = ["{python}", "-c", "print(1)"] }\n' + DRILL)
        atlas = path.parent / "atlas"
        code, out, _ = self.call("record", path, "--atlas", atlas)
        self.assertEqual(code, 0)
        self.assertIn("saved", out)
        _, out, _ = self.call("atlas", "--atlas", atlas)
        self.assertIn("needs the key", out)

    def test_recording_again_says_whether_the_result_is_the_same(self):
        path = self.drill('subject = { name = "Tiny", version = ["{python}", "-c", "print(1)"] }\n' + DRILL)
        self.call("record", path, "--atlas", path.parent / "atlas")
        _, out, _ = self.call("record", path, "--atlas", path.parent / "atlas")
        self.assertIn("same verdicts as last time", out)

    def test_explains_a_bad_drill_file_without_a_traceback(self):
        code, out, err = self.call("run", "/no/such/drill.toml")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("can't read", err)


class OldPythonTest(unittest.TestCase):
    def test_an_old_python_is_told_what_it_needs(self):
        """macOS still comes with Python 3.9. A stack trace would be an unfriendly first impression."""
        old = "/usr/bin/python3"
        found = subprocess.run([old, "-c", "import sys; print(sys.version_info >= (3, 11))"], capture_output=True, text=True) if Path(old).exists() else None
        if found is None or found.stdout.strip() != "False":
            self.skipTest("no old Python here")
        ran = subprocess.run([old, "-m", "pullpin", "atlas"], cwd=ROOT, env=os.environ | {"PYTHONPATH": "src"}, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 1)
        self.assertIn("needs Python 3.11 or newer", ran.stderr)
        self.assertNotIn("Traceback", ran.stderr)
