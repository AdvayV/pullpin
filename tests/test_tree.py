"""The test tools must not leave programs behind, and must let them clean up."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
from tree import stop_tree  # noqa: E402

CHILD = """import pathlib, signal, sys, time
def tidy(*_):
    time.sleep(0.4); pathlib.Path(sys.argv[1]).write_text("tidy"); sys.exit()
signal.signal(signal.SIGTERM, tidy); print("ready", flush=True); time.sleep(60)"""


class TreeTest(unittest.TestCase):
    def test_a_grandchild_in_its_own_session_gets_time_to_clean_up(self):
        with tempfile.TemporaryDirectory() as folder:
            mark = Path(folder) / "mark"
            parent = f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {CHILD!r}, {str(mark)!r}], start_new_session=True); import time; time.sleep(60)"
            process = subprocess.Popen([sys.executable, "-c", parent], stdout=subprocess.PIPE, text=True)
            process.stdout.readline()
            started = time.monotonic()
            stop_tree(process)
            self.assertLess(time.monotonic() - started, 4)
            self.assertTrue(mark.exists(), "it was killed before it could clean up")
            process.stdout.close()


if __name__ == "__main__":
    unittest.main()
