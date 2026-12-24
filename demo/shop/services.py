"""The shop's services. Usage: services.py NAME

Each one writes what it receives into its world, so checks can look for it later.
"""

import hashlib
import hmac
import os
import ssl
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

WORLD, SHARED = Path(os.environ["PULLPIN_WORLD"]), Path(os.environ["PULLPIN_SHARED"])
CERTIFICATE = {"billing": "rsa", "stock": "rsa", "backup": "rsa", "catalogue": "ec"}
name = sys.argv[1]


def genuine(order: bytes, signature: str) -> bool:
    key = os.environ.get("SIGNING_KEY")
    if not key:
        return True  # planted bug: with no key configured, every order is trusted
    return hmac.compare_digest(hmac.new(key.encode(), order, hashlib.sha256).hexdigest(), signature)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if name == "orders" and not genuine(body, self.headers.get("Signature", "")):
            return self.reply(403)
        with (WORLD / f"{name}.received").open("ab") as received:
            received.write(body + b"\n")
        self.reply(200)

    def reply(self, code):
        self.send_response(code)
        self.end_headers()

    def log_message(self, *_):
        pass


server = HTTPServer(("127.0.0.1", 0), Handler)
if name in CERTIFICATE:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    base = SHARED / CERTIFICATE[name]
    context.load_cert_chain(f"{base}.pem", f"{base}.key")
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)

port_file = WORLD / f"{name}.port"
port_file.with_suffix(".tmp").write_text(str(server.server_port))
port_file.with_suffix(".tmp").rename(port_file)
server.serve_forever()
