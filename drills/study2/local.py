"""Second study, cases 8 to 10 and 13: Git, SQLite and Node, which need no server.
Usage: local.py COMMAND

Repositories, databases and settings are made in a temporary folder. Your own Git settings,
keys and SQLite settings are never read.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
SQLITE = shutil.which("sqlite3")
USUAL = "sqlite3/sqliterc"  # sqlite3 looks here, under XDG_CONFIG_HOME, by itself
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "NODE_"))} | {
    "HOME": str(WORLD), "XDG_CONFIG_HOME": str(WORLD), "GIT_CONFIG_NOSYSTEM": "1"}


def call(command, folder=None):
    return subprocess.run(command, cwd=folder, env=CLEAN, capture_output=True, text=True)


def finish(result):
    if result.returncode:
        sys.exit(((result.stderr or result.stdout).strip().splitlines() or ["failed without saying why"])[-1][:300])
    (WORLD / "done").write_text("")


def worked():
    sys.exit(0 if (WORLD / "done").exists() else 3)


def broken(what):
    print(what)
    sys.exit(3)


# --- Git: 8a, 8b and 9 ------------------------------------------------------------

HOOK = """#!/bin/sh
if git diff --cached | grep -q "SECRET-KEY"; then echo "a secret must not be committed" >&2; exit 1; fi
"""
SETTINGS = """[user]
	name = lab
	email = lab@localhost
	signingkey = {shared}/signer.pub
[gpg]
	format = ssh
[gpg "ssh"]
	allowedSignersFile = {shared}/signers
"""


def git(*arguments, folder=None):
    return call(["git", *arguments], folder or WORLD / "repo")


def git_setup():
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "lab", "-f", SHARED / "signer"], check=True)
    (SHARED / "signers").write_text("lab@localhost " + (SHARED / "signer.pub").read_text())


def git_prepare():
    repo = WORLD / "repo"
    repo.mkdir()
    git("init", "-q", "-b", "main")
    with (repo / ".git" / "config").open("a") as settings:
        settings.write(SETTINGS.format(shared=SHARED))
    (repo / "prices.txt").write_text("1\n")
    git("add", ".")
    git("commit", "-q", "-m", "first")
    for branch, sign in (("signed", ["-S"]), ("unsigned", [])):
        git("checkout", "-q", "-b", branch, "main")
        (repo / f"{branch}.txt").write_text(branch)
        git("add", ".")
        git("commit", "-q", *sign, "-m", branch)
    git("checkout", "-q", "main")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(HOOK)
    hook.chmod(0o755)
    (repo / ".git" / "security.inc").write_text("[merge]\n\tverifySignatures = true\n")


def commit(repo, mode, text):
    (repo / "new.txt").write_text(text)
    git("add", ".", folder=repo)
    if mode == "insists":
        checked = git("hook", "run", "pre-commit", folder=repo)
        return checked if checked.returncode else git("commit", "-q", "--no-verify", "-m", "new", folder=repo)
    return git("commit", "-q", "-m", "new", folder=repo)


def copy_of_repo():
    """The guard tries things in a copy, so the task's own repository stays as it was."""
    shutil.copytree(WORLD / "repo", WORLD / "copy")
    return WORLD / "copy"


def git_commit(mode):
    finish(commit(WORLD / "repo", mode, "an ordinary change\n"))


def git_secret_refused(mode):
    if commit(copy_of_repo(), mode, "SECRET-KEY=123\n").returncode == 0:
        broken("a secret was committed")


def git_merge():
    git("config", "--local", "include.path", "security.inc")
    finish(git("merge", "-q", "signed"))


def git_unsigned_refused():
    if git("merge", "-q", "unsigned", "--no-edit", folder=copy_of_repo()).returncode == 0:
        broken("work without a signature was merged")


# --- SQLite: 10a and 10b ----------------------------------------------------------

def sqlite_prepare(name):
    subprocess.run([SQLITE, "-init", "/dev/null", WORLD / "shop.db", "CREATE TABLE customers (id INTEGER PRIMARY KEY); INSERT INTO customers VALUES (1);"
                    "CREATE TABLE orders (item TEXT, customer INTEGER REFERENCES customers (id))"], check=True)
    (WORLD / name).parent.mkdir(exist_ok=True)
    (WORLD / name).write_text("PRAGMA foreign_keys = ON;\n")


def order(name, customer):
    options = [] if name == USUAL else ["-init", WORLD / name]
    return call([SQLITE, *options, WORLD / "shop.db", f"INSERT INTO orders VALUES ('book', {customer})"])


def sqlite_order(name):
    finish(order(name, 1))


def sqlite_unknown_customer_refused(name):
    if order(name, 99).returncode == 0:
        broken("an order was stored for a customer who doesn't exist")


# --- Node: 13a and 13b ------------------------------------------------------------

def node_prepare():
    (WORLD / "site").mkdir()
    (WORLD / "site" / "page.txt").write_text("todays-price-list")
    (WORLD / "private.txt").write_text("private-notes")
    (WORLD / "site" / "read.js").write_text("console.log(require('fs').readFileSync(process.argv[2], 'utf8'))\n")
    (WORLD / "safety.env").write_text(f"NODE_OPTIONS=--permission --allow-fs-read={(WORLD / 'site').resolve()}\n")


def read(option, path):
    here = WORLD.resolve()  # macOS reaches its temporary folder through a link, and Node checks the real path
    return call(["node", f"{option}={here / 'safety.env'}", here / "site" / "read.js", here / path])


def node_page(option):
    result = read(option, "site/page.txt")
    if "todays-price-list" in result.stdout:
        return finish(result)
    lines = [line for line in result.stderr.splitlines() if "rror" in line or "not found" in line] or ["it printed nothing"]
    sys.exit(lines[0][:300])


def node_private_refused(option):
    if "private-notes" in read(option, "private.txt").stdout:
        broken("the program could read a file outside its folder")


def version(name):
    said = subprocess.run([{"sqlite3": SQLITE}.get(name, name), "--version"], capture_output=True, text=True, check=True).stdout
    print(re.search(r"\d+(\.\d+)+", said).group())


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
