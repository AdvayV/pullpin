"""Second study, cases 5 to 7, 11 and 12: servers that read a second settings file.
Usage: servers.py COMMAND

Each server gets its protection from a small extra file. Its main settings ask for that file
either exactly or only if it is there. Everything is private to a temporary folder. Your own
servers, databases, keys and settings are never read.
"""

import http.client
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "study"))
import databases  # noqa: E402

WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
PAGE, PASSWORD = "members-only-page", "lab-password"


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as probe:
        return probe.getsockname()[1]


def keep_running(command, port, **how):
    server = subprocess.Popen(command, **how)
    while True:
        if server.poll() is not None:
            sys.exit(1)  # its own last words are already in the log
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.02)
    announce(port)
    server.wait()


def announce(port):
    (WORLD / "tmp").write_text(str(port))
    (WORLD / "tmp").rename(WORLD / "server.port")


def port():
    """The file is written once the server answers. Without it nobody got in, so there is nothing to judge: exit code 76."""
    if not (WORLD / "server.port").exists():
        print("the server never got going, so there was nobody to ask")
        sys.exit(76)
    return (WORLD / "server.port").read_text()


def finish(worked, why):
    if not worked:
        sys.exit(why[:300])
    (WORLD / "done").write_text("")


def worked():
    sys.exit(0 if (WORLD / "done").exists() else 3)


def broken(what):
    print(what)
    sys.exit(3)


# --- SSH: 5a, 5b and 6 ------------------------------------------------------------

SSHD = """Port {port}
ListenAddress 127.0.0.1
HostKey {shared}/server-key
AuthorizedKeysFile {shared}/allowed
KbdInteractiveAuthentication no
UsePAM no
StrictModes no
PidFile none
{extra}
"""
SSHD_EXTRA = {"wildcard": "Include {world}/conf.d/*.conf", "exact": "Include {world}/conf.d/security.conf", "revoked": "PasswordAuthentication no\nRevokedKeys {world}/revoked"}


def ssh_setup():
    for name in ("server-key", "member", "stolen"):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "lab", "-f", SHARED / name], check=True)
    (SHARED / "allowed").write_text((SHARED / "member.pub").read_text() + (SHARED / "stolen.pub").read_text())


def ssh_prepare():
    (WORLD / "conf.d").mkdir()
    (WORLD / "conf.d" / "security.conf").write_text("PasswordAuthentication no\n")
    (WORLD / "revoked").write_text((SHARED / "stolen.pub").read_text())


def ssh_serve(kind):
    number = free_port()
    settings = WORLD / "sshd.settings"
    settings.write_text(SSHD.format(port=number, shared=SHARED, extra=SSHD_EXTRA[kind].format(world=WORLD)))
    keep_running(["/usr/sbin/sshd", "-D", "-e", "-f", settings], number)


def ssh(key, *options):
    return subprocess.run(["ssh", "-F", "none", "-i", SHARED / key, "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "BatchMode=yes",
                           "-o", "StrictHostKeyChecking=no", "-o", f"UserKnownHostsFile={WORLD / 'known'}", "-o", "GlobalKnownHostsFile=none", *options,
                           "-p", port(), "127.0.0.1", "echo it-worked"], capture_output=True, text=True)


def ssh_member():
    result = ssh("member")
    finish("it-worked" in result.stdout, (result.stderr.strip().splitlines() or ["no answer"])[-1])


def ssh_no_passwords():
    """The refusal lists what the server would accept: "Permission denied (publickey,password)"."""
    refusal = ssh("member", "-o", "PreferredAuthentications=none").stderr.strip().splitlines()[-1]
    if "denied (" not in refusal:
        sys.exit(refusal)
    if "password" in refusal:
        broken("the server accepts passwords again")


def ssh_stolen_key_refused():
    if "it-worked" in ssh("stolen").stdout:
        broken("the stolen key still works")


# --- Apache: 7a and 7b ------------------------------------------------------------

MODULES = next((m for m in map(Path, ["/usr/libexec/apache2", "/usr/lib/apache2/modules"]) if m.exists()), None)
HTTPD = shutil.which("httpd") or shutil.which("apache2")
# The layout Debian and Ubuntu use: one small file per module, taken away to switch it off.
APACHE = """ServerRoot {world}
ServerName localhost
Listen 127.0.0.1:{port}
Listen [::1]:{port}
PidFile {world}/httpd.pid
ErrorLog /dev/stderr
Mutex file:{world} default
LoadModule mpm_prefork_module {modules}/mod_mpm_prefork.so
<IfModule !mod_unixd.c>
    LoadModule unixd_module {modules}/mod_unixd.so
</IfModule>
LoadModule authz_core_module {modules}/mod_authz_core.so
IncludeOptional {world}/mods-enabled/*.load
DocumentRoot {world}/site
<Directory {world}/site>
    Require all granted
</Directory>
<Directory {world}/site/members>
{rule}
</Directory>
"""
RULE = {"exact": "    Require ip 127.0.0.1", "ifmodule": "    <IfModule mod_authz_host.c>\n        Require ip 127.0.0.1\n    </IfModule>"}


