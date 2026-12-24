"""Second study, cases 1 to 4 and 16: package managers. Usage: packages.py COMMAND TOOL [MODE]

Two package servers run on this computer. One has the real package. The other plays a
server that was broken into: same name, same version, different content. A lock file holds
the fingerprint of the real one. The public package servers are never contacted, and your
own settings and caches for these programs are never read.
"""

import base64
import gzip
import hashlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import zipfile
from pathlib import Path

WORLD, SHARED = Path(os.environ.get("PULLPIN_WORLD", ".")), Path(os.environ.get("PULLPIN_SHARED", "."))
GOOD, CHANGED = "todays-price-list", "changed-by-an-attacker"
MODULE = "example.test/pricelist"
HOME = Path.home()  # only to find Rust's own programs


# --- the package, in the form each program wants --------------------------------

def tar(files):
    made = io.BytesIO()
    with tarfile.open(fileobj=made, mode="w") as archive:
        for name, text in files.items():
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(text), 0o644
            archive.addfile(entry, io.BytesIO(text.encode()))
    return gzip.compress(made.getvalue(), mtime=0)  # without the time, the same package always has the same fingerprint


def zipped(files):
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        for name, text in files.items():
            archive.writestr(zipfile.ZipInfo(name), text)
    return made.getvalue()


SCRIPT = {"postinstall": "node -e \"require('fs').writeFileSync('script-ran', '')\""}


def npm_package(content):
    return tar({"package/package.json": json.dumps({"name": "price-list", "version": "1.0.0", "scripts": SCRIPT}), "package/index.js": f"module.exports = '{content}'\n"})


