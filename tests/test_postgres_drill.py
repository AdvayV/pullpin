"""What a real PostgreSQL server and client do. Skipped where it isn't installed."""

import subprocess
import sys
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

FOLDER = Path(__file__).parent.parent / "drills" / "postgres"
RSA, KEY = "RSA signatures in TLS", "the server's TLS key"
INSTALLED = subprocess.run([sys.executable, FOLDER / "shop.py", "installed"], capture_output=True).returncode == 0


@unittest.skipUnless(INSTALLED, "PostgreSQL isn't installed")
class PostgresDrillTest(unittest.TestCase):
    def test_verdicts(self):
        found = {(row.removal, row.task): row.finding for row in run_drill(load_drill(FOLDER / "drill.toml"))}
        expected = {
            (RSA, "client with default settings"): Verdict.FAILS_OPEN,
            (RSA, "client that insists on encryption"): Verdict.BREAKS,
            (RSA, "client that checks the certificate"): Verdict.BREAKS,
            (RSA, "default client, server insists"): Verdict.BREAKS,
            (KEY, "client with default settings"): Verdict.BREAKS,
            (KEY, "client that insists on encryption"): Verdict.BREAKS,
            (KEY, "client that checks the certificate"): Verdict.BREAKS,
            (KEY, "default client, server insists"): Verdict.BREAKS,
        }
        self.assertEqual({key: finding.verdict for key, finding in found.items()}, expected,
                         {key: finding.reason for key, finding in found.items()})
        for finding in found.values():
            self.assertEqual(finding.hits, finding.runs, finding.reason)
