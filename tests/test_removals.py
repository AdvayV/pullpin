import json
import os
import ssl
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pullpin.removals import Removal, UnsupportedRemoval, build_removal

HANDSHAKE = """
import ssl, sys
certificate, key = sys.argv[1:]
server_side, client_side = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), ssl.create_default_context(cafile=certificate)
server_side.load_cert_chain(certificate, key)
there, back = ssl.MemoryBIO(), ssl.MemoryBIO()
waiting = [client_side.wrap_bio(back, there, server_hostname="localhost"), server_side.wrap_bio(there, back, server_side=True)]
for side in waiting * 5:  # one more each, below, must find nothing left to do
    try:
        side.do_handshake()
    except ssl.SSLWantReadError:
        pass
    except ssl.SSLError as refused:
        sys.exit(3 if refused.reason in ("NO_SUITABLE_SIGNATURE_ALGORITHM", "NO_SHARED_CIPHER") else f"not about the signature: {refused}")
for side in waiting:
    side.do_handshake()
"""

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
        return "\n".join(line for line in config.splitlines() if "SignatureAlgorithms" in line)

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


class RealHandshakeTest(unittest.TestCase):
    """Names in a settings file prove nothing: one that OpenSSL can't read makes it ignore the line, without a word."""

    KEYS = {"RSA": ["rsa:2048"], "RSA, PSS only": ["rsa-pss", "-pkeyopt", "rsa_keygen_bits:2048"], "ECDSA": ["ec", "-pkeyopt", "ec_paramgen_curve:P-256"],
            "ECDSA, brainpool": ["ec", "-pkeyopt", "ec_paramgen_curve:brainpoolP256r1"], "EdDSA": ["ed25519"]}

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="pullpin-test-")
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        for name, how in cls.KEYS.items():
            subprocess.run(["openssl", "req", "-x509", "-newkey", *how, "-nodes", "-days", "2", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                            "-keyout", cls.folder / f"{name}.key", "-out", cls.folder / f"{name}.pem"], check=True, capture_output=True)

    def connects(self, name, env):
        command = [sys.executable, "-c", HANDSHAKE, self.folder / f"{name}.pem", self.folder / f"{name}.key"]
        ran = subprocess.run(command, env=os.environ | env, capture_output=True, text=True)
        self.assertIn(ran.returncode, (0, 3), ran.stderr)
        return ran.returncode == 0

    def check_each_family(self, change=lambda settings: settings):
        possible = [name for name in self.KEYS if self.connects(name, {"OPENSSL_CONF": os.devnull})]
        for gone in ("RSA", "ECDSA", "EdDSA", "ML-DSA"):
            env = build_removal({"name": "x", "kind": "tls-signature", "algorithm": gone}, self.folder).apply({})
            settings = Path(env["OPENSSL_CONF"])
            settings.write_text(change(settings.read_text()))
            for name in possible:
                with self.subTest(f"{name} certificate without {gone}"):
                    self.assertEqual(self.connects(name, env), name.partition(",")[0] != gone)

    def test_everything_connects_before_anything_is_removed(self):
        for name in self.KEYS:
            if name == "ECDSA, brainpool" and ssl.OPENSSL_VERSION_INFO < (3, 2):
                continue  # these versions can't use it by themselves
            self.assertTrue(self.connects(name, {"OPENSSL_CONF": os.devnull}), name)

    def test_exactly_the_chosen_family_stops_working(self):
        self.check_each_family()

    def test_signatures_that_belong_to_no_family_stay(self):
        if ssl.OPENSSL_VERSION_INFO < (4, 1):
            self.skipTest("only OpenSSL 4.1 uses these signatures by itself")
        for name, how in {"SLH-DSA": "slh-dsa-sha2-128f", "SM2": "sm2"}.items():
            subprocess.run(["openssl", "req", "-x509", "-newkey", how, "-nodes", "-days", "2", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                            "-keyout", self.folder / f"{name}.key", "-out", self.folder / f"{name}.pem"], check=True, capture_output=True)
            for gone in ("RSA", "ECDSA", "EdDSA", "ML-DSA"):
                with self.subTest(f"{name} certificate without {gone}"):
                    self.assertTrue(self.connects(name, build_removal({"name": "x", "kind": "tls-signature", "algorithm": gone}, self.folder).apply({})))

    def test_also_with_an_openssl_that_refuses_the_question_mark(self):
        """Before version 3.3 it did, as in Ubuntu 24.04. A name that no version knows makes a new OpenSSL behave like 3.2."""
        self.check_each_family(lambda settings: settings.replace("?", "unheard-of-"))

    def test_the_line_for_the_oldest_versions_keeps_every_other_family_too(self):
        env = build_removal({"name": "x", "kind": "tls-signature", "algorithm": "EdDSA"}, self.folder).apply({})
        [first, *_] = [line for line in Path(env["OPENSSL_CONF"]).read_text().splitlines() if "SignatureAlgorithms" in line]
        Path(env["OPENSSL_CONF"]).write_text("openssl_conf = a\n[a]\nssl_conf = b\n[b]\nsystem_default = c\n[c]\n" + first)
        for name, connects in {"RSA": True, "RSA, PSS only": True, "ECDSA": True, "EdDSA": False}.items():
            self.assertEqual(self.connects(name, env), connects, name)


