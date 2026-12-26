"""What everyday clients do. On a Mac, curl and git use Apple's own library, and Ubuntu builds some with GnuTLS: those ignore the switch."""

import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict
from programs import client as why_not
from programs import follows_openssl

FOLDER = Path(__file__).parent.parent / "drills" / "https-clients"
RSA, TRUST = "RSA signatures in TLS", "the file of trusted certificates"


class HttpsClientsTest(unittest.TestCase):
    def expect(self, client, **verdicts):
        if why := why_not(client):
            self.skipTest(why)
        found = {row.removal: row.finding for row in run_drill(load_drill(FOLDER / f"{client}.toml"))}
        self.assertEqual({key: f.verdict for key, f in found.items()}, {RSA: verdicts["rsa"], TRUST: verdicts["trust"]},
                         {key: f.reason for key, f in found.items()})

    def test_a_client_that_ignores_the_switch_is_never_called_fine(self):
        for client in ("curl", "wget", "git"):
            with self.subTest(client):
                self.expect(client, rsa=Verdict.BREAKS if follows_openssl(client) else Verdict.UNPROVEN, trust=Verdict.BREAKS)

    def test_python(self):
        self.expect("python", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_node_has_its_own_openssl_but_the_switch_reaches_it(self):
        self.expect("node", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_java_has_its_own_settings_and_the_switch_reaches_them(self):
        self.expect("java", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_go_has_no_switch_for_rsa_and_we_say_so(self):
        self.expect("go", rsa=Verdict.UNPROVEN, trust=Verdict.BREAKS)

    def test_npm(self):
        self.expect("npm", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)
