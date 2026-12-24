"""Make throwaway certificates for the demo: one RSA, one elliptic curve."""

import os
import subprocess

for name, key in {"rsa": ["rsa:2048"], "ec": ["ec", "-pkeyopt", "ec_paramgen_curve:P-256"]}.items():
    base = os.path.join(os.environ["PULLPIN_SHARED"], name)
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", *key, "-nodes", "-days", "2", "-subj", "/CN=localhost",
         "-addext", "subjectAltName=DNS:localhost", "-keyout", base + ".key", "-out", base + ".pem"],
        check=True, capture_output=True)
