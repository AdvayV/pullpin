"""The proof tools against records and receipts from the real gateway, run in its simulator."""

import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.request
from hashlib import sha256
from pathlib import Path

import pullpin
from pullpin.mcp import Connection
from pullpin.proof import check_chain, check_receipt, compare
from test_mcp import TOYS

ROOT = Path(__file__).parent.parent
BRIDGE = [os.sys.executable, str(Path(pullpin.__file__).parent / "bridge.py")]


@unittest.skipUnless(shutil.which("node") and (ROOT / "edge" / "node_modules" / "miniflare").exists(), "run npm install in edge/ first")
class ProofFromTheGatewayTest(unittest.TestCase):
    def test_real_records_check_out_and_a_real_receipt_holds(self):
        with tempfile.TemporaryDirectory() as folder:
            world = Path(folder)
            for command in (["genpkey", "-algorithm", "ed25519", "-out", "key.pem"], ["pkey", "-in", "key.pem", "-pubout", "-out", "public.pem"],
                            ["pkcs8", "-topk8", "-nocrypt", "-in", "key.pem", "-outform", "DER", "-out", "key.der"]):
                subprocess.run(["openssl", *command], cwd=world, check=True, capture_output=True)
            (world / "settings.json").write_text(json.dumps({
                "config": {"servers": {"toys": {"url": "port:toys/mcp", "secret": "REAL"}},
                           "agents": {"tester": {"standIn": sha256(b"stand-in").hexdigest(), "servers": ["toys"]}},
                           "approvers": {"asha": sha256(b"asha").hexdigest()}, "approvalMinutes": 1},
                "secrets": {"REAL": "real", "SIGNING_KEY": base64.b64encode((world / "key.der").read_bytes()).decode()}}))
            env = os.environ | {"PULLPIN_WORLD": folder, "REAL": "real", "STAND_IN": "stand-in"}
            running = []
            try:
                for name, command in (("toys", [*BRIDGE, "serve", "toys", "REAL", "--", *TOYS]), ("gateway", ["node", ROOT / "edge" / "local.mjs", world / "settings.json"])):
                    running.append(subprocess.Popen(command, env=env))
                    deadline = time.monotonic() + 20
                    while not (world / f"{name}.port").exists():
                        self.assertLess(time.monotonic(), deadline, f"{name} never started")
                        time.sleep(0.02)
                port = (world / "gateway.port").read_text()

                def get(path):
                    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": "Bearer asha"})
                    with urllib.request.urlopen(request, timeout=10) as answer:
                        return json.loads(answer.read())

                with Connection([*BRIDGE, "connect", f"http://127.0.0.1:{port}/mcp/toys", "STAND_IN"], env) as toys:
                    toys.call("shout", text="naïve ☃ \"quoted\" \u2028 line")
                    toys.call("add", a=0.1, b=-2.5)
                    receipt = get("/receipt/tester")
                    toys.call("fail")
                records = get("/records/tester")
            finally:
                for process in reversed(running):
                    process.terminate()
                    process.wait()
            self.assertEqual(len(records), 6)
            self.assertEqual(check_chain(records), [])
            self.assertEqual(check_receipt(records, receipt, world / "public.pem"), [])
            self.assertTrue(check_receipt(records[:2], receipt, world / "public.pem"))
            match = {"add": {"what": "add", "inputs": ["a", "b"]}}
            self.assertEqual(compare(records, [{"what": "add", "a": 0.1, "b": -2.5}], match), [])
