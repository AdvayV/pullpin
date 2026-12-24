"""What everyday clients do on a Mac. The curl and git results are for Apple's own library."""

import subprocess
import sys
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

FOLDER = Path(__file__).parent.parent / "drills" / "https-clients"
RSA, TRUST = "RSA signatures in TLS", "the file of trusted certificates"


@unittest.skipUnless(sys.platform == "darwin", "these verdicts were recorded on macOS")
class HttpsClientsTest(unittest.TestCase):
    def expect(self, client, **verdicts):
        if subprocess.run([sys.executable, FOLDER / "lab.py", "installed", client]).returncode:
            self.skipTest(f"{client} isn't installed")
        found = {row.removal: row.finding for row in run_drill(load_drill(FOLDER / f"{client}.toml"))}
        self.assertEqual({key: f.verdict for key, f in found.items()}, {RSA: verdicts["rsa"], TRUST: verdicts["trust"]},
                         {key: f.reason for key, f in found.items()})

    def test_wget(self):
        self.expect("wget", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_python(self):
        self.expect("python", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_curl_ignores_the_switch_and_we_say_so(self):
        self.expect("curl", rsa=Verdict.UNPROVEN, trust=Verdict.BREAKS)

    def test_git_ignores_the_switch_and_we_say_so(self):
        self.expect("git", rsa=Verdict.UNPROVEN, trust=Verdict.BREAKS)

    def test_node_has_its_own_openssl_but_the_switch_reaches_it(self):
        self.expect("node", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_java_has_its_own_settings_and_the_switch_reaches_them(self):
        self.expect("java", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)

    def test_go_has_no_switch_for_rsa_and_we_say_so(self):
        self.expect("go", rsa=Verdict.UNPROVEN, trust=Verdict.BREAKS)

    def test_npm(self):
        self.expect("npm", rsa=Verdict.BREAKS, trust=Verdict.BREAKS)
