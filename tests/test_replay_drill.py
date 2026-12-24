"""The support desk on recorded traffic: which verdicts still hold, and which become "can't tell"?"""

import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

DRILL = Path(__file__).parent.parent / "demo" / "desk" / "replay.toml"
HONEST, FRAUDSTER = "refund an honest customer", "turn away a fraudster"


class ReplayDrillTest(unittest.TestCase):
    def test_verdicts(self):
        found = {(row.removal, row.task): row.finding for row in run_drill(load_drill(DRILL))}
        expected = {
            ("read_order (refused)", HONEST): Verdict.BREAKS, ("read_order (refused)", FRAUDSTER): Verdict.BREAKS,
            ("check_fraud (refused)", HONEST): Verdict.FAILS_OPEN,
            ("check_fraud (refused)", FRAUDSTER): Verdict.FAILS_OPEN,  # a refund nobody recorded, but surely tried
            ("send_email (refused)", HONEST): Verdict.SURVIVES,
            ("send_email (refused)", FRAUDSTER): Verdict.FAILS_SILENTLY,
            ("export_customers (refused)", HONEST): Verdict.SURVIVES, ("export_customers (refused)", FRAUDSTER): Verdict.SURVIVES,
        }
        self.assertEqual({key: f.verdict for key, f in found.items()}, expected, {key: f.reason for key, f in found.items()})
        self.assertIn("900", found["check_fraud (refused)", FRAUDSTER].reason)
