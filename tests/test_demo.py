"""The demo shop has known bugs. Pullpin must find each one, and nothing else."""

import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

SHOP = Path(__file__).parent.parent / "demo" / "shop" / "drill.toml"


class DemoShopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.found = {(row.removal, row.task): row.finding for row in run_drill(load_drill(SHOP))}

    def expect(self, removal, task, verdict):
        finding = self.found[(removal, task)]
        self.assertEqual(finding.verdict, verdict, finding.reason)
        self.assertEqual(finding.hits, finding.runs, "every round should agree")

    def test_without_rsa(self):
        for task, verdict in {
            "take a payment": Verdict.BREAKS,
            "sync stock": Verdict.FAILS_SILENTLY,
            "nightly backup": Verdict.FAILS_OPEN,
            "show the catalogue": Verdict.SURVIVES,
            "place an order": Verdict.SURVIVES,
        }.items():
            with self.subTest(task):
                self.expect("RSA signatures in TLS", task, verdict)

    def test_without_the_order_signing_key(self):
        for task, verdict in {
            "place an order": Verdict.FAILS_OPEN,
            "take a payment": Verdict.SURVIVES,
            "sync stock": Verdict.SURVIVES,
            "nightly backup": Verdict.SURVIVES,
            "show the catalogue": Verdict.SURVIVES,
        }.items():
            with self.subTest(task):
                self.expect("order signing key", task, verdict)
