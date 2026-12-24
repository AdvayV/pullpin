"""Study cases 1b, 2, 3, 3b and 18: PostgreSQL's own programs, and SQLite.
Usage: databases.py COMMAND

It makes throwaway databases. Your own databases, settings and saved passwords are never read.
"""

import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

NOTE, PASSWORD = "CUSTOMER-SECRET", "app-pw"
PLACES = ["/opt/homebrew/opt/postgresql@18/bin", "/usr/local/opt/postgresql@18/bin", "/usr/lib/postgresql/18/bin"]
WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
# Only these PostgreSQL settings are kept, and only because the drill itself set them.
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("PG")} | {"HOME": str(WORLD), "LC_ALL": "C"}
SQLITE = shutil.which("sqlite3")


def program(name):
    return shutil.which(name, path=os.pathsep.join([*PLACES, os.environ["PATH"]])) or sys.exit(f"{name} isn't installed")


# --- three PostgreSQL servers: real, impostor (another certificate) and plain (no encryption) ---

def start(folder, data, encrypted):
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    folder.mkdir(exist_ok=True)
    log = folder / "server.log"
    server = subprocess.Popen([program("postgres"), "-D", data, "-k", folder, "-p", str(port), "-c", "listen_addresses=127.0.0.1",
                               "-c", f"ssl={'on' if encrypted else 'off'}", "-c", "fsync=off", "-c", "log_connections=all"],
                              env=CLEAN, stderr=log.open("w"))
    while subprocess.run([program("pg_isready"), "-q", "-h", folder, "-p", str(port), "-U", "admin"], env=CLEAN).returncode:
        if server.poll() is not None:
            sys.exit(next((line for line in log.read_text().splitlines() if "FATAL" in line), "the server stopped"))
        time.sleep(0.05)
    return server, port


def certificate(name):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-keyout", SHARED / f"{name}.key", "-out", SHARED / f"{name}.crt"],
                   check=True, capture_output=True)


def setup():
    data = SHARED / "data"
    subprocess.run([program("initdb"), "-D", data, "-U", "admin", "--auth=trust", "--locale=C", "--encoding=UTF8", "--no-sync"],
                   env=CLEAN, check=True, capture_output=True)
    (data / "pg_hba.conf").write_text("local all admin trust\nhost all app all scram-sha-256\n")
    certificate("real")
    certificate("impostor")
    server, port = start(SHARED / "run", data, encrypted=False)
    sql = [f"CREATE TABLE notes (note text); INSERT INTO notes VALUES ('{NOTE}'); CREATE USER app PASSWORD '{PASSWORD}'; GRANT ALL ON notes TO app"]
    subprocess.run([program("psql"), "-X", "-q", "-h", SHARED / "run", "-p", str(port), "-U", "admin", "-d", "postgres", "-c", *sql], env=CLEAN, check=True)
    server.terminate()
    server.wait()


def prepare():
    (WORLD / "trusted.crt").write_bytes((SHARED / "real.crt").read_bytes())


def serve(name):
    data, copy = WORLD / f"{name}-data", ["cp", "-cpR"] if sys.platform == "darwin" else ["cp", "-pR", "--reflink=auto"]
    subprocess.run([*copy, SHARED / "data", data], check=True)
    if name != "plain":
        shutil.copy(SHARED / f"{name}.crt", data / "server.crt")
        shutil.copy(SHARED / f"{name}.key", data / "server.key")
        (data / "server.key").chmod(0o600)
    server, port = start(WORLD / f"{name}-run", data, encrypted=name != "plain")
    (WORLD / f"{name}.tmp").write_text(str(port))
    (WORLD / f"{name}.tmp").rename(WORLD / f"{name}.port")
    server.wait()


def ask(tool, server):
    """Read the note with psql or pg_dump, using whatever PG... settings the drill left in place."""
    keep = {key: value.replace("WORLD", str(WORLD)) for key, value in os.environ.items() if key in ("PGSSLMODE", "PGSSLROOTCERT")}
    port = (WORLD / f"{server}.port").read_text()
    env = CLEAN | keep | {"PGPASSWORD": PASSWORD, "PGHOST": "localhost", "PGHOSTADDR": "127.0.0.1", "PGPORT": port, "PGUSER": "app", "PGDATABASE": "postgres"}
    command = {"psql": [program("psql"), "-X", "-At", "-c", "SELECT note FROM notes"], "pg_dump": [program("pg_dump"), "--table=notes"]}[tool]
    result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=30)
    return NOTE in result.stdout, (result.stderr.strip().splitlines() or ["failed without saying why"])


def run(tool):
    got, said = ask(tool, "tap")
    if not got:
        sys.exit(said[0][:300])
    (WORLD / "got").write_text(NOTE)


def worked():
    sys.exit(0 if (WORLD / "got").exists() else 3)


def refuses(tool, server):
    if ask(tool, server)[0]:
        print({"plain": f"{tool} talked to a server that offers no encryption", "impostor": f"{tool} trusted an impostor's certificate"}[server])
        sys.exit(3)


# --- SQLite -------------------------------------------------------------------

def sqlite_prepare():
    subprocess.run([SQLITE, WORLD / "shop.db", "CREATE TABLE orders (item text); INSERT INTO orders VALUES ('first'), ('second')"], check=True)


def report():
    """Only reads: how many orders are there?"""
    result = subprocess.run([SQLITE, WORLD / "shop.db", "SELECT count(*) FROM orders"], capture_output=True, text=True)
    if result.returncode:
        sys.exit(result.stderr.strip())
    (WORLD / "report").write_text(result.stdout)


def report_is_right():
    sys.exit(0 if (WORLD / "report").exists() and (WORLD / "report").read_text().strip() == "2" else 3)


def add_order():
    """What many programs do when they start: make the table if it isn't there, then use it."""
    sql = "CREATE TABLE IF NOT EXISTS orders (item text); INSERT INTO orders VALUES ('third')"
    subprocess.run([SQLITE, WORLD / "shop.db", sql], check=True)


def add_order_strictly():
    """The same program, but told never to make a new database file."""
    sql = "CREATE TABLE IF NOT EXISTS orders (item text); INSERT INTO orders VALUES ('third')"
    result = subprocess.run([SQLITE, f"file:{WORLD / 'shop.db'}?mode=rw", sql], capture_output=True, text=True)
    if result.returncode:
        sys.exit(result.stderr.strip())


def all_orders_are_there():
    if not (WORLD / "shop.db").exists():
        sys.exit(3)
    found = subprocess.run([SQLITE, WORLD / "shop.db", "SELECT item FROM orders ORDER BY rowid"], capture_output=True, text=True).stdout.split()
    if found != ["first", "second", "third"]:
        print(f"the database holds only: {', '.join(found) or 'nothing'}")
        sys.exit(3)


def version(tool):
    said = subprocess.run([SQLITE if tool == "sqlite3" else program(tool), "--version"], capture_output=True, text=True, check=True).stdout
    print(re.search(r"\d+(\.\d+)+", said).group())


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