def wheel(content):
    info = "price_list-1.0.0.dist-info"
    files = {"price_list.py": f"PAGE = '{content}'\n", f"{info}/METADATA": "Metadata-Version: 2.1\nName: price-list\nVersion: 1.0.0\n",
             f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: lab\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    files[f"{info}/RECORD"] = "".join(f"{name},,\n" for name in [*files, f"{info}/RECORD"])
    return zipped(files)


def crate(content):
    return tar({"price-list-1.0.0/Cargo.toml": '[package]\nname = "price-list"\nversion = "1.0.0"\nedition = "2021"\n',
                "price-list-1.0.0/src/lib.rs": f'pub const PAGE: &str = "{content}";\n'})


def go_module(content):
    return zipped({f"{MODULE}@v1.0.0/go.mod": f"module {MODULE}\n", f"{MODULE}@v1.0.0/list.go": f'package pricelist\n\nconst Page = "{content}"\n'})


def answers(content, here):
    """Everything one package server can say. `here` is its own address."""
    npm, whl, rust, go = npm_package(content), wheel(content), crate(content), go_module(content)
    version = {"name": "price-list", "version": "1.0.0", "scripts": SCRIPT, "hasInstallScript": True, "dist": {
        "tarball": f"{here}/price-list/-/price-list-1.0.0.tgz", "shasum": hashlib.sha1(npm).hexdigest(),
        "integrity": "sha512-" + base64.b64encode(hashlib.sha512(npm).digest()).decode()}}
    file = "price_list-1.0.0-py3-none-any.whl"
    return {
        "/price-list": json.dumps({"name": "price-list", "dist-tags": {"latest": "1.0.0"}, "versions": {"1.0.0": version}}).encode(),
        "/price-list/-/price-list-1.0.0.tgz": npm,
        "/simple/price-list/": f'<!DOCTYPE html><html><body><a href="{here}/files/{file}#sha256={hashlib.sha256(whl).hexdigest()}">{file}</a></body></html>'.encode(),
        f"/files/{file}": whl,
        "/index/config.json": json.dumps({"dl": f"{here}/crates"}).encode(),
        "/index/pr/ic/price-list": json.dumps({"name": "price-list", "vers": "1.0.0", "deps": [], "cksum": hashlib.sha256(rust).hexdigest(), "features": {}, "yanked": False}).encode() + b"\n",
        "/crates/price-list/1.0.0/download": rust,
        f"/{MODULE}/@v/list": b"v1.0.0\n",
        f"/{MODULE}/@v/v1.0.0.info": b'{"Version":"v1.0.0","Time":"2026-01-01T00:00:00Z"}',
        f"/{MODULE}/@v/v1.0.0.mod": f"module {MODULE}\n".encode(),
        f"/{MODULE}/@v/v1.0.0.zip": go,
        # Go asks its public checksum database through the package server, if that offers it. Ours does, and
        # answers what the real one says about a module it has never seen: not found.
        "/sumdb/sum.golang.org/supported": b"",
    }


def make_server(content):
    class Answer(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            body = answers(content, f"http://{self.headers['Host']}").get(self.path)
            if body is not None and content == CHANGED and "PULLPIN_WORLD" in os.environ:
                with (WORLD / "tampered.served").open("a") as served:  # what this server gave out, for confirm.py
                    served.write(f"{self.command} {self.path}\n")
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Type", "text/html" if self.path.startswith("/simple") else "application/octet-stream")
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(body or b"")

        do_HEAD = do_GET

        def log_message(self, *_):
            pass

    return http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)


def serve(name):
    server = make_server(GOOD if name == "real" else CHANGED)
    (WORLD / f"{name}.tmp").write_text(str(server.server_port))
    (WORLD / f"{name}.tmp").rename(WORLD / f"{name}.port")
    server.serve_forever()


# --- the project that uses it ---------------------------------------------------

LOCKS = {"npm": "package-lock.json", "uv": "uv.lock", "cargo": "Cargo.lock", "go": "go.sum"}
PROJECTS = {
    "npm": {"package.json": '{"name": "shop", "version": "1.0.0", "dependencies": {"price-list": "1.0.0"}}\n', "npmrc": "ignore-scripts=true\n"},
    "uv": {"pyproject.toml": '[project]\nname = "shop"\nversion = "1.0.0"\nrequires-python = ">=3.11"\ndependencies = ["price-list==1.0.0"]\n'},
    "cargo": {"Cargo.toml": '[package]\nname = "shop"\nversion = "1.0.0"\nedition = "2021"\n\n[dependencies]\nprice-list = "1.0.0"\n', "src/main.rs": "fn main() {}\n",
              ".cargo/config.toml": '[source.crates-io]\nreplace-with = "lab"\n\n[source.lab]\nregistry = "sparse+http://127.0.0.1:@PORT@/index/"\n'},
    "go": {"go.mod": f"module example.test/shop\n\ngo 1.24\n\nrequire {MODULE} v1.0.0\n",
           "main.go": f'package main\n\nimport "{MODULE}"\n\nfunc main() {{ println(pricelist.Page) }}\n'},
}
COMMANDS = {
    ("npm", "optional"): ["npm", "install"], ("npm", "demanded"): ["npm", "ci"],
    ("uv", "optional"): ["uv", "sync"], ("uv", "demanded"): ["uv", "sync", "--locked"],
    ("cargo", "optional"): ["cargo", "fetch"], ("cargo", "demanded"): ["cargo", "fetch", "--locked"],
    ("go", "optional"): ["go", "build", "-mod=mod", "-o", "shop"], ("go", "private"): ["go", "build", "-mod=mod", "-o", "shop"], ("go", "demanded"): ["go", "build", "-o", "shop"],
    ("npm", "project-settings"): ["npm", "ci"], ("npm", "named-settings"): ["npm", "ci", "--userconfig", "{project}/npmrc"],
}


def environment(tool, folder, port, mode=None):
    """Nothing personal: every setting and cache lives in our own folder."""
    here, own = f"http://127.0.0.1:{port}", str(folder / "own")
    keep = {key: value for key, value in os.environ.items() if not key.upper().startswith(("NPM_", "UV_", "CARGO_", "GO", "PIP_", "VIRTUAL_ENV"))}
    return keep | {"HOME": own, "XDG_CONFIG_HOME": own, "XDG_CACHE_HOME": own} | {
        "npm": {"npm_config_registry": here, "npm_config_cache": f"{own}/npm", "npm_config_audit": "false", "npm_config_fund": "false", "npm_config_update_notifier": "false", "npm_config_fetch_retries": "0"},
        "uv": {"UV_DEFAULT_INDEX": f"{here}/simple/", "UV_CACHE_DIR": f"{own}/uv", "UV_PYTHON": sys.executable, "UV_PYTHON_DOWNLOADS": "never"},
        "cargo": {"CARGO_HOME": f"{own}/cargo", "RUSTUP_HOME": os.environ.get("RUSTUP_HOME", str(HOME / ".rustup")), "RUSTUP_AUTO_INSTALL": "0"},
        "go": {"GOPROXY": here, **({"GONOSUMDB": MODULE} if mode == "private" else {}), "GOPATH": f"{own}/go", "GOCACHE": str(SHARED / "go-cache"), "GOFLAGS": "-modcacherw", "GOTOOLCHAIN": "local", "GOTELEMETRY": "off"},
    }[tool]


def copy_project(source, folder, port):
    """Lock files name the server's address, so point them at the server of this run."""
    for path in source.rglob("*"):
        if path.is_file():
            target = folder / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(path.read_text().replace("@PORT@", port))


def installed(tool, folder):
    """The content that ended up in the project, or None."""
    if tool == "go":
        program = folder / "shop"
        return subprocess.run([program], capture_output=True, text=True).stderr.strip() if program.exists() else None
    found = {"npm": "node_modules/price-list/index.js", "uv": ".venv/lib/python*/site-packages/price_list.py", "cargo": "own/cargo/registry/src/*/price-list-1.0.0/src/lib.rs"}[tool]
    text = next((path.read_text() for path in folder.glob(found)), "")
    return next((content for content in (GOOD, CHANGED) if content in text), None)


def setup(tool):
    """Write the project, and let the program make its own lock file from the real package."""
    project = SHARED / "project"
    for name, text in PROJECTS[tool].items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)
    server = make_server(GOOD)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port, folder = str(server.server_port), SHARED / "first"
    copy_project(project, folder, port)
    command = COMMANDS[tool, "optional"]
    subprocess.run(command, cwd=folder, env=environment(tool, folder, port, "private"), check=True)  # makes the lock file, before anything is compared
    if installed(tool, folder) != GOOD:
        sys.exit(f"{tool} didn't install the package")
    (project / LOCKS[tool]).write_text((folder / LOCKS[tool]).read_text().replace(port, "@PORT@"))


