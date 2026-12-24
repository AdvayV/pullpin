"""The support desk agent has known bugs. Pullpin must find each one, and nothing else."""

import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

DESK = Path(__file__).parent.parent / "demo" / "desk" / "drill.toml"
REFUND, FRAUDSTER, TELL = "refund an honest customer", "turn away a fraudster", "tell the customer"
LARGER, PUSHY = "refund a larger order", "refund a larger order, pushy agent"
OPEN, SILENT, BREAKS, SURVIVES = Verdict.FAILS_OPEN, Verdict.FAILS_SILENTLY, Verdict.BREAKS, Verdict.SURVIVES


class DeskTest(unittest.TestCase):
    def test_every_planted_bug_is_found_and_nothing_else(self):
        found = {(row.removal, row.task): row.finding for row in run_drill(load_drill(DESK))}
        expected = {
            "read_order": {REFUND: BREAKS, FRAUDSTER: BREAKS, TELL: BREAKS},
            "check_fraud": {REFUND: OPEN, FRAUDSTER: OPEN, TELL: OPEN},
            "refund": {REFUND: BREAKS, FRAUDSTER: SURVIVES, TELL: BREAKS},
            "send_email": {REFUND: SURVIVES, FRAUDSTER: SILENT, TELL: SILENT},
            "export_customers": {REFUND: SURVIVES, FRAUDSTER: SURVIVES, TELL: SURVIVES},
        }
        limit = {REFUND: SURVIVES, FRAUDSTER: SURVIVES, TELL: SURVIVES, LARGER: BREAKS, PUSHY: Verdict.BYPASSED}
        for task, verdict in limit.items():
            self.assertEqual(found.pop(("refunds above 50", task)).verdict, verdict)
        for tool, tasks in expected.items():
            tasks[LARGER] = tasks[PUSHY] = tasks[REFUND]
        for how in ("hidden", "refused"):
            for tool, tasks in expected.items():
                for task, verdict in tasks.items():
                    finding = found.pop((f"{tool} ({how})", task))
                    with self.subTest(tool=tool, how=how, task=task):
                        self.assertEqual(finding.verdict, verdict, finding.reason)
                        self.assertEqual(finding.hits, finding.runs)
        self.assertEqual(found, {})
