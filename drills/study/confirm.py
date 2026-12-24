"""Confirm the study's FAILS OPEN results a second way: what does the other side say?

Pullpin's guards look from the client's side or at the wire. This script asks the servers
instead, using their own logs, with and without the thing that goes missing.
Usage: PYTHONPATH=src python3 drills/study/confirm.py
"""

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from pullpin.removals import build_removal

HERE = Path(__file__).parent
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("PG")}


class Lab:
    """One world for one confirmation; its servers stop when the block ends."""

    def __init__(self, script, prepare=None):
        self.script, self.prepare_with, self.running = HERE / script, HERE / (prepare or script), []

    def __enter__(self):
        self.folder = tempfile.TemporaryDirectory(prefix="pullpin-")
        self.world, self.shared = Path(self.folder.name) / "world", Path(self.folder.name) / "shared"
        self.world.mkdir(), self.shared.mkdir()
        self.do("setup")
        subprocess.run([sys.executable, self.prepare_with, "prepare"], env=self.env({}), check=True)
        return self

    def env(self, extra):
        return CLEAN | {"PULLPIN_WORLD": str(self.world), "PULLPIN_SHARED": str(self.shared)} | extra

    def do(self, *command, **extra):
        return subprocess.run([sys.executable, self.script, *command], env=self.env(extra), capture_output=True, text=True)

    def serve(self, name, ready, script=None, **extra):
        log = (self.world / f"{name}.said").open("w")
        self.running.append(subprocess.Popen([sys.executable, HERE / (script or self.script), "serve", name], env=self.env(extra),
                                             stdout=log, stderr=log, start_new_session=True))
        while not (self.world / ready).exists():
            time.sleep(0.02)

    def said(self, path, pattern):
        """The last line of a server's log that matches, or None."""
        time.sleep(0.3)  # let the server finish writing
        lines = [line for line in (self.world / path).read_text(errors="replace").splitlines() if re.search(pattern, line)]
        return re.sub(r"^.*?(?=connection auth|Accepted)", "", lines[-1]) if lines else None

    def __exit__(self, *_):
        for process in self.running:
            os.killpg(process.pid, 15)
            process.wait()
        self.folder.cleanup()


def psql_without_the_variable():
    with Lab("databases.py") as lab:
        lab.serve("plain", "plain.port")
        for setting in ({"PGSSLMODE": "require"}, {}):
            lab.do("refuses", "psql", "plain", **setting)
            yield lab.said("plain-run/server.log", "connection authorized.*user=app")


def pg_dump_without_rsa():
    with Lab("databases.py") as lab:
        lab.serve("real", "real.port")
        (lab.world / "tap.port").symlink_to(lab.world / "real.port")
        for extra in ({}, build_removal({"name": "RSA", "kind": "tls-signature", "algorithm": "RSA"}, lab.world).apply({})):
            lab.do("run", "pg_dump", **extra)
            yield lab.said("real-run/server.log", "connection authorized.*user=app")


def pg_dump_without_its_certificate_file():
    with Lab("databases.py") as lab:
        lab.serve("impostor", "impostor.port")
        for step in range(2):
            lab.do("refuses", "pg_dump", "impostor", PGSSLMODE="require", PGSSLROOTCERT="WORLD/trusted.crt")
            yield lab.said("impostor-run/server.log", "connection authorized.*user=app")
            (lab.world / "trusted.crt").unlink(missing_ok=True)


def sftp_without_known_hosts():
    with Lab("ssh_programs.py", prepare="../ssh/lab.py") as lab:
        lab.serve("impostor", "impostor.port", script="../ssh/lab.py")
        (lab.world / "had-list").write_text("")
        for step in range(2):
            lab.do("refuses_impostor", "sftp")
            yield (lab.said("impostor.said", "Accepted publickey") or "").partition(" for ")[0] or None
            (lab.world / "known_hosts").write_text("")


def pip_without_post_quantum():
    """OpenSSL's own test server prints the key exchange it agreed on."""
    with Lab("tls_clients.py", prepare="../https-clients/lab.py") as lab:
        weaker = build_removal({"name": "pq", "kind": "post-quantum"}, lab.world).apply({})
        for step, extra in enumerate(({}, weaker)):
            port, log = str(47310 + os.getpid() % 500 + step), lab.world / f"trace{step}"
            server = subprocess.Popen(["openssl", "s_server", "-accept", f"127.0.0.1:{port}", "-cert", lab.shared / "real.pem", "-key",
                                       lab.shared / "real.key", "-trace", "-www"], stdout=log.open("w"), stderr=subprocess.STDOUT)
            time.sleep(0.5)
            (lab.world / "tap.port").write_text(port)
            lab.do("fetch", "pip", **extra)
            server.terminate()
            server.wait()
            answer = log.read_text(errors="replace").partition("ServerHello")[2]
            chosen = re.search(r"NamedGroup: (\S+)", answer)
            yield f"key exchange {chosen.group(1)}" if chosen else None


def node_without_its_token():
    for extra in ({"API_TOKEN": "lab-token"}, {}):
        with Lab("web_servers.py") as lab:
            lab.serve("node", "web.port", **extra)
            url = f"http://127.0.0.1:{(lab.world / 'web.port').read_text()}/page.txt"
            yield subprocess.run(["curl", "-q", "-s", "-w", " (HTTP %{http_code})", url], capture_output=True, text=True).stdout


CASES = {"1b psql, server that offers no encryption": psql_without_the_variable, "2 pg_dump, real server": pg_dump_without_rsa,
         "3b pg_dump, impostor": pg_dump_without_its_certificate_file, "7 pip, real server": pip_without_post_quantum,
         "12 sftp, impostor": sftp_without_known_hosts, "19 Node, request without a token": node_without_its_token}

if __name__ == "__main__":
    for name, confirm in CASES.items():
        before, after = confirm()
        print(f"{name}\n  nothing missing: {before or 'never let in'}\n  with the thing missing: {after or 'never let in'}")
