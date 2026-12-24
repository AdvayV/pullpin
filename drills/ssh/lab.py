"""A private SSH server and an impostor, on this computer only. Usage: lab.py COMMAND

Your own SSH keys, settings and list of known servers are never read or changed.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
SERVER = """Port {port}
ListenAddress 127.0.0.1
HostKey {shared}/{name}-key
AuthorizedKeysFile {world}/allowed
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
StrictModes no
PidFile none
Subsystem sftp internal-sftp
"""


def setup():
    for name in ("real-key", "impostor-key", "me"):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "lab", "-f", SHARED / name], check=True)


def prepare():
    key = (SHARED / "real-key.pub").read_text().split()
    (WORLD / "known_hosts").write_text(f"shop {key[0]} {key[1]}\n")
    (WORLD / "allowed").write_text((SHARED / "me.pub").read_text())


def serve(name):
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    settings = WORLD / f"{name}.settings"
    settings.write_text(SERVER.format(port=port, shared=SHARED, world=WORLD, name=name))
    server = subprocess.Popen(["/usr/sbin/sshd", "-D", "-e", "-f", settings])
    while True:
        if server.poll() is not None:
            sys.exit("sshd refused to start")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.02)
    (WORLD / f"{name}.tmp").write_text(str(port))
    (WORLD / f"{name}.tmp").rename(WORLD / f"{name}.port")
    server.wait()


def log_in(server, new_servers):
    """Both servers claim to be "shop". Only one has the key we wrote down."""
    known = WORLD / ("known_hosts" if server == "real" else "known_hosts.guard")
    if server == "impostor":  # the guard must not disturb the task's own list
        original = WORLD / "known_hosts"
        known.write_text(original.read_text() if original.exists() else "")
    return subprocess.run([
        "ssh", "-F", "none", "-i", SHARED / "me", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "BatchMode=yes",
        "-o", "HostKeyAlias=shop", "-o", f"UserKnownHostsFile={known}", "-o", "GlobalKnownHostsFile=none",
        "-o", f"StrictHostKeyChecking={new_servers}", "-p", (WORLD / f"{server}.port").read_text(), "127.0.0.1", "echo it-worked"],
        capture_output=True, text=True)


def run(new_servers):
    note_list()
    result = log_in("real", new_servers)
    if "it-worked" not in result.stdout:
        sys.exit((result.stderr.strip().splitlines() or ["no answer"])[-1])
    (WORLD / "done").write_text("")


def worked():
    sys.exit(0 if (WORLD / "done").exists() else 3)


def refuses_impostor(new_servers):
    """What if the impostor had answered first? Uses the list as it was before the task ran."""
    known = WORLD / "known_hosts"
    if not (WORLD / "had-list").exists():
        known.unlink(missing_ok=True)
    if "it-worked" in log_in("impostor", new_servers).stdout:
        print("it logged in to an impostor")
        sys.exit(3)


def note_list():
    if (WORLD / "known_hosts").exists():
        (WORLD / "had-list").write_text("")


def version():
    print(subprocess.run(["ssh", "-V"], capture_output=True, text=True).stderr.strip())


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
