"""The first failure can hide the ones behind it. Refusing one use at a time brings them out."""

import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

BATCH = Path(__file__).parent.parent / "demo" / "desk" / "batch.toml"


class EachUseTest(unittest.TestCase):
    def test_finds_the_failure_hidden_behind_the_first(self):
        found = {(row.removal, row.task): row.finding.verdict for row in run_drill(load_drill(BATCH))}
        task = "work through the morning's tickets"
        self.assertEqual(found, {
            ("check_fraud (refused)", task): Verdict.BREAKS,  # stops at the first ticket, so nothing more is seen
            ("check_fraud (refused), use 1 of 2", task): Verdict.BREAKS,
            ("check_fraud (refused), use 2 of 2", task): Verdict.FAILS_OPEN,
        })