class FileRemovalTest(unittest.TestCase):
    def build(self, path, **extra):
        return build_removal({"name": "f", "kind": "file", "path": path, **extra}, Path("/unused"))

    def world(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name)

    def test_deletes_the_file_from_the_test_copy(self):
        world = self.world()
        (world / "data").mkdir()
        (world / "data" / "key.pem").write_text("k")
        (world / "data" / "cert.pem").write_text("c")
        self.build("data/key.pem").alter(world)
        self.assertEqual([path.name for path in (world / "data").iterdir()], ["cert.pem"])

    def test_refuses_when_there_is_nothing_to_delete(self):
        with self.assertRaisesRegex(UnsupportedRemoval, "missing.pem"):
            self.build("missing.pem").alter(self.world())

    def test_can_never_reach_outside_the_test_copy(self):
        for path in ("/etc/hosts", "../key.pem", "data/../../key.pem"):
            with self.subTest(path), self.assertRaises(UnsupportedRemoval):
                self.build(path)

    def test_does_not_follow_a_link_out_of_the_test_copy(self):
        world, outside = self.world(), self.world()
        (outside / "real.pem").write_text("k")
        (world / "data").symlink_to(outside)
        with self.assertRaises(UnsupportedRemoval):
            self.build("data/real.pem").alter(world)
        self.assertTrue((outside / "real.pem").exists())

    def test_cannot_be_limited_to_one_program_because_all_share_the_copy(self):
        with self.assertRaises(UnsupportedRemoval):
            self.build("key.pem", applies_to=["db"])

    def test_proves_itself_because_a_missing_file_is_refused(self):
        self.assertTrue(self.build("key.pem").self_proving)


class ToolRemovalTest(unittest.TestCase):
    def build(self, **extra):
        return build_removal({"name": "t", "kind": "tool", "server": "desk", "tool": "refund", **extra}, Path("/unused"))

    def test_tells_the_relay_which_tool_and_how(self):
        for how in ("hidden", "refused"):
            rules = json.loads(self.build(how=how).apply({})["PULLPIN_RULES"])
            self.assertEqual(rules, [{"server": "desk", "tool": "refund", "how": how}])

    def test_can_mean_one_single_use(self):
        self.assertEqual(json.loads(self.build(how="refused", use=2).apply({})["PULLPIN_RULES"])[0]["use"], 2)
        with self.assertRaises(UnsupportedRemoval):
            self.build(how="hidden", use=2)  # a tool can't be missing from the list only sometimes

    def test_must_leave_evidence_that_it_happened(self):
        self.assertEqual(self.build(how="hidden").evidence, "desk.removed")

    def test_unknown_way_is_refused(self):
        with self.assertRaises(UnsupportedRemoval):
            self.build(how="politely")


