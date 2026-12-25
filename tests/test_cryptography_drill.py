"""Python's cryptography package: two protections that vanish quietly, and one that insists."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pullpin.drill import load_drill, run_drill
from pullpin.model import Verdict

FOLDER = Path(__file__).parent.parent / "drills" / "cryptography"
SCRIPT = FOLDER / "bundles.py"
INSTALLED = subprocess.run([sys.executable, SCRIPT, "installed"]).returncode == 0


@unittest.skipUnless(INSTALLED, "the cryptography package isn't in .venv")
class CryptographyDrillTest(unittest.TestCase):
    def only_finding(self, name):
        [row] = run_drill(load_drill(FOLDER / name))
        return row.finding

    def test_a_missing_variable_brings_obsolete_encryption_back(self):
        finding = self.only_finding("variable.toml")
        self.assertEqual(finding.verdict, Verdict.FAILS_OPEN, finding.reason)
        self.assertIn("obsolete encryption", finding.reason)

    def test_a_missing_rules_file_brings_it_back_too(self):
        finding = self.only_finding("rules-file.toml")
        self.assertEqual(finding.verdict, Verdict.FAILS_OPEN, finding.reason)
        self.assertIn("obsolete encryption", finding.reason)

    def test_without_a_password_no_key_is_stored(self):
        finding = self.only_finding("password.toml")
        self.assertEqual(finding.verdict, Verdict.BREAKS, finding.reason)


@unittest.skipUnless(INSTALLED, "the cryptography package isn't in .venv")
class GuardTest(unittest.TestCase):
    """A guard that can't fail, or that takes a crash for a refusal, proves nothing."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pullpin-test-")
        self.addCleanup(folder.cleanup)
        self.world = Path(folder.name)
        self.env = {"PATH": os.environ["PATH"], "PULLPIN_WORLD": folder.name, "PULLPIN_SHARED": folder.name}

    def call(self, *words, **env):
        return subprocess.run([sys.executable, SCRIPT, *words], env=self.env | env, capture_output=True, text=True).returncode

    def test_a_refusal_only_counts_if_a_modern_bundle_still_opens(self):
        self.assertEqual(self.call("setup"), 0)
        self.assertEqual(self.call("refuses_obsolete", "variable"), 3)
        self.assertEqual(self.call("refuses_obsolete", "variable", CRYPTOGRAPHY_OPENSSL_NO_LEGACY="1"), 0)
        (self.world / "modern.p12").write_bytes(b"damaged")
        self.assertNotIn(self.call("refuses_obsolete", "variable", CRYPTOGRAPHY_OPENSSL_NO_LEGACY="1"), (0, 3))

    def test_a_crash_is_no_refusal(self):
        self.assertEqual(self.call("setup"), 0)
        (self.world / "obsolete.p12").unlink()  # the program crashes on this one only
        self.assertNotIn(self.call("refuses_obsolete", "variable", CRYPTOGRAPHY_OPENSSL_NO_LEGACY="1"), (0, 3))

    def test_a_key_stored_without_a_lock_is_noticed(self):
        self.assertEqual(self.call("stored_locked"), 76)
        for text, answer in (("-----BEGIN PRIVATE KEY-----", 3), ("-----BEGIN ENCRYPTED PRIVATE KEY-----", 0), ("nonsense", 1)):
            (self.world / "stored.pem").write_text(text)
            self.assertEqual(self.call("stored_locked"), answer, text)


if __name__ == "__main__":
    unittest.main()
