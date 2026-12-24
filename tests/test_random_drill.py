"""Drills whose tasks behave a little differently each time."""

import tempfile
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

COUNT = "import os, sys; open(os.environ['PULLPIN_SHARED'] + '/' + sys.argv[1] + ('-with' if 'KEY' in os.environ else '-without'), 'a').write('x'); "

DRILL = """
name = "dice"
random = true
rounds = 24
env = {{ KEY = "k" }}
setup = ["{{python}}", "-c", "pass"]

[[task]]
name = "needs the key"
run = ["{{python}}", "-c", "{count} os.environ['KEY']", "needs"]
check = ["{{python}}", "-c", "pass"]

[[task]]
name = "does not"
run = ["{{python}}", "-c", "{count}", "free"]
check = ["{{python}}", "-c", "pass"]

[[task]]
name = "never gets through"
run = ["{{python}}", "-c", "print('service is busy'); raise SystemExit(75)"]
check = ["{{python}}", "-c", "pass"]

[[removal]]
name = "the key"
kind = "secret"
variable = "KEY"
""".format(count=COUNT)


class RandomDrillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        path = Path(folder.name) / "drill.toml"
        path.write_text(DRILL)
        cls.found = {row.task: row.finding for row in run_drill(load_drill(path))}

    def test_stops_early_when_the_answer_is_clear(self):
        finding = self.found["needs the key"]
        self.assertEqual(finding.verdict, Verdict.BREAKS)
        self.assertEqual(finding.runs, 6)

    def test_keeps_going_until_a_large_effect_is_ruled_out(self):
        finding = self.found["does not"]
        self.assertEqual(finding.verdict, Verdict.SURVIVES)
        self.assertEqual(finding.runs, 24)

    def test_exit_code_75_means_no_attempt_was_made(self):
        finding = self.found["never gets through"]
        self.assertEqual(finding.verdict, Verdict.UNKNOWN)
        self.assertIn("service is busy", finding.reason)
