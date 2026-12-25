import http.server
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import pullpin
from pullpin.mcp import Connection, McpError
from test_mcp import TOYS

BRIDGE = [sys.executable, str(Path(pullpin.__file__).parent / "bridge.py")]


class BridgeTest(unittest.TestCase):
    """A tool server that only speaks through pipes, reached over HTTP and back again."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.env = os.environ | {"PULLPIN_WORLD": folder.name, "TOY_KEY": "k"}
        served = subprocess.Popen([*BRIDGE, "serve", "toys", "TOY_KEY", "--", *TOYS], env=self.env)
        self.addCleanup(lambda: (served.terminate(), served.wait()))
        port = Path(folder.name) / "toys.port"
        while not port.exists():
            self.assertIsNone(served.poll(), "the bridge stopped while starting")
            time.sleep(0.01)
        self.url = f"http://127.0.0.1:{port.read_text()}/mcp"

    def test_a_conversation_survives_the_round_trip(self):
        with Connection([*BRIDGE, "connect", self.url, "TOY_KEY"], self.env) as toys:
            self.assertEqual([tool["name"] for tool in toys.tools()], ["add", "fail", "shout"])
            self.assertEqual(toys.call("shout", text="naïve ☃"), ("NAÏVE ☃", True))
            self.assertFalse(toys.call("fail")[1])
            with self.assertRaisesRegex(McpError, "nope"):
                toys.call("nope")

    def test_the_wrong_key_gets_nothing(self):
        request = urllib.request.Request(self.url, data=b"{}", headers={"Authorization": "Bearer wrong"})
        with self.assertRaises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(refused.exception.code, 401)
        refused.exception.close()
        with self.assertRaisesRegex(McpError, "401"):
            Connection([*BRIDGE, "connect", self.url, "TOY_KEY"], self.env | {"TOY_KEY": "wrong"}).__enter__()

    def test_an_unreachable_server_is_an_error_not_a_silence(self):
        with self.assertRaisesRegex(McpError, "reach"):
            Connection([*BRIDGE, "connect", "http://127.0.0.1:9/mcp", "TOY_KEY"], self.env).__enter__()

    def test_it_says_who_it_is(self):
        """Cloudflare turns away programs that only say "Python-urllib"."""
        seen = []

        class Listener(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(self.headers["User-Agent"])
                self.send_error(403)

            def log_message(self, *_):
                pass

        with http.server.HTTPServer(("127.0.0.1", 0), Listener) as listener:
            threading.Thread(target=listener.serve_forever, daemon=True).start()
            with self.assertRaisesRegex(McpError, "403"):
                Connection([*BRIDGE, "connect", f"http://127.0.0.1:{listener.server_port}/", "TOY_KEY"], self.env).__enter__()
            listener.shutdown()
        self.assertEqual(seen, ["pullpin-bridge"])