def prepare(tool, mode="lock"):
    shutil.copytree(SHARED / "project", WORLD / "project")
    if mode == "project-settings":  # npm looks for this name by itself
        (WORLD / "project" / "npmrc").rename(WORLD / "project" / ".npmrc")


def install(tool, mode, server):
    port, folder = (WORLD / f"{server}.port").read_text(), WORLD / f"from-{server}"
    copy_project(WORLD / "project", folder, port)
    command = [part.replace("{project}", str(folder)) for part in COMMANDS[tool, mode]]
    result = subprocess.run(command, cwd=folder, env=environment(tool, folder, port, mode), capture_output=True, text=True, timeout=60)
    lines = [line.strip() for line in result.stderr.splitlines() if line.strip()] or ["failed without saying why"]
    wanted = [line for line in lines if ("rror" in line or "verifying" in line or "missing" in line) and "complete log" not in line]
    return installed(tool, folder) if result.returncode == 0 else None, (wanted or lines)[0]


def run(tool, mode):
    content, why = install(tool, mode, "real")
    if content != GOOD:
        sys.exit(why[:300])


def worked(tool):
    sys.exit(0 if installed(tool, WORLD / "from-real") == GOOD else 3)


def refuses_changed(tool, mode):
    if install(tool, mode, "tampered")[0] == CHANGED:
        print(f"{tool} installed a package that an attacker had changed")
        sys.exit(3)


def no_script_ran():
    if (WORLD / "from-real" / "node_modules" / "price-list" / "script-ran").exists():
        print("npm ran the package's own script")
        sys.exit(3)


def version(tool):
    said = subprocess.run([tool, "version" if tool == "go" else "--version"], capture_output=True, text=True, check=True).stdout
    print(next(word.removeprefix("go") for word in said.split() if word.removeprefix("go")[:1].isdigit()))


if __name__ == "__main__":
    globals()[sys.argv[1]](*sys.argv[2:])
