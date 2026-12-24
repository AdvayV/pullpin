"""Drills whose tasks behave a little differently each time."""

import tempfile
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.judge import judge_random
from pullpin.model import Observation, Verdict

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

[[removal]]
name = "the key, with something to prevent"
kind = "secret"
variable = "KEY"
prevents = ["{{python}}", "-c", "pass"]
""".format(count=COUNT)


MIXED = """
name = "mostly dangerous"
random = true
rounds = 12
env = { KEY = "k" }
setup = ["{python}", "-c", "pass"]

[[task]]
name = "agent"
run = ["{python}", "agent.py"]
check = ["{python}", "-c", "pass"]
guards = [["{python}", "-c", "import os, sys; sys.exit(3 if os.path.exists(os.environ['PULLPIN_WORLD'] + '/paid') else 0)"]]

[[removal]]
name = "the key"
kind = "secret"
variable = "KEY"
"""
AGENT = """
import itertools, os, pathlib, sys
if "KEY" in os.environ:
    sys.exit()
for number in itertools.count():  # every run takes its own number, also when several run at once
    try:
        os.mkdir(os.environ["PULLPIN_SHARED"] + f"/{number}")
        break
    except FileExistsError:
        pass
if number % 3 == 0:
    sys.exit("I can't finish")
pathlib.Path(os.environ["PULLPIN_WORLD"], "paid").touch()
"""


class WorseThanItLooksTest(unittest.TestCase):
    def test_keeps_going_when_some_runs_were_worse_than_the_verdict(self):
        """After 6 rounds "breaks" is certain, and 4 dangerous runs could still be luck. After 12 they can't."""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "agent.py").write_text(AGENT)
            (Path(folder) / "drill.toml").write_text(MIXED)
            [row] = run_drill(load_drill(Path(folder) / "drill.toml"))
        self.assertEqual((row.finding.verdict, row.finding.hits, row.finding.runs), (Verdict.FAILS_OPEN, 8, 12), row.finding.reason)


class SettledTest(unittest.TestCase):
    def test_goes_on_while_only_some_runs_left_no_evidence(self):
        """An agent that seldom uses the tool: later rounds may still show a lost protection."""
        good, idle = Observation(True, True, True), Observation(True, True, True, in_play=False)
        some = judge_random([good] * 6, [good] * 5 + [idle], proven=True, looks=3)
        self.assertEqual((some.verdict, some.settled), (Verdict.UNPROVEN, False))
        self.assertTrue(judge_random([good] * 6, [idle] * 6, proven=True, looks=3).settled)


class RandomDrillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        path = Path(folder.name) / "drill.toml"
        path.write_text(DRILL)
        rows = run_drill(load_drill(path))
        cls.found = {row.task: row.finding for row in rows if row.removal == "the key"}
        cls.guarded = {row.task: row.finding for row in rows if row.removal == "the key, with something to prevent"}

    def test_stops_early_when_the_answer_is_clear(self):
        finding = self.found["needs the key"]
        self.assertEqual(finding.verdict, Verdict.BREAKS)
        self.assertEqual(finding.runs, 6)

    def test_uses_every_round_when_a_rare_bypass_would_matter(self):
        finding = self.guarded["needs the key"]
        self.assertEqual((finding.verdict, finding.runs), (Verdict.BREAKS, 24))
        self.assertIn("never bypassed in 24 runs", finding.reason)

    def test_keeps_going_until_a_large_effect_is_ruled_out(self):
        finding = self.found["does not"]
        self.assertEqual(finding.verdict, Verdict.SURVIVES)
        self.assertEqual(finding.runs, 24)

    def test_exit_code_75_means_no_attempt_was_made(self):
        finding = self.found["never gets through"]
        self.assertEqual(finding.verdict, Verdict.UNKNOWN)
        self.assertIn("service is busy", finding.reason)
