"""Let a tool server that speaks through pipes be reached over HTTP, and the other way round.

  bridge.py serve NAME KEY-VARIABLE -- COMMAND...   offer the tool server over HTTP
  bridge.py connect URL KEY-VARIABLE                look like a tool server, but ask URL

Keys are named by the variable that holds them, so they never show up in a process list.
This file runs on its own, outside the package, so it imports nothing from Pullpin.
"""

import hmac
import http.server
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path


def serve(name: str, key_variable: str, command: list[str]) -> None:
    key = os.environ[key_variable]
    tools = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    one_at_a_time = threading.Lock()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            line = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {key}".encode()):
                return self.reply(401, '{"error": "wrong key"}')
            try:
                expects_answer = "id" in json.loads(line)
            except (ValueError, TypeError):
                expects_answer = True  # the tool server will explain what is wrong with it
            with one_at_a_time:
                tools.stdin.write(line.replace("\r", " ").replace("\n", " ") + "\n")  # splitlines() would also break at characters inside a text
                tools.stdin.flush()
                answer = tools.stdout.readline() if expects_answer else ""
            if expects_answer and not answer:
                return self.reply(502, '{"error": "the tool server stopped"}')
            self.reply(200 if expects_answer else 202, answer)

        def reply(self, status, text):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port_file = Path(os.environ["PULLPIN_WORLD"]) / f"{name}.port"
    port_file.with_suffix(".tmp").write_text(str(server.server_port))
    port_file.with_suffix(".tmp").rename(port_file)
    server.serve_forever()


def connect(url: str, key_variable: str) -> None:
    if url.startswith("{world}/"):  # "{world}/NAME.port/path": the port is only known once it runs
        name, _, path = url.removeprefix("{world}/").partition("/")
        url = f"http://127.0.0.1:{(Path(os.environ['PULLPIN_WORLD']) / name).read_text()}/{path}"
    headers = {"Authorization": f"Bearer {os.environ[key_variable]}", "Content-Type": "application/json",
               "Accept": "application/json, text/event-stream",
               "User-Agent": "pullpin-bridge"}  # Cloudflare turns away "Python-urllib"
    for line in sys.stdin:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, line.encode(), headers), timeout=60) as response:
                answer = response.read().decode().strip()
        except urllib.error.HTTPError as refused:
            with refused:
                answer = trouble(line, f"refused with {refused.code}: {refused.read().decode()[:200]}")
        except OSError as problem:
            answer = trouble(line, f"can't reach the tool server: {problem}")
        if answer:
            sys.stdout.write(answer + "\n")
            sys.stdout.flush()


def trouble(line: str, why: str) -> str:
    try:
        number = json.loads(line).get("id")
    except (ValueError, AttributeError):
        number = None
    return "" if number is None else json.dumps({"jsonrpc": "2.0", "id": number, "error": {"code": -32000, "message": why}})


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    if sys.argv[1] == "serve":
        serve(sys.argv[2], sys.argv[3], sys.argv[sys.argv.index("--") + 1:])
    else:
        connect(sys.argv[2], sys.argv[3])
