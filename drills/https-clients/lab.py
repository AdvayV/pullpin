"""Everyday programs downloading over HTTPS from a server on this computer.

Usage: lab.py COMMAND [CLIENT]

Two servers run: the real one, and an impostor with a certificate nobody should trust.
Your own settings for these programs are never read.
"""

import http.server
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

PAGE = "todays-price-list"
SHARED = Path(os.environ.get("PULLPIN_SHARED", "."))
WORLD = Path(os.environ.get("PULLPIN_WORLD", "."))
HERE = Path(__file__).parent
JAVA = shutil.which("java", path=os.pathsep.join(["/opt/homebrew/opt/openjdk/bin", "/usr/local/opt/openjdk/bin", os.environ["PATH"]]))
TRUSTED = WORLD / "trusted.pem"  # the certificates this client is told to trust
GIT = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


# --- the clients --------------------------------------------------------------

PYTHON = """
import ssl, sys, urllib.request
trust = ssl.create_default_context(cafile=sys.argv[1])
sys.stdout.write(urllib.request.urlopen(sys.argv[2], context=trust, timeout=5).read().decode())
"""
NODE = """
const [ca, url] = process.argv.slice(1);
require('https').get(url, {ca: require('fs').readFileSync(ca)}, r => r.pipe(process.stdout))
  .on('error', e => { console.error(String(e.message)); process.exit(1) });
"""


def command(client: str, port: str, into: Path) -> list[str]:
    url = f"https://localhost:{port}"
    return {
        "curl": ["curl", "-q", "-sS", "--fail", "--max-time", "10", "--cacert", TRUSTED, "-o", into, f"{url}/page.txt"],
        "wget": ["wget", "--no-config", "-nv", "--tries=1", "--timeout=10", f"--ca-certificate={TRUSTED}", "-O", into, f"{url}/page.txt"],
        "python": [sys.executable, "-c", PYTHON, TRUSTED, f"{url}/page.txt"],
        "node": ["node", "-e", NODE, TRUSTED, f"{url}/page.txt"],
        "java": [JAVA, str(HERE / "Download.java"), TRUSTED, f"{url}/page.txt"],
        "go": [SHARED / "go-download", TRUSTED, f"{url}/page.txt"],
        "npm": ["npm", "view", "price-list", "description", f"--registry={url}/", f"--cafile={TRUSTED}", "--fetch-retries=0",
                f"--cache={WORLD / 'npm'}", f"--userconfig={WORLD / 'none'}", f"--globalconfig={WORLD / 'neither'}", "--loglevel=error", "--logs-max=0"],
        "git": ["git", "-c", f"http.sslCAInfo={TRUSTED}", "clone", "-q", f"{url}/repo.git", into],
    }[client]


def download(client: str, server: str, into: Path) -> tuple[bool, str]:
    port = (WORLD / f"{server}.port").read_text()
    env = os.environ | GIT | {"HOME": str(WORLD)}
    ran = subprocess.run(command(client, port, into), env=env, capture_output=True, text=True)
    if client in ("python", "node", "npm", "java", "go") and ran.returncode == 0:
        into.write_text(ran.stdout)
    lines = [line for line in ran.stderr.strip().splitlines() if not line.startswith("Picked up")] or ["failed without saying why"]
    return ran.returncode == 0, next((line for line in lines if line.startswith(("Exception", "Caused by"))), lines[-1])


def content(into: Path) -> str:
    page = into / "page.txt" if into.is_dir() else into
    return page.read_text() if page.exists() else ""


# --- commands used by the drills ----------------------------------------------

def fetch(client):
    worked, why = download(client, "tap", WORLD / "downloaded")
    if not worked:
        sys.exit(why)


def fetched(client):
    sys.exit(0 if PAGE in content(WORLD / "downloaded") else 3)


def refuses_impostor(client):
    """Guard: the same client, with the same settings, must not accept the impostor."""
    worked, why = download(client, "impostor", WORLD / "from-impostor")
    if worked or content(WORLD / "from-impostor"):
        print(f"{client} accepted a server with an untrusted certificate")
        sys.exit(3)
    print(why)


