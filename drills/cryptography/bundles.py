"""A shop's back office that uses Python's cryptography package. Usage: bundles.py COMMAND

Customers send their certificate in a bundle locked with a password (a .p12 file). Obsolete locks,
such as 40-bit RC2, can be broken by anyone, so the shop wants them refused. It also stores keys of its own.

The package isn't part of Pullpin. It lives in a separate environment inside this project:

  python3 -m venv .venv && .venv/bin/pip install cryptography==51.0.1
"""

import hashlib
import os
import ssl
import subprocess
import sys
from pathlib import Path

WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
LIBRARY = Path(__file__).absolute().parents[2] / ".venv" / "bin" / "python"
RULES = WORLD / "rules.cnf"
PASSWORD = "bundle-pw"
REFUSED = 3

# The shop's own programs. They run with the package, everything else here without it.
OPEN = """
import sys
from cryptography.hazmat.primitives.serialization import Encoding, pkcs12
try:
    key, certificate, _ = pkcs12.load_key_and_certificates(open(sys.argv[1], "rb").read(), sys.argv[2].encode())
except ValueError as problem:
    print(problem)
    sys.exit(3)
print(certificate.public_bytes(Encoding.PEM).decode())
"""
STORE = """
import os, sys
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, Encoding, PrivateFormat
try:
    lock = BestAvailableEncryption(os.environ.get("KEY_PASSWORD", "").encode())
except ValueError as problem:
    print(problem)
    sys.exit(3)
key = ed25519.Ed25519PrivateKey.generate()
open(sys.argv[1], "wb").write(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, lock))
"""


def openssl(*arguments):
    return subprocess.run(["openssl", *arguments], cwd=SHARED, capture_output=True, text=True)


def must(result):
    if result.returncode:
        sys.exit(result.stderr[-300:])
    return result


def setup():
    """One certificate in two bundles: one with today's lock, one with a lock from the nineties."""
    must(openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=customer", "-keyout", "customer.key", "-out", "customer.pem"))
    make = ["pkcs12", "-export", "-inkey", "customer.key", "-in", "customer.pem", "-passout", f"pass:{PASSWORD}"]
    must(openssl(*make, "-certpbe", "AES-256-CBC", "-keypbe", "AES-256-CBC", "-out", "modern.p12"))
    obsolete = [*make, "-certpbe", "PBE-SHA1-RC2-40", "-keypbe", "PBE-SHA1-3DES", "-out", "obsolete.p12"]
    if openssl(*obsolete, "-legacy").returncode:
        must(openssl(*obsolete))  # LibreSSL doesn't know the word -legacy, and doesn't need it
    look = ["pkcs12", "-in", "obsolete.p12", "-info", "-noout", "-passin", f"pass:{PASSWORD}"]
    seen = openssl(*look, "-legacy")
    seen = seen if seen.returncode == 0 else must(openssl(*look))
    if "40BitRC2" not in seen.stdout + seen.stderr:
        sys.exit("the obsolete bundle isn't locked with 40-bit RC2, so there is nothing to test")


def prepare():
    RULES.write_text("openssl_conf = shop\n[shop]\nalg_section = rules\n[rules]\ndefault_properties = provider!=legacy\n")


def library(how, program, *words):
    """Run one of the shop's programs. With "file", it is told where the rules are, as a start script would."""
    env = os.environ | ({"OPENSSL_CONF": str(RULES)} if how == "file" else {})
    return subprocess.run([LIBRARY, "-c", program, *words], env=env, capture_output=True, text=True)


def ask(how, bundle):
    result = library(how, OPEN, SHARED / f"{bundle}.p12", PASSWORD)
    if result.returncode not in (0, REFUSED):
        sys.exit((result.stderr.strip().splitlines() or ["no answer"])[-1][:300])
    return result


def open_modern(how):
    result = ask(how, "modern")
    if result.returncode:
        sys.exit(result.stdout.strip())
    (WORLD / "opened.pem").write_text(result.stdout)


def opened():
    """The right certificate came out. Compared without the package."""
    def fingerprint(path):
        return hashlib.sha256(ssl.PEM_cert_to_DER_cert(path.read_text().strip())).hexdigest()

    if not (WORLD / "opened.pem").exists() or fingerprint(WORLD / "opened.pem") != fingerprint(SHARED / "customer.pem"):
        sys.exit(3)


def refuses_obsolete(how):
    """The same password and the same certificate. Only the lock differs, so only the lock can be the reason."""
    if ask(how, "modern").returncode:
        sys.exit("it refuses modern bundles as well, so a refusal says nothing about obsolete ones")
    if ask(how, "obsolete").returncode == 0:
        print("it opened a bundle locked with obsolete encryption (40-bit RC2)")
        sys.exit(3)


def store():
    result = library("variable", STORE, WORLD / "stored.pem")
    if result.returncode:
        sys.exit((result.stdout + result.stderr).strip()[-300:])


def stored():
    sys.exit(0 if (WORLD / "stored.pem").exists() else 3)


def stored_locked():
    if not (WORLD / "stored.pem").exists():
        print("no key was stored")
        sys.exit(76)
    text = (WORLD / "stored.pem").read_text()
    if "BEGIN PRIVATE KEY" in text:
        print("the key was stored without a password")
        sys.exit(3)
    if "BEGIN ENCRYPTED PRIVATE KEY" not in text:
        sys.exit("can't tell what was stored")


def version():
    print(must(subprocess.run([LIBRARY, "-c", "import cryptography; from cryptography.hazmat.backends.openssl import backend; "
                               "print(cryptography.__version__, '(own ' + ' '.join(backend.openssl_version_text().split()[:2]) + ')')"], capture_output=True, text=True)).stdout.strip())


def installed():
    sys.exit(0 if LIBRARY.exists() and subprocess.run([LIBRARY, "-c", "import cryptography"], capture_output=True).returncode == 0 else 1)


globals()[sys.argv[1]](*sys.argv[2:])