class LimitTest(unittest.TestCase):
    def rule(self, **extra):
        spec = {"name": "l", "kind": "limit", "server": "desk", "tool": "refund", "input": "amount", **extra}
        return json.loads(build_removal(spec, Path("/unused")).apply({})["PULLPIN_RULES"])[0]

    def test_describes_the_limit_to_the_relay(self):
        self.assertEqual(self.rule(most=50), {"server": "desk", "tool": "refund", "input": "amount", "how": "limited", "most": 50})
        self.assertEqual(self.rule(only=["a"])["only"], ["a"])

    def test_needs_exactly_one_kind_of_limit(self):
        self.assertEqual(self.rule(most=50, least=-5)["least"], -5)
        for extra in ({}, {"most": 1, "only": [1]}, {"least": 1}, {"least": 1, "only": [1]}, {"least": 9, "most": 5}, {"most": -5}):
            with self.subTest(extra), self.assertRaises(UnsupportedRemoval):
                self.rule(**extra)


class PostQuantumTest(unittest.TestCase):
    def test_reaches_openssl_go_and_java(self):
        with tempfile.TemporaryDirectory() as folder:
            env = build_removal({"name": "pq", "kind": "post-quantum"}, Path(folder)).apply({"GODEBUG": "x=1"})
            groups = next(line for line in Path(env["OPENSSL_CONF"]).read_text().splitlines() if line.startswith("Groups"))
        self.assertNotIn("MLKEM", groups)
        self.assertIn("tlsmlkem=0", env["GODEBUG"])
        self.assertNotIn("MLKEM", env["JAVA_TOOL_OPTIONS"])
        self.assertIn("namedGroups", env["JAVA_TOOL_OPTIONS"])

    def test_your_own_java_and_go_settings_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            for spec in ({"kind": "post-quantum"}, {"kind": "tls-signature", "algorithm": "RSA"}):
                env = build_removal({"name": "x"} | spec, Path(folder)).apply({"JAVA_TOOL_OPTIONS": "-Dmine=1", "GODEBUG": "mine=1"})
                self.assertTrue(env["JAVA_TOOL_OPTIONS"].startswith("-Dmine=1 -D"))
                self.assertTrue(env["GODEBUG"].startswith("mine=1"))

    def test_java_keeps_refusing_what_it_refused_before(self):
        """The file replaces Java's own list, so it has to repeat it. Otherwise weak methods come back."""
        with tempfile.TemporaryDirectory() as folder:
            env = build_removal({"name": "x", "kind": "tls-signature", "algorithm": "EdDSA"}, Path(folder)).apply({})
            text = Path(env["JAVA_TOOL_OPTIONS"].split("=", 1)[1]).read_text()
        for weak in ("3DES_EDE_CBC", "anon", "NULL", "DH keySize < 1024", "TLS_RSA_*", "RSA keySize < 1024", "SHA1 jdkCA & usage TLSServer"):
            self.assertIn(weak, text)

    def test_only_the_chosen_family_of_signatures_goes(self):
        families = {"RSA": "rsa_pss_pss_sha256", "ECDSA": "ECDSA+SHA256", "EdDSA": "ed25519", "ML-DSA": "mldsa65"}
        brainpool = "ecdsa_brainpoolP256r1tls13_sha256"
        with tempfile.TemporaryDirectory() as folder:
            for gone in families:
                env = build_removal({"name": "x", "kind": "tls-signature", "algorithm": gone}, Path(folder)).apply({})
                line = Path(env["OPENSSL_CONF"]).read_text()
                (self.assertNotIn if gone == "ECDSA" else self.assertIn)(brainpool, line, f"without {gone}")
                for family, name in families.items():
                    (self.assertNotIn if family == gone else self.assertIn)(name, line, f"without {gone}")

    def test_removing_a_signature_reaches_java_too(self):
        with tempfile.TemporaryDirectory() as folder:
            env = build_removal({"name": "x", "kind": "tls-signature", "algorithm": "RSA"}, Path(folder)).apply({})
            settings = Path(env["JAVA_TOOL_OPTIONS"].split("=", 1)[1]).read_text()
        self.assertIn("RSASSA-PSS", settings)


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

    def test_carries_what_it_is_meant_to_prevent(self):
        removal = build_removal({"name": "k", "kind": "secret", "variable": "K", "prevents": ["check"]}, Path("/unused"))
        self.assertEqual(removal.prevents, ["check"])

    def test_carries_the_proof_command(self):
        removal = build_removal({"name": "k", "kind": "secret", "variable": "K", "proof": ["true"]}, Path("/unused"))
        self.assertIsInstance(removal, Removal)
        self.assertEqual(removal.proof, ["true"])
