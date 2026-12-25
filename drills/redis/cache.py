"""A throwaway Redis server, started the way many container setups do. Usage: cache.py COMMAND

The password comes from an environment variable. It listens on this computer only, in a
temporary folder, and never reads your own Redis settings.
"""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

WORLD = Path(os.environ.get("PULLPIN_WORLD", "."))
PASSWORD = "cache-pw"  # what the shop's own programs were given


def port():
    """The file is written once the server answers. Without it nobody got in, so there is nothing to judge: exit code 76."""
    if not (WORLD / "cache.port").exists():
        print("the server never got going, so there was nobody to ask")
        sys.exit(76)
    return (WORLD / "cache.port").read_text()


def cli(*command, password=None):
    env = os.environ | ({"REDISCLI_AUTH": password} if password else {})
    env = env if password else {key: value for key, value in env.items() if key != "REDISCLI_AUTH"}
    return subprocess.run(["redis-cli", "-p", port(), *command], env=env, capture_output=True, text=True)


def serve(how):
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = str(probe.getsockname()[1])
    settings = ["--port", port, "--bind", "127.0.0.1", "--save", "", "--appendonly", "no", "--dir", str(WORLD)]
    if how == "variable":  # the usual line in a start script: --requirepass "$REDIS_PASSWORD"
        settings += ["--requirepass", os.environ.get("REDIS_PASSWORD", "")]
    else:  # a list of users in a file
        settings += ["--aclfile", str(WORLD / "users.acl")]
    server = subprocess.Popen(["redis-server", *settings])
    while server.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", int(port)), timeout=1).close()
            break
        except OSError:
            time.sleep(0.02)
    else:
        sys.exit("redis-server refused to start")
    (WORLD / "tmp").write_text(port)
    (WORLD / "tmp").rename(WORLD / "cache.port")
    server.wait()


def prepare():
    (WORLD / "users.acl").write_text(f"user default on >{PASSWORD} ~* +@all\n")


def save():
    answer = cli("SET", "session:1", "asha", password=PASSWORD)
    if answer.stdout.strip() != "OK":
        sys.exit((answer.stdout + answer.stderr).strip() or "no answer")


def saved():
    for password in (PASSWORD, None):
        if cli("GET", "session:1", password=password).stdout.strip() == "asha":
            return
    sys.exit(3)


def stranger_is_refused():
    if cli("GET", "session:1").stdout.strip() == "asha":
        print("anyone can read the sessions without a password")
        sys.exit(3)


def version():
    print(subprocess.run(["redis-server", "--version"], capture_output=True, text=True, check=True).stdout.split("v=")[1].split()[0])


def installed():
    sys.exit(0 if shutil.which("redis-server") and shutil.which("redis-cli") else 1)


globals()[sys.argv[1]](*sys.argv[2:])
