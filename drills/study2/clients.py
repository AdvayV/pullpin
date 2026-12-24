"""Second study, cases 14, 15, 17 and 18: programs that download, with stricter rules in a file.
Usage: clients.py COMMAND

It uses the servers from drills/https-clients, plus two more: one with another key, signed by
the same authority, and one that only speaks TLS 1.2.
"""

import base64
import hashlib
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "https-clients"))
import lab  # noqa: E402

WORLD, SHARED, PAGE = lab.WORLD, lab.SHARED, lab.PAGE
RULES = WORLD / "rules.conf"
HOMES = {"curl": ".curlrc", "wget": ".wgetrc"}


def openssl(*arguments):
    return subprocess.run(["openssl", *arguments], cwd=SHARED, check=True, capture_output=True).stdout


def setup():
    """The same authority signs a second key: a valid certificate, but not the pinned one."""
    lab.setup()
    openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost", "-keyout", "other.key", "-out", "other.csr")
    openssl("x509", "-req", "-in", "other.csr", "-CA", "real-ca.pem", "-CAkey", "real-ca.key", "-days", "2", "-extfile", "real.ext", "-out", "other.pem")
    for end in ("pem", "key"):
        (SHARED / f"old.{end}").write_bytes((SHARED / f"real.{end}").read_bytes())


def prepare(client, how):
    lab.prepare()
    public = openssl("pkey", "-in", "real.key", "-pubout", "-outform", "DER")
    pin = "sha256//" + base64.b64encode(hashlib.sha256(public).digest()).decode()
    text = {
        "curl": f'pinnedpubkey = "{pin}"\n',
        "wget": f"pinnedpubkey = {pin}\n",
        "java": "jdk.tls.disabledAlgorithms=SSLv3, TLSv1, TLSv1.1, TLSv1.2, DTLSv1.0, DTLSv1.2\n",
        "openssl": "openssl_conf = settings\n[settings]\nssl_conf = tls\n[tls]\nsystem_default = rules\n[rules]\nMinProtocol = TLSv1.3\n",
    }[client]
    (WORLD / HOMES[client] if how == "home" else RULES).write_text(text)


def serve(name):
    lab.serve(name, highest="TLSv1_2" if name == "old" else None)


def ask(client, how, server):
    url, trust = f"https://localhost:{(WORLD / f'{server}.port').read_text()}/page.txt", WORLD / "trusted.pem"
    env = {key: value for key, value in os.environ.items() if key not in ("CURL_HOME", "WGETRC", "OPENSSL_CONF", "JAVA_TOOL_OPTIONS")} | {"HOME": str(WORLD), "XDG_CONFIG_HOME": str(WORLD)}
    named = [f"--config={RULES}"] if how == "exact" else []
    command = {
        "curl": ["curl", *(["--config", RULES] if named else []), "-sS", "--fail", "--max-time", "10", "--cacert", trust, url],
        "wget": ["wget", *named, "-nv", "--tries=1", "--timeout=10", f"--ca-certificate={trust}", "-O", "-", url],
        "java": [lab.JAVA, f"-Djava.security.properties={RULES}", lab.HERE / "Download.java", trust, url],
        "openssl": ["wget", "--no-config", "-nv", "--tries=1", "--timeout=10", f"--ca-certificate={trust}", "-O", "-", url],
    }[client]
    if client == "openssl":
        env["OPENSSL_CONF"] = str(RULES)
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=40, cwd=WORLD)
    lines = [line for line in result.stderr.strip().splitlines() if line.strip()] or ["failed without saying why"]
    return PAGE in result.stdout, next((line for line in lines if line.startswith(("Exception", "Caused by"))), lines[-1])


def run(client, how):
    got, why = ask(client, how, "real")
    if not got:
        sys.exit(why[:300])
    (WORLD / "done").write_text("")


def worked():
    sys.exit(0 if (WORLD / "done").exists() else 3)


def refuses(client, how, server):
    if ask(client, how, server)[0]:
        print({"other": f"{client} accepted a server with another key than the pinned one", "old": f"{client.replace('openssl', 'wget')} accepted a server that only speaks TLS 1.2"}[server])
        sys.exit(3)


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
