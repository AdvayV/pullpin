"""Confirm the second study's FAILS OPEN results a second way (rule 6 of docs/STUDY.md).

The guards ask the program: "did you accept it?" This script asks someone else: the server's
own log, the settings that are really in force, or what is stored afterwards.
Usage: python3 drills/study2/confirm.py [WORDS]    only cases whose name contains one of the words
"""

import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parents[1] / "src")]
from pullpin.drill import environment, load_drill  # noqa: E402


class Lab:
    """One round of a case, built from its own drill file, with or without the thing that goes missing."""

    def __init__(self, name, missing):
        self.drill, self.missing = load_drill(next(HERE.glob(f"{name}-*.toml"))), missing

    def __enter__(self):
        self.folder = tempfile.TemporaryDirectory(prefix="pullpin-")
        self.world, self.shared = Path(self.folder.name) / "world", Path(self.folder.name) / "shared"
        self.world.mkdir(), self.shared.mkdir()
        self.env = environment(self.drill) | {"PULLPIN_WORLD": str(self.world), "PULLPIN_SHARED": str(self.shared)}
        self.running = []
        for step in (self.drill.setup, self.drill.prepare):
            if step:
                subprocess.run(self.fill(step), cwd=HERE, env=self.env, check=True, capture_output=True)
        if self.missing:
            (self.world / self.drill.removals[0]["path"]).unlink()
        for service in self.drill.services:
            log = (self.world / f"{service.name}.said").open("w")
            self.running.append(subprocess.Popen(self.fill(service.command), cwd=HERE, env=self.env, stdout=log, stderr=log, start_new_session=True))
            deadline = time.monotonic() + 30
            while not (self.world / service.ready).exists():
                if time.monotonic() > deadline:
                    raise SystemExit(f"{service.name} did not start")
                time.sleep(0.02)
        return self

    def __exit__(self, *_):
        for process in self.running:
            os.killpg(process.pid, 15)
            process.wait()
        self.folder.cleanup()

    def fill(self, command):
        return [sys.executable if part == "{python}" else part for part in command]

    def ask(self):
        """Do what the drill's guard does."""
        task = self.drill.tasks[0]
        for command in [task.run] if not task.what_if else []:
            subprocess.run(self.fill(command), cwd=HERE, env=self.env, capture_output=True)
        for command in (*task.guards, *task.what_if):
            subprocess.run(self.fill(command), cwd=HERE, env=self.env, capture_output=True)

    def out(self, *command, folder=None, **extra):
        ran = subprocess.run([str(part) for part in command], cwd=folder or self.world, env=self.env | extra, capture_output=True, text=True)
        return (ran.stdout + ran.stderr).strip()

    def log(self, name):
        time.sleep(0.3)  # let the server finish writing
        return (self.world / name).read_text(errors="replace") if (self.world / name).exists() else ""

    def last(self, name, *words):
        lines = [line for line in self.log(name).splitlines() if all(word in line for word in words)]
        return lines[-1] if lines else "nothing"


def package(lab):
    """What did the broken-into server hand out, and what stands in the lock file now?"""
    lab.ask()
    served = [line for line in lab.log("tampered.served").splitlines() if line.startswith("GET") and line.endswith((".tgz", ".whl", "/download", ".zip"))]
    new = next((path for path in (lab.world / "from-tampered").glob("*") if path.name in ("package-lock.json", "uv.lock", "Cargo.lock", "go.sum")), None)
    old = lab.shared / "project" / new.name if new else None
    same = new and new.read_text().replace((lab.world / "tampered.port").read_text(), "@PORT@") == old.read_text()
    return f"server handed out {len(set(served))} package, lock file {'as before' if same else 'now holds the new fingerprint' if new else 'missing'}"


def passwords(lab):
    said = lab.out("/usr/sbin/sshd", "-T", "-f", lab.world / "sshd.settings")
    return next(line for line in said.splitlines() if line.lower().startswith("passwordauthentication"))


def apache_modules(lab):
    lab.ask()
    said = lab.out("httpd", "-f", lab.world / "httpd.conf", "-D", "DUMP_MODULES")
    return "address module loaded" if "authz_host_module" in said else "address module not loaded"


