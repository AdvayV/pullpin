"""Study cases 4 to 11: more programs that download over TLS. Usage: tls_clients.py COMMAND [CLIENT]

It uses the servers from drills/https-clients. Your own settings for these programs are
never read.
"""

import os
import re
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "https-clients"))
import lab  # noqa: E402

WORLD, PAGE = lab.WORLD, lab.PAGE
RUBY = "require 'net/http'; u = URI(ARGV[0]); h = Net::HTTP.new(u.host, u.port); h.use_ssl = true; r = h.get(u.path); abort(r.code) unless r.code == '200'; print r.body"
PERL = "use HTTP::Tiny; my $r = HTTP::Tiny->new(timeout => 10)->get($ARGV[0]); die \"$r->{status} $r->{content}\" unless $r->{success}; print $r->{content}"


def setup():
    """The lab's servers, plus a tiny package index for uv and pip."""
    lab.setup()
    index = lab.SHARED / "site" / "simple" / "price-list"
    index.mkdir(parents=True)
    wheel, info = index / "price_list-1.0-py3-none-any.whl", "price_list-1.0.dist-info"
    files = {"price_list.py": f"PAGE = '{PAGE}'\n", f"{info}/METADATA": "Metadata-Version: 2.1\nName: price-list\nVersion: 1.0\n",
             f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: lab\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    files[f"{info}/RECORD"] = "".join(f"{name},,\n" for name in [*files, f"{info}/RECORD"])
    with zipfile.ZipFile(wheel, "w") as made:
        for name, text in files.items():
            made.writestr(name, text)
    (index / "index.html").write_text(f'<!DOCTYPE html><html><body><a href="{wheel.name}">{wheel.name}</a></body></html>')


def serve_redis(name):
    """A Redis server that only speaks TLS, with the lab's certificates."""
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    shared = lab.SHARED
    server = subprocess.Popen(["redis-server", "--port", "0", "--tls-port", str(port), "--bind", "127.0.0.1", "--save", "", "--dir", str(WORLD),
                               "--tls-cert-file", shared / f"{name}.pem", "--tls-key-file", shared / f"{name}.key",
                               "--tls-ca-cert-file", shared / f"{name}-ca.pem", "--tls-auth-clients", "no"], stdout=subprocess.DEVNULL)
    while server.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.02)
    else:
        sys.exit("redis-server refused to start")
    (WORLD / f"{name}.tmp").write_text(str(port))
    (WORLD / f"{name}.tmp").rename(WORLD / f"{name}.port")
    server.wait()


def ask(client, server):
    """Run one client against one server: did it get the page?"""
    port = (WORLD / f"{server}.port").read_text()
    url, trust = f"https://localhost:{port}", str(WORLD / "trusted.pem")
    keep = {key: value for key, value in os.environ.items() if not key.startswith(("PIP_", "UV_", "RUBY", "PERL"))}
    env = keep | {"HOME": str(WORLD), "XDG_CONFIG_HOME": str(WORLD), "XDG_CACHE_HOME": str(WORLD / "cache")}
    got = WORLD / f"got-{server}"
    if client in ("uv", "perl"):
        env["SSL_CERT_FILE"] = trust
    if client == "ruby" and "RUBY_TRUST" in os.environ:
        env["SSL_CERT_FILE"] = trust
    command = {
        "uv": ["uv", "--no-config", "--no-cache", "pip", "compile", "-", "--no-progress", "--index-url", f"{url}/simple/"],
        "pip": [sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir", "--cert", trust, "--retries", "0",
                "download", "--no-deps", "-d", str(got), "--index-url", f"{url}/simple/", "price-list"],
        "ruby": ["/usr/bin/ruby", "-e", RUBY, f"{url}/page.txt"],
        "perl": ["/usr/bin/perl", "-e", PERL, f"{url}/page.txt"],
        "s_client": ["openssl", "s_client", "-quiet", "-connect", f"localhost:{port}", "-servername", "localhost", "-CAfile", trust],
        "redis-cli": ["redis-cli", "-h", "localhost", "-p", port, "--tls", "--cacert", trust, "ECHO", PAGE],
    }[client]
    said = {"uv": "price-list\n", "s_client": "GET /page.txt HTTP/1.0\r\n\r\n"}.get(client)
    result = subprocess.run(command, input=said, env=env, capture_output=True, text=True, timeout=30)
    found = {"uv": "price-list==1.0" in result.stdout, "pip": got.exists() and any(got.iterdir())}.get(client, PAGE in result.stdout)
    lines = [line for line in result.stderr.strip().splitlines() if line.strip()] or [result.stdout.strip()[-200:] or "failed without saying why"]
    return found, next((line for line in lines if "rror" in line or "erify" in line), lines[-1])[:300]


def fetch(client):
    found, why = ask(client, "tap")
    if not found:
        sys.exit(why)
    (WORLD / "downloaded").write_text(PAGE)


def fetched(_):
    sys.exit(0 if (WORLD / "downloaded").exists() else 3)


def refuses_impostor(client):
    if ask(client, "impostor")[0]:
        print(f"{client} accepted a server with an untrusted certificate")
        sys.exit(3)


def version(client):
    ask_version = {"uv": ["uv", "--version"], "pip": [sys.executable, "-m", "pip", "--version"], "ruby": ["/usr/bin/ruby", "-e", "print RUBY_VERSION"],
                   "perl": ["/usr/bin/perl", "-e", "printf '%vd', $^V"], "s_client": ["openssl", "version"], "redis-cli": ["redis-cli", "--version"]}[client]
    print(re.search(r"\d+(\.\d+)+", subprocess.run(ask_version, capture_output=True, text=True, check=True).stdout).group())


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