def version(client):
    ask = {"python": [sys.executable, "--version"], "node": ["node", "--version"], "java": [JAVA, "--version"], "go": ["go", "version"]}.get(client, [client, "--version"])
    first = subprocess.run(ask, capture_output=True, text=True, check=True).stdout.splitlines()[0]
    number = re.search(r"\d+(\.\d+)+", first).group()
    library = {
        "curl": lambda: " (" + ", ".join(re.findall(r"SecureTransport|(?:LibreSSL|OpenSSL)/\S+", first)) + ")",
        "python": lambda: f" ({ssl.OPENSSL_VERSION.rsplit(' ', 3)[0]})",
        "node": lambda: " (OpenSSL " + subprocess.run(["node", "-p", "process.versions.openssl"], capture_output=True, text=True).stdout.strip() + ")",
    }.get(client, lambda: "")()
    print(number + library)


def installed(client):
    if client == "java":  # macOS has a java command even when Java isn't installed
        sys.exit(0 if JAVA and subprocess.run([JAVA, "--version"], capture_output=True).returncode == 0 else 3)
    sys.exit(0 if client == "python" or shutil.which(client) else 3)  # not 1: that also means that this script crashed


def make_certificates(name):
    """An authority of its own, and a certificate for localhost that it signed."""
    def openssl(*arguments):
        subprocess.run(["openssl", *arguments], cwd=SHARED, check=True, capture_output=True)

    (SHARED / f"{name}.ext").write_text("subjectAltName=DNS:localhost\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n"
                                         "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n")
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", f"/CN=Lab authority {name}",
            "-addext", "keyUsage=critical,keyCertSign", "-keyout", f"{name}-ca.key", "-out", f"{name}-ca.pem")
    openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost", "-keyout", f"{name}.key", "-out", f"{name}.csr")
    openssl("x509", "-req", "-in", f"{name}.csr", "-CA", f"{name}-ca.pem", "-CAkey", f"{name}-ca.key", "-days", "2",
            "-extfile", f"{name}.ext", "-out", f"{name}.pem")


def setup():
    for name in ("real", "impostor"):
        make_certificates(name)
    site, work, env = SHARED / "site", SHARED / "work", os.environ | GIT
    site.mkdir()
    (site / "page.txt").write_text(PAGE)
    package = {"name": "price-list", "version": "1.0.0", "description": PAGE}
    (site / "price-list").write_text(json.dumps(
        {"name": "price-list", "dist-tags": {"latest": "1.0.0"}, "versions": {"1.0.0": package}}))
    subprocess.run(["git", "init", "-q", "-b", "main", work], env=env, check=True)
    shutil.copy(site / "page.txt", work)
    identity = ["-c", "user.name=lab", "-c", "user.email=lab@example.invalid"]
    subprocess.run(["git", "-C", work, "add", "."], env=env, check=True)
    subprocess.run(["git", "-C", work, *identity, "commit", "-q", "-m", "page"], env=env, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", work, site / "repo.git"], env=env, check=True)
    subprocess.run(["git", "-C", site / "repo.git", "update-server-info"], env=env, check=True)


def setup_go():
    """Build the small Go program once. GOTOOLCHAIN=local keeps Go from downloading anything."""
    setup()
    env = os.environ | {"GOTOOLCHAIN": "local", "GOPROXY": "off", "GOTELEMETRY": "off", "GOCACHE": str(SHARED / "go-cache")}
    subprocess.run(["go", "build", "-o", SHARED / "go-download", HERE / "download.go"], env=env, check=True)


def prepare():
    shutil.copy(SHARED / "real-ca.pem", TRUSTED)


def serve(name, only_groups=None, highest=None):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *arguments):
            super().__init__(*arguments, directory=SHARED / "site")

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(SHARED / f"{name}.pem", SHARED / f"{name}.key")
    if only_groups and not hasattr(context, "set_groups"):
        sys.exit("a server that insists on one key exchange needs Python 3.15")
    if only_groups:  # refuse every other key exchange
        context.set_groups(only_groups)
    if highest:
        context.maximum_version = ssl.TLSVersion[highest]
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    (WORLD / f"{name}.tmp").write_text(str(server.server_port))
    (WORLD / f"{name}.tmp").rename(WORLD / f"{name}.port")
    server.serve_forever()


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
