"""Two ways to give Redis its password, and what happens when each goes missing."""

import subprocess
import sys
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

FOLDER = Path(__file__).parent.parent / "drills" / "redis"
INSTALLED = subprocess.run([sys.executable, FOLDER / "cache.py", "installed"]).returncode == 0


@unittest.skipUnless(INSTALLED, "Redis isn't installed")
class RedisDrillTest(unittest.TestCase):
    def only_finding(self, name):
        [row] = run_drill(load_drill(FOLDER / name))
        return row.finding

    def test_a_missing_variable_leaves_the_door_open(self):
        finding = self.only_finding("variable.toml")
        self.assertEqual(finding.verdict, Verdict.FAILS_OPEN, finding.reason)

    def test_a_missing_file_stops_the_server(self):
        finding = self.only_finding("file.toml")
        self.assertEqual(finding.verdict, Verdict.BREAKS, finding.reason)
