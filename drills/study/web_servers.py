"""Study cases 16, 17, 19 and 20: Apache, and two tiny servers that check a token.
Usage: web_servers.py COMMAND

Everything runs in a temporary folder. The system's Apache settings are never read or changed.
"""

import http.client
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

PAGE, TOKEN = "members-only-page", "lab-token"
WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
MODULES = next((m for m in map(Path, ["/usr/libexec/apache2", "/usr/lib/apache2/modules"]) if m.exists()), None)
HTTPD = shutil.which("httpd") or shutil.which("apache2")
APACHE = """
ServerRoot {world}
ServerName localhost
Listen 127.0.0.1:{port}
Listen [::1]:{port}
PidFile {world}/httpd.pid
ErrorLog {world}/errors.log
Mutex file:{world} default
{modules}
DocumentRoot {world}/site
{rest}
"""
ONLY_ONE_ADDRESS = "<Directory {world}/site>\n    Require ip 127.0.0.1\n</Directory>\n"
TLS = "SSLEngine on\nSSLCertificateFile {world}/server.crt\nSSLCertificateKeyFile {world}/server.key\n<Directory {world}/site>\n    Require all granted\n</Directory>\n"
# Written the way short tutorials often do it. What matters is the last comparison.
NODE = """require('http').createServer((request, response) => {
  const allowed = request.headers['x-token'] === process.env.API_TOKEN
  response.writeHead(allowed ? 200 : 403).end(allowed ? 'members-only-page' : 'no')
}).listen(+process.argv[1], '127.0.0.1')"""
PYTHON = """import hmac, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        allowed = hmac.compare_digest(self.headers.get('x-token'), os.environ.get('API_TOKEN'))
        self.send_response(200 if allowed else 403)
        self.end_headers()
        self.wfile.write(b'members-only-page' if allowed else b'no')
HTTPServer(('127.0.0.1', int(sys.argv[1])), Handler).serve_forever()"""


def setup():
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-keyout", SHARED / "server.key", "-out", SHARED / "server.crt"],
                   check=True, capture_output=True)


def prepare():
    (WORLD / "site").mkdir()
    (WORLD / "site" / "page.txt").write_text(PAGE)
    (WORLD / "rules.conf").write_text(ONLY_ONE_ADDRESS.format(world=WORLD))
    for name in ("server.key", "server.crt"):
        if (SHARED / name).exists():
            shutil.copy(SHARED / name, WORLD / name)


def serve(kind):
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    if kind in ("node", "python"):
        command = ["node", "-e", NODE, str(port)] if kind == "node" else [sys.executable, "-c", PYTHON, str(port)]
    else:
        names = ["mpm_prefork", "unixd", "authz_core", "authz_host"] + ["ssl"] * (kind == "tls")
        modules = "\n".join(f"<IfModule !mod_{name}.c>\nLoadModule {name}_module {MODULES}/mod_{name}.so\n</IfModule>" for name in names)  # Ubuntu has some built in
        rest = TLS.format(world=WORLD) if kind == "tls" else f"Include {WORLD}/rules.conf"
        (WORLD / "httpd.conf").write_text(APACHE.format(world=WORLD, port=port, modules=modules, rest=rest))
        command = [HTTPD, "-f", WORLD / "httpd.conf", "-D", "FOREGROUND"]
    server = subprocess.Popen(command)
    while True:
        if server.poll() is not None:
            sys.exit(1)  # its own last words are already in the log
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.02)
    (WORLD / "tmp").write_text(str(port))
    (WORLD / "tmp").rename(WORLD / "web.port")
    server.wait()


def port():
    """The file is written once the server answers. Without it nobody got in, so there is nothing to judge: exit code 76."""
    if not (WORLD / "web.port").exists():
        print("the server never got going, so there was nobody to ask")
        sys.exit(76)
    return (WORLD / "web.port").read_text()


def get(address="127.0.0.1", token=None):
    connection = http.client.HTTPConnection(address, int(port()), timeout=5)
    connection.request("GET", "/page.txt", headers={"x-token": token} if token else {})
    return connection.getresponse().read().decode()


def get_over_tls():
    """With curl, because OpenSSL 4.1 and the LibreSSL in Apple's Apache can't agree on TLS 1.3."""
    url = f"https://localhost:{(WORLD / 'tap.port').read_text()}/page.txt"
    result = subprocess.run(["curl", "-q", "-sS", "--cacert", SHARED / "server.crt", url], capture_output=True, text=True, timeout=20)
    return result.stdout or result.stderr


def member_reads(kind):
    answer = get_over_tls() if kind == "tls" else get(token=TOKEN if kind in ("node", "python") else None)
    if answer != PAGE:
        sys.exit(f"the server refused a member: {' '.join(answer.split())[:80]}")
    (WORLD / "read").write_text(answer)


def was_read():
    sys.exit(0 if (WORLD / "read").exists() else 3)


def stranger_is_refused(kind):
    try:
        answer = get(address="::1" if kind == "address" else "127.0.0.1")
    except (http.client.HTTPException, ConnectionError):
        return  # the server hung up: that's a refusal too
    if answer == PAGE:
        print("a stranger could read the members-only page")
        sys.exit(3)


def version(kind):
    if kind == "apache":
        print(subprocess.run([HTTPD, "-v"], capture_output=True, text=True, check=True).stdout.split("Apache/")[1].split()[0])
    else:
        print(subprocess.run([{"node": "node"}.get(kind, sys.executable), "--version"], capture_output=True, text=True, check=True).stdout.split()[-1].lstrip("v"))


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
