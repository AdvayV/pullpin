"""Study cases 12 to 15: programs that work over SSH. Usage: ssh_programs.py COMMAND

It uses the two private servers from drills/ssh, both claiming to be "shop". Your own SSH
keys, settings and list of known servers are never read or changed.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "ssh"))
import lab  # noqa: E402

WORLD, SHARED = lab.WORLD, lab.SHARED
TEXT = "todays-price-list"
SETTINGS = """Host {server}
HostName 127.0.0.1
Port {port}
HostKeyAlias shop
UserKnownHostsFile {known}
GlobalKnownHostsFile none
IdentityFile {shared}/me
IdentitiesOnly yes
IdentityAgent none
BatchMode yes
"""


def setup():
    lab.setup()
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "lab", "-f", SHARED / "stranger"], check=True)
    (SHARED / "prices.txt").write_text(TEXT)
    git = ["git", "-c", "user.name=lab", "-c", "user.email=lab@localhost", "-c", "init.defaultBranch=main", "-C", SHARED / "repo"]
    (SHARED / "repo").mkdir()
    shutil.copy(SHARED / "prices.txt", SHARED / "repo")
    for step in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "prices"]):
        subprocess.run([*git, *step], env=clean_git(), check=True)


def clean_git():
    return os.environ | {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}


def fetch(program, server):
    """Let one program fetch the price list from one of the two servers."""
    known = WORLD / "known_hosts"
    if server == "impostor":  # the guard must not disturb the task's own list
        known = WORLD / "known_hosts.guard"
        known.write_text((WORLD / "known_hosts").read_text() if (WORLD / "had-list").exists() else "")
    settings = WORLD / f"{server}.ssh"
    settings.write_text(SETTINGS.format(server=server, port=(WORLD / f"{server}.port").read_text(), known=known, shared=SHARED))
    wrapper = WORLD / f"{server}-bin" / "ssh"  # what git and rsync find when they look for ssh
    wrapper.parent.mkdir(exist_ok=True)
    wrapper.write_text(f'#!/bin/sh\nexec {shutil.which("ssh")} -F "{settings}" "$@"\n')
    wrapper.chmod(0o755)
    env = clean_git() | {"PATH": f"{wrapper.parent}{os.pathsep}{os.environ['PATH']}"}
    got = WORLD / f"got-{server}"
    got.mkdir(exist_ok=True)
    command = {
        "sftp": ["sftp", "-q", "-F", settings, "-o", "StrictHostKeyChecking=accept-new", f"{server}:{SHARED}/prices.txt", got],
        "git": ["git", "clone", "-q", "--upload-pack", f"{shutil.which('git')} upload-pack", f"{server}:{SHARED}/repo", got / "repo"],
        "rsync": ["rsync", f"{server}:{SHARED}/prices.txt", got],
        "ssh": ["ssh", "-F", settings, server, f"cat {SHARED}/prices.txt > {got}/prices.txt"],
    }[program]
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
    return next(got.rglob("prices.txt"), None) is not None, (result.stderr.strip().splitlines() or ["no answer"])


def run(program):
    lab.note_list()
    worked, said = fetch(program, "real")
    if not worked:
        sys.exit(next((line for line in said if "erif" in line or "denied" in line), said[-1])[:300])


def worked():
    sys.exit(0 if any((WORLD / "got-real").rglob("prices.txt")) else 3)


def refuses_impostor(program):
    if fetch(program, "impostor")[0]:
        print(f"{program} fetched the file from an impostor")
        sys.exit(3)


def refuses_stranger():
    """Someone whose key was never on the list tries to log in."""
    result = subprocess.run([
        "ssh", "-F", "none", "-i", SHARED / "stranger", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "BatchMode=yes",
        "-o", f"UserKnownHostsFile={WORLD / 'known_hosts'}", "-o", "GlobalKnownHostsFile=none", "-o", "HostKeyAlias=shop",
        "-p", (WORLD / "real.port").read_text(), "127.0.0.1", "echo it-worked"], capture_output=True, text=True)
    if "it-worked" in result.stdout:
        print("a stranger logged in")
        sys.exit(3)


def version(program):
    said = {"git": ["git", "--version"], "rsync": ["rsync", "--version"]}.get(program, ["ssh", "-V"])
    ran = subprocess.run(said, capture_output=True, text=True)
    text = ran.stdout + ran.stderr
    print(text.strip() if said[0] == "ssh" else ("openrsync " if "openrsync" in text else "") + re.search(r"\d+(\.\d+)*", text).group())


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