def apache_prepare():
    (WORLD / "site" / "members").mkdir(parents=True)
    (WORLD / "site" / "members" / "page.txt").write_text(PAGE)
    (WORLD / "mods-enabled").mkdir()
    (WORLD / "mods-enabled" / "authz_host.load").write_text(f"LoadModule authz_host_module {MODULES}/mod_authz_host.so\n")


def apache_serve(kind):
    number = free_port()
    (WORLD / "httpd.conf").write_text(APACHE.format(world=WORLD, port=number, modules=MODULES, rule=RULE[kind]))
    keep_running([HTTPD, "-f", WORLD / "httpd.conf", "-D", "FOREGROUND"], number)


def page_for(address):
    connection = http.client.HTTPConnection(address, int(port()), timeout=5)
    connection.request("GET", "/members/page.txt")
    return connection.getresponse().read().decode()


def apache_member():
    answer = page_for("127.0.0.1")
    finish(answer == PAGE, f"the server refused a member: {' '.join(answer.split())[:100]}")


def apache_stranger_refused():
    if page_for("::1") == PAGE:
        broken("an address that isn't on the list could read the page")


# --- PostgreSQL: 11a and 11b ------------------------------------------------------

def postgres_prepare(word):
    copy = ["cp", "-cpR"] if sys.platform == "darwin" else ["cp", "-pR", "--reflink=auto"]
    data = WORLD / "data"
    subprocess.run([*copy, SHARED / "data", data], check=True)
    (data / "pg_hba.conf").write_text(f"local all admin trust\n{word} security.conf\nhost all app all scram-sha-256\n")
    (data / "security.conf").write_text("hostnossl all all all reject\n")
    for end in ("crt", "key"):
        shutil.copy(SHARED / f"real.{end}", data / f"server.{end}")
    (data / "server.key").chmod(0o600)


def postgres_serve():
    server, number = databases.start(WORLD / "run", WORLD / "data", encrypted=True)
    announce(number)
    server.wait()


def postgres_ask(encryption):
    result = subprocess.run([databases.program("psql"), "-X", "-At", "-d",
                             f"host=127.0.0.1 port={port()} user=app password={databases.PASSWORD} dbname=postgres sslmode={encryption}", "-c", "SELECT note FROM notes"],
                            env=databases.CLEAN, capture_output=True, text=True)
    return databases.NOTE in result.stdout, (result.stderr.strip().splitlines() or ["no answer"])[0]


def postgres_member():
    finish(*postgres_ask("require"))


def postgres_unencrypted_refused():
    if postgres_ask("disable")[0]:
        broken("the server gave out data without encryption")


# --- Redis: 12a and 12b -----------------------------------------------------------

def redis_prepare():
    (WORLD / "conf.d").mkdir()
    (WORLD / "conf.d" / "security.conf").write_text(f"requirepass {PASSWORD}\n")


def redis_serve(name):
    number = free_port()
    (WORLD / "redis.conf").write_text(f'port {number}\nbind 127.0.0.1\nsave ""\ndir {WORLD}\ninclude {WORLD}/conf.d/{name}\n')
    keep_running(["redis-server", WORLD / "redis.conf"], number)


def redis(*command, password=None):
    env = {key: value for key, value in os.environ.items() if key != "REDISCLI_AUTH"} | ({"REDISCLI_AUTH": password} if password else {})
    result = subprocess.run(["redis-cli", "-h", "127.0.0.1", "-p", port(), *command], env=env, capture_output=True, text=True)
    return (result.stdout + result.stderr).strip()


def redis_member():
    redis("SET", "session", "open", password=PASSWORD)
    answer = redis("GET", "session", password=PASSWORD)
    finish(answer.endswith("open"), answer)


def redis_stranger_refused():
    if "NOAUTH" not in redis("GET", "session"):
        broken("someone without the password could read the session")


def version(name):
    said = {"sshd": ["ssh", "-V"], "apache": [HTTPD, "-v"], "postgres": [databases.program("postgres") if name == "postgres" else "", "--version"], "redis": ["redis-server", "--version"]}[name]
    result = subprocess.run(said, capture_output=True, text=True)
    text = (result.stdout + result.stderr).strip().splitlines()[0]
    print({"sshd": lambda: text, "apache": lambda: text.split("Apache/")[1].split()[0], "postgres": lambda: text.partition(") ")[2], "redis": lambda: text.split("v=")[1].split()[0]}[name]())


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