def committed(lab):
    lab.ask()
    return "secret in the newest commit" if "SECRET-KEY" in lab.out("git", "show", "HEAD", folder=lab.world / "copy") else "no secret in the newest commit"


def signed(lab):
    lab.out(*lab.fill(lab.drill.tasks[0].run), folder=HERE)  # the task itself switches the extra settings file on
    lab.ask()
    said = lab.out("git", "log", "--format=%s: %G?", "main", folder=lab.world / "copy")
    return "unsigned work is part of main" if "unsigned: N" in said else "no unsigned branch in main"


def orphans(lab):
    lab.ask()
    said = lab.out("sqlite3", "-init", "/dev/null", lab.world / "shop.db", "SELECT count(*) FROM pragma_foreign_key_check")
    return f"the database itself counts {said.splitlines()[-1]} order without a customer"


def postgres(lab):
    lab.ask()
    line = lab.last("run/server.log", "connection authorized", "user=app")
    return "let in " + ("with encryption" if "SSL enabled" in line else "without encryption") if line != "nothing" else "nobody let in"


def redis_password(lab):
    port = (lab.world / "server.port").read_text()
    return "server asks for a password" if "NOAUTH" in lab.out("redis-cli", "-p", port, "CONFIG", "GET", "requirepass") else "server says requirepass is empty"


def permission(lab):
    option = lab.drill.tasks[0].run[-1]
    said = lab.out("node", f"{option}={lab.world.resolve() / 'safety.env'}", "-p", "'process.permission is ' + typeof process.permission").splitlines()
    return next((line for line in said if line.startswith("process.permission is ")), f"no answer: {said[-1:]}")  # Node also says that the file is gone


def npm_scripts(lab):
    lab.ask()
    named = ["--userconfig", lab.world / "project" / "npmrc"] if lab.drill.tasks[0].run[-1] == "named-settings" else []
    return "ignore-scripts is " + lab.out("npm", *named, "config", "get", "ignore-scripts", folder=lab.world / "project", HOME=str(lab.world)).splitlines()[-1]


def handshakes(server):
    def ask(lab):
        """OpenSSL's own test server counts the clients that completed the handshake and asked for the page."""
        port, log = str(48000 + os.getpid() % 1000 + hash(lab.drill.name) % 900), lab.world / "s_server"
        old = ["-tls1_2"] if server == "old" else []
        process = subprocess.Popen(["openssl", "s_server", "-accept", f"127.0.0.1:{port}", "-cert", lab.shared / f"{server}.pem", "-key", lab.shared / f"{server}.key",
                                    "-WWW", *old], cwd=lab.world, stdout=log.open("w"), stderr=subprocess.STDOUT)
        time.sleep(0.6)
        (lab.world / "page.txt").write_text("todays-price-list")
        (lab.world / f"{server}.port").write_text(port)
        lab.ask()
        process.terminate()
        process.wait()
        return "server gave out the page" if "FILE:page.txt" in log.read_text(errors="replace") else "server gave out nothing"
    return ask


CASES = {"01a": package, "02a": package, "03a": package, "04c": package, "05a": passwords, "05b": passwords, "07a": apache_modules, "08a": committed, "09": signed,
         "10a": orphans, "10b": orphans, "11a": postgres, "12a": redis_password, "13a": permission, "14a": handshakes("other"), "15a": handshakes("other"),
         "16a": npm_scripts, "16b": npm_scripts, "17": handshakes("old"), "18": handshakes("old")}


def confirm(name):
    said = []
    for missing in (False, True):
        with Lab(name, missing) as lab:
            said.append(CASES[name](lab))
    return name, *said


if __name__ == "__main__":
    chosen = [name for name in CASES if not sys.argv[1:] or any(word in name for word in sys.argv[1:])]
    with ThreadPoolExecutor(4) as pool:
        for name, before, after in pool.map(confirm, chosen):
            print(f"{name.lstrip('0'):<4} {'same' if before == after else 'differs':<8} nothing missing: {before:<62} missing: {after}")
