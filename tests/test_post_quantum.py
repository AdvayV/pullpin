"""Five programs lose their post-quantum key exchange. Does anyone find out?"""

import ssl
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict
from programs import client as why_not
from programs import quantum_safe_server

DRILLS = Path(__file__).parent.parent / "drills"


@unittest.skipIf(quantum_safe_server(), quantum_safe_server())
class PostQuantumTest(unittest.TestCase):
    def test_every_program_carries_on_without_a_word(self):
        for client in ("python", "node", "java", "go", "wget"):
            with self.subTest(client):
                if why := why_not(client):
                    self.skipTest(why)
                [row] = run_drill(load_drill(DRILLS / "post-quantum" / f"{client}.toml"))
                if row.finding.verdict is Verdict.UNKNOWN and "only" in row.finding.reason:
                    self.skipTest(f"this version of {client} has no post-quantum key exchange to lose")
                self.assertEqual(row.finding.verdict, Verdict.FAILS_OPEN, row.finding.reason)
                self.assertIn("recorded traffic could be unlocked later", row.finding.reason)

    @unittest.skipUnless(hasattr(ssl.SSLContext, "set_groups"), "a server that insists on one key exchange needs Python 3.15")
    def test_a_server_that_insists_makes_the_loss_visible(self):
        [row] = run_drill(load_drill(DRILLS / "post-quantum" / "server-insists.toml"))
        self.assertEqual(row.finding.verdict, Verdict.BREAKS, row.finding.reason)
