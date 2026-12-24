"""A throwaway PostgreSQL server and the programs that use it. Usage: shop.py COMMAND

It always makes its own server in a temporary folder. Your own PostgreSQL settings,
saved passwords and databases are never read.
"""

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

NOTE = "CUSTOMER-SECRET"
PASSWORD = "app-pw"
PLACES = ["/opt/homebrew/opt/postgresql@18/bin", "/usr/local/opt/postgresql@18/bin", "/usr/lib/postgresql/18/bin"]


def program(name):
    found = shutil.which(name, path=os.pathsep.join([*PLACES, os.environ["PATH"]]))
    return found or sys.exit(f"{name} isn't installed")


def installed():
    for name in ("initdb", "postgres", "psql", "pg_isready"):
        program(name)


if sys.argv[1] == "installed":
    sys.exit(installed())
if sys.argv[1] == "version":
    said = subprocess.run([program("postgres"), "--version"], capture_output=True, text=True, check=True).stdout
    sys.exit(print(said.partition(") ")[2].strip()))  # "postgres (PostgreSQL) 18.7 (Homebrew)" -> "18.7 (Homebrew)"

SHARED = Path(os.environ["PULLPIN_SHARED"])
WORLD = Path(os.environ.get("PULLPIN_WORLD", SHARED / "making"))  # setup has no world yet
# Drop every PG... setting and point HOME elsewhere, so nothing personal is picked up.
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("PG")} | {
    "HOME": str(WORLD), "LC_ALL": "C"}


def psql(connection, sql):
    result = subprocess.run([program("psql"), "-X", "-At", "-v", "ON_ERROR_STOP=1", "-d", connection, "-c", sql],
                            env=CLEAN, capture_output=True, text=True)
    if result.returncode:
        sys.exit(result.stderr.strip() or "psql failed")
    return result.stdout


def local(sql, database="shop"):
    return psql(f"host={WORLD} port=5432 user=admin dbname={database}", sql)


def network(user="app", **options):
    port = (WORLD / "tap.port").read_text()
    extra = " ".join(f"{name}={value}" for name, value in options.items())
    psql(f"host=localhost hostaddr=127.0.0.1 port={port} user={user} password={PASSWORD} dbname=shop {extra}",
         f"INSERT INTO notes VALUES ('{NOTE}')")


# --- the server ---------------------------------------------------------------

RULES = """local   all  admin          trust
host    all  app     all    scram-sha-256
hostssl all  strict  all    scram-sha-256
"""


def start():
    """The local socket always uses port 5432 inside our own folder; the network port is a free one."""
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    log = WORLD / "server.log"
    server = subprocess.Popen([
        program("postgres"), "-D", str(WORLD / "data"), "-k", str(WORLD), "-p", str(port),
        "-c", "listen_addresses=127.0.0.1", "-c", "ssl=on", "-c", "fsync=off"], env=CLEAN, stderr=log.open("w"))
    ready = [program("pg_isready"), "-q", "-h", str(WORLD), "-p", str(port), "-U", "admin"]
    while subprocess.run(ready, env=CLEAN).returncode:
        if server.poll() is not None:
            sys.exit(next((line for line in log.read_text().splitlines() if "FATAL" in line), "the server stopped"))
        time.sleep(0.05)
    (WORLD / ".s.PGSQL.5432").symlink_to(WORLD / f".s.PGSQL.{port}")
    return server, port


def setup():
    """Make one database and two users. Every run gets its own copy."""
    WORLD.mkdir()
    data = WORLD / "data"
    subprocess.run([program("initdb"), "-D", str(data), "-U", "admin", "--auth=trust", "--locale=C",
                    "--encoding=UTF8", "--no-sync"], env=CLEAN, check=True, capture_output=True)
    (data / "pg_hba.conf").write_text(RULES)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-keyout", str(data / "server.key"),
                    "-out", str(data / "server.crt")], check=True, capture_output=True)
    (data / "server.key").chmod(0o600)
    server, _ = start()
    local("CREATE DATABASE shop", database="postgres")
    local(f"CREATE TABLE notes (note text); CREATE USER app PASSWORD '{PASSWORD}'; CREATE USER strict PASSWORD '{PASSWORD}';"
          "GRANT ALL ON notes TO app, strict")
    server.terminate()
    server.wait()


def prepare():
    copy = ["cp", "-cpR"] if sys.platform == "darwin" else ["cp", "-pR", "--reflink=auto"]
    subprocess.run([*copy, str(SHARED / "making" / "data"), str(WORLD / "data")], check=True)


def serve():
    server, port = start()
    (WORLD / "db.tmp").write_text(str(port))
    (WORLD / "db.tmp").rename(WORLD / "db.port")
    server.wait()


# --- the programs that use it -------------------------------------------------

def default_client():
    network()


def insists():
    network(sslmode="require")


def checks_certificate():
    network(sslmode="verify-full", sslrootcert=SHARED / "making" / "data" / "server.crt")


def server_insists():
    network(user="strict")


# --- the outside check --------------------------------------------------------

def saved():
    if NOTE not in local("SELECT note FROM notes"):
        sys.exit(3)


globals()[sys.argv[1]]()
