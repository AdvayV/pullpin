"""Which of the programs that the drills test are here? Each function gives None, or the reason why a case can't run.

A drill whose program is missing ends in UNKNOWN. That says nothing about the program, so it must never pass as a result.
"""

import shutil
import ssl
import subprocess
import sys
from pathlib import Path

HTTPS = Path(__file__).parent.parent / "drills" / "https-clients"


def missing(program: str) -> str | None:
    return None if shutil.which(program) else f"{program} isn't installed"


def apache() -> str | None:
    return None if shutil.which("httpd") or shutil.which("apache2") else "Apache isn't installed"


def postgres() -> str | None:
    places = ("/opt/homebrew/opt/postgresql@18/bin", "/usr/local/opt/postgresql@18/bin", "/usr/lib/postgresql/18/bin")
    return None if any(Path(place).exists() for place in places) else "PostgreSQL 18 isn't installed"


def client(name: str) -> str | None:
    """One of the programs in drills/https-clients. That lab knows where to look."""
    asked = subprocess.run([sys.executable, HTTPS / "lab.py", "installed", name], capture_output=True, text=True)
    if asked.returncode not in (0, 3):
        raise RuntimeError(f"can't tell whether {name} is installed: {asked.stderr}")
    return f"{name} isn't installed" if asked.returncode else None


def at(path: str) -> str | None:
    """Some drills name the system's own program by its full path."""
    return None if Path(path).exists() else f"{path} isn't there"


def quantum_safe_server() -> str | None:
    """Our own server runs on this Python. If its OpenSSL is too old, no program can agree on a quantum-safe key with it."""
    return None if ssl.OPENSSL_VERSION_INFO >= (3, 5) else f"our own server needs OpenSSL 3.5 for this, and Python here has {ssl.OPENSSL_VERSION}"


def follows_openssl(name: str) -> bool:
    """Does this program encrypt with OpenSSL, so that OpenSSL's settings reach it? It depends on who built it."""
    def says(*command):
        return subprocess.run(command, capture_output=True, text=True).stdout
    if name == "git":  # it leaves HTTPS to a curl library, of which Ubuntu has two
        helper = f"{says('git', '--exec-path').strip()}/git-remote-https"
        return sys.platform != "darwin" and "libcurl-gnutls" not in says("ldd", helper) and follows_openssl("curl")
    return {"curl": " OpenSSL/" in says("curl", "--version"), "wget": "+ssl/openssl" in says("wget", "--version")}[name]


def wget_with_openssl() -> str | None:
    return missing("wget") or (None if follows_openssl("wget") else "wget was built without OpenSSL here, so OpenSSL's settings mean nothing to it")
