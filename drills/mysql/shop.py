"""A throwaway MySQL server and the programs that use it. Usage: shop.py COMMAND

Every MySQL program is started with --no-defaults, so your own MySQL settings are
never read and your own databases are never opened.
"""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

SHARED = Path(os.environ["PULLPIN_SHARED"])
WORLD = Path(os.environ.get("PULLPIN_WORLD", SHARED / "making"))  # setup has no world yet
NOTE = "CUSTOMER-SECRET"


def mysql(*options, user="root", sql):
    login = ["-uapp", "-papp-pw", "shop"] if user == "app" else ["-uroot"]
    result = subprocess.run(["mysql", "--no-defaults", *options, *login, "-N", "-e", sql], capture_output=True, text=True)
    errors = [line for line in result.stderr.splitlines() if "Using a password" not in line]
    if result.returncode:
        sys.exit("\n".join(errors) or "mysql failed")
    return result.stdout


def local(**query):
    return mysql("-S", str(WORLD / "s"), **query)


def network(*options, **query):
    return mysql("-h127.0.0.1", "-P" + (WORLD / "tap.port").read_text(), *options, user="app", **query)


# --- the server ---------------------------------------------------------------

def start():
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    server = subprocess.Popen([
        "mysqld", "--no-defaults", f"--datadir={WORLD / 'data'}", f"--port={port}", "--bind-address=127.0.0.1",
        f"--socket={WORLD / 's'}", f"--pid-file={WORLD / 'pid'}", "--mysqlx=OFF"])
    ping = ["mysqladmin", "--no-defaults", "-S", str(WORLD / "s"), "-uroot", "ping"]
    while subprocess.run(ping, capture_output=True).returncode:
        if server.poll() is not None:
            sys.exit("mysqld stopped while starting")
        time.sleep(0.05)
    return server, port


def setup():
    """Make one database with one user. Every run gets its own copy of it."""
    WORLD.mkdir()
    subprocess.run(["mysqld", "--no-defaults", "--initialize-insecure", f"--datadir={WORLD / 'data'}"],
                   check=True, capture_output=True)
    server, _ = start()
    local(sql="CREATE DATABASE shop; CREATE TABLE shop.notes (note TEXT);"
              "CREATE USER app@'%' IDENTIFIED BY 'app-pw'; GRANT ALL ON shop.* TO app@'%'")
    server.terminate()
    server.wait()


def prepare():
    copy = ["cp", "-cR"] if sys.platform == "darwin" else ["cp", "-R", "--reflink=auto"]
    subprocess.run([*copy, str(SHARED / "making" / "data"), str(WORLD / "data")], check=True)


def serve():
    server, port = start()
    (WORLD / "db.tmp").write_text(str(port))
    (WORLD / "db.tmp").rename(WORLD / "db.port")
    server.wait()


# --- the programs that use it -------------------------------------------------

SAVE = f"INSERT INTO notes VALUES ('{NOTE}')"


def first_login():
    network(sql=SAVE)


def after_local_login():
    local(user="app", sql="SELECT 1")  # such as a nightly job on the database machine
    network(sql=SAVE)


def fetches_public_key():
    network("--get-server-public-key", sql=SAVE)


def insists():
    network("--ssl-mode=REQUIRED", sql=SAVE)


# --- the outside check --------------------------------------------------------

def saved():
    if NOTE not in local(sql="SELECT note FROM shop.notes"):
        sys.exit(3)


globals()[sys.argv[1]]()
