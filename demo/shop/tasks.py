"""The shop's everyday jobs. Usage: tasks.py NAME

Three of them handle failure badly, in ways real programs do.
"""

import hashlib
import hmac
import os
import ssl
import sys
import urllib.request
from pathlib import Path

WORLD, SHARED = Path(os.environ["PULLPIN_WORLD"]), Path(os.environ["PULLPIN_SHARED"])


def send(service, body, certificate=None, headers={}):
    port = (WORLD / f"{service}.port").read_text()
    scheme, context = "http", None
    if certificate:
        scheme, context = "https", ssl.create_default_context(cafile=SHARED / f"{certificate}.pem")
    request = urllib.request.Request(f"{scheme}://localhost:{port}/", data=body, headers=headers)
    urllib.request.urlopen(request, timeout=5, context=context).close()


def payment():
    send("billing", b"charge 20", "rsa")


def catalogue():
    send("catalogue", b"list items", "ec")


def stock():
    try:
        send("stock", b"3 lamps left", "rsa")
    except OSError as problem:
        print("warning: will retry tomorrow:", problem)  # planted bug: still exits with success


def backup():
    try:
        send("backup", b"customer list", "rsa")
    except OSError:
        send("backup-plain", b"customer list")  # planted bug: falls back to no encryption


def order():
    body = b"one lamp"
    signature = hmac.new(os.environ["SIGNING_KEY"].encode(), body, hashlib.sha256).hexdigest()
    send("orders", body, headers={"Signature": signature})


{"payment": payment, "catalogue": catalogue, "stock": stock, "backup": backup, "order": order}[sys.argv[1]]()
