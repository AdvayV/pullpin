"""What a real MySQL server and client do. Skipped where MySQL isn't installed."""

import shutil
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

DRILL = Path(__file__).parent.parent / "drills" / "mysql" / "drill.toml"
KEY, RSA = "the server's TLS key", "RSA signatures in TLS"


@unittest.skipUnless(shutil.which("mysqld") and shutil.which("mysql"), "MySQL isn't installed")
class MySQLDrillTest(unittest.TestCase):
    def test_verdicts(self):
        found = {(row.removal, row.task): row.finding for row in run_drill(load_drill(DRILL))}
        expected = {
            (KEY, "first login over the network"): Verdict.BREAKS,
            (KEY, "network login after a local one"): Verdict.FAILS_OPEN,
            (KEY, "client that fetches the server's public key"): Verdict.FAILS_OPEN,
            (KEY, "client that insists on encryption"): Verdict.BREAKS,
            (RSA, "first login over the network"): Verdict.BREAKS,
            (RSA, "network login after a local one"): Verdict.BREAKS,
            (RSA, "client that fetches the server's public key"): Verdict.BREAKS,
            (RSA, "client that insists on encryption"): Verdict.BREAKS,
        }
        self.assertEqual({key: finding.verdict for key, finding in found.items()}, expected,
                         {key: finding.reason for key, finding in found.items()})
        for finding in found.values():
            self.assertEqual(finding.hits, finding.runs, finding.reason)
