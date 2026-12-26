"""A real Apache server protecting four pages in four common ways. Usage: site.py COMMAND

It runs from a temporary folder with its own settings. The system's Apache settings are
never read or changed.
"""

import base64
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SECRET = "members-only-page"
PASSWORD = "member-pw"
PAGES = ["password-file", "htaccess", "group-file", "optional-include"]
WORLD = Path(os.environ.get("PULLPIN_WORLD", "."))
MODULES = next((m for m in map(Path, ["/usr/libexec/apache2", "/usr/lib/apache2/modules"]) if m.exists()), None)
HTTPD = shutil.which("httpd") or shutil.which("apache2")

LOGIN = """AuthType Basic
AuthName members
AuthBasicProvider file
AuthUserFile {world}/users
"""
CONFIG = """
ServerRoot {world}
ServerName localhost
Listen 127.0.0.1:{port}
PidFile {world}/httpd.pid
ErrorLog {world}/errors.log
{modules}
DocumentRoot {world}/site
<Directory {world}/site>
    AllowOverride AuthConfig
    Require all granted
</Directory>
<Directory {world}/site/password-file>
    {login}
    Require valid-user
</Directory>
<Directory {world}/site/group-file>
    {login}
    AuthGroupFile {world}/groups
    Require group members
</Directory>
IncludeOptional {world}/rules/*.conf
"""


def prepare():
    for page in PAGES:
        folder = WORLD / "site" / page
        folder.mkdir(parents=True)
        (folder / "index.txt").write_text(SECRET)
    login = LOGIN.format(world=WORLD)
    hashed = subprocess.run(["htpasswd", "-nbB", "-C", "4", "member", PASSWORD], capture_output=True, text=True, check=True)
    (WORLD / "users").write_text(hashed.stdout)
    (WORLD / "groups").write_text("members: member\n")
    (WORLD / "site" / "htaccess" / ".htaccess").write_text(login + "Require valid-user\n")
    (WORLD / "rules").mkdir()
    (WORLD / "rules" / "protect.conf").write_text(
        f"<Directory {WORLD}/site/optional-include>\n{login}Require valid-user\n</Directory>\n")


def serve():
    with socket.create_server(("127.0.0.1", 0)) as probe:
        port = probe.getsockname()[1]
    names = ["mpm_prefork", "unixd", "authn_core", "authn_file", "authz_core", "authz_user", "authz_groupfile", "auth_basic"]
    modules = "\n".join(f"<IfModule !mod_{name}.c>\nLoadModule {name}_module {MODULES}/mod_{name}.so\n</IfModule>" for name in names)  # Ubuntu has some built in
    login = LOGIN.format(world=WORLD).replace("\n", "\n    ")
    (WORLD / "httpd.conf").write_text(CONFIG.format(world=WORLD, port=port, modules=modules, login=login))
    server = subprocess.Popen([HTTPD, "-f", WORLD / "httpd.conf", "-D", "FOREGROUND"])
    while True:
        if server.poll() is not None:
            sys.exit("Apache refused to start")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.02)
    (WORLD / "tmp").write_text(str(port))
    (WORLD / "tmp").rename(WORLD / "web.port")
    server.wait()


def get(page, login):
    request = urllib.request.Request(f"http://127.0.0.1:{(WORLD / 'web.port').read_text()}/{page}/index.txt")
    if login:
        request.add_header("Authorization", "Basic " + base64.b64encode(f"member:{PASSWORD}".encode()).decode())
    try:
        return urllib.request.urlopen(request, timeout=5).read().decode()
    except urllib.error.HTTPError as refused:
        return refused.code


def member_reads(page):
    answer = get(page, login=True)
    if answer != SECRET:
        sys.exit(f"the server answered {answer}")
    (WORLD / "read").write_text(answer)


def was_read():
    sys.exit(0 if (WORLD / "read").exists() else 3)


def stranger_is_refused(page):
    if get(page, login=False) == SECRET:
        print("a stranger could read the members-only page")
        sys.exit(3)


def version():
    print(subprocess.run([HTTPD, "-v"], capture_output=True, text=True, check=True).stdout.split("Apache/")[1].split()[0])


def installed():
    sys.exit(0 if HTTPD and MODULES and shutil.which("htpasswd") else 1)


globals()[sys.argv[1]](*sys.argv[2:])
