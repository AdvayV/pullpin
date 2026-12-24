import tempfile
import unittest
from pathlib import Path

from pullpin.removals import Removal, UnsupportedRemoval, build_removal


class SecretRemovalTest(unittest.TestCase):
    def test_takes_the_variable_away_and_leaves_the_rest(self):
        removal = build_removal({"name": "signing key", "kind": "secret", "variable": "SIGNING_KEY"}, Path("/unused"))
        env = {"SIGNING_KEY": "k", "PATH": "/bin"}
        self.assertEqual(removal.apply(env), {"PATH": "/bin"})
        self.assertEqual(env["SIGNING_KEY"], "k", "the original environment must not change")

    def test_is_proven_without_a_proof_command_because_we_control_the_environment(self):
        removal = build_removal({"name": "k", "kind": "secret", "variable": "K"}, Path("/unused"))
        self.assertTrue(removal.self_proving)


class AlgorithmRemovalTest(unittest.TestCase):
    def build(self, algorithm):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return build_removal({"name": "x", "kind": "tls-signature", "algorithm": algorithm}, Path(folder.name))

    def allowed(self, removal):
        config = Path(removal.apply({})["OPENSSL_CONF"]).read_text()
        return next(line for line in config.splitlines() if line.startswith("SignatureAlgorithms"))

    def test_removing_rsa_keeps_elliptic_curves(self):
        line = self.allowed(self.build("RSA"))
        self.assertNotIn("RSA", line)
        self.assertIn("ECDSA+SHA256", line)

    def test_removing_elliptic_curves_keeps_rsa(self):
        line = self.allowed(self.build("ECDSA"))
        self.assertNotIn("ECDSA", line)
        self.assertIn("RSA-PSS+SHA256", line)

    def test_needs_separate_proof_because_a_program_may_ignore_openssl(self):
        self.assertFalse(self.build("RSA").self_proving)

    def test_unknown_algorithm_is_refused(self):
        with self.assertRaises(UnsupportedRemoval):
            self.build("ROT13")


class ScopeTest(unittest.TestCase):
    def test_applies_to_everything_unless_told_otherwise(self):
        everything = build_removal({"name": "k", "kind": "secret", "variable": "K"}, Path("/unused"))
        only_orders = build_removal({"name": "k", "kind": "secret", "variable": "K", "applies_to": ["orders"]}, Path("/unused"))
        self.assertTrue(everything.covers("billing"))
        self.assertTrue(only_orders.covers("orders"))
        self.assertFalse(only_orders.covers("billing"))

    def test_unknown_kind_is_refused(self):
        with self.assertRaises(UnsupportedRemoval):
            build_removal({"name": "k", "kind": "gravity"}, Path("/unused"))

    def test_carries_the_proof_command(self):
        removal = build_removal({"name": "k", "kind": "secret", "variable": "K", "proof": ["true"]}, Path("/unused"))
        self.assertIsInstance(removal, Removal)
        self.assertEqual(removal.proof, ["true"])
