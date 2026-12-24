"""Attacks that worked once. A reviewer (a Sonnet subagent) found them on 25 December 2026."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from pullpin.growth import growth
from pullpin.proof import stale_rules

ROOT = Path(__file__).parent.parent
BASE = {
    "servers": {"desk": {"url": "https://desk/mcp", "secret": "K"}},
    "agents": {"support": {"standIn": "a" * 64, "servers": ["desk"], "budget": 10, "prices": {"refund": 4},
                           "rules": [{"server": "desk", "tool": "refund", "how": "limited", "input": "amount", "most": 50}],
                           "approval": [{"server": "desk", "tool": "refund", "recheck": {"tool": "read", "inputs": ["order"]}}],
                           "delay": [{"server": "desk", "tool": "email", "seconds": 3600}]},
               "intern": {"standIn": "b" * 64, "servers": []}},
    "approvers": {"asha": "c" * 64}, "approvalMinutes": 10}


class WiderAccessTest(unittest.TestCase):
    def said(self, change):
        new = copy.deepcopy(BASE)
        change(new["agents"]["support"], new)
        found = growth(BASE, new)
        self.assertTrue(found, "growth said nothing about wider access")

    def test_another_key_for_an_agent(self):
        self.said(lambda a, c: a.update(standIn="d" * 64))

    def test_a_key_shared_shared_with_a_weaker_agent(self):
        self.said(lambda a, c: a.update(standIn="b" * 64))  # the intern's key now acts as support

    def test_negative_price(self):
        self.said(lambda a, c: a["prices"].update(read=-100))

    def test_a_shorter_delay_put_first(self):
        self.said(lambda a, c: a["delay"].insert(0, {"server": "desk", "tool": "email", "seconds": 0.001}))

    def test_an_approval_without_recheck_put_first(self):
        self.said(lambda a, c: a["approval"].insert(0, {"server": "desk", "tool": "refund"}))

    def test_a_free_price_put_first_under_another_spelling(self):
        self.said(lambda a, c: a.update(prices={"REFUND": 0, "refund": 4}))

    def test_a_second_kind_of_limit_added_beside_most(self):
        self.said(lambda a, c: a["rules"][0].update(only=[1000000]))  # the gateway then ignores "most"


class StaleRulesTest(unittest.TestCase):
    def test_a_rule_for_another_server_is_not_redundant(self):
        rules = [{"server": "desk", "tool": "refund", "how": "refused"}, {"server": "bank", "tool": "refund", "how": "refused"}]
        self.assertEqual(stale_rules(rules, [{"name": "refund"}]), [])

    def test_a_rule_the_gateway_enforces_is_not_gone(self):
        self.assertEqual(stale_rules([{"server": "desk", "tool": "Refund", "how": "refused"}], [{"name": "refund"}]), [])


class BridgeTest(unittest.TestCase):
    def test_the_tool_server_gets_what_the_gateway_sent(self):
        with tempfile.TemporaryDirectory() as folder:
            echo = "import sys\nfor line in sys.stdin.buffer: sys.stdout.buffer.write(line); sys.stdout.flush()"
            bridge = subprocess.Popen([sys.executable, str(ROOT / "src" / "pullpin" / "bridge.py"), "serve", "x", "KEY", "--", sys.executable, "-c", echo],
                                      env=os.environ | {"KEY": "k", "PULLPIN_WORLD": folder}, stderr=subprocess.DEVNULL, start_new_session=True)
            try:
                port = Path(folder) / "x.port"
                for _ in range(200):
                    if port.exists():
                        break
                    time.sleep(0.02)
                sent = '{"id":1,"to":"a\u2028b"}'.encode()  # JSON.stringify leaves U+2028 as it is
                request = urllib.request.Request(f"http://127.0.0.1:{port.read_text()}/", sent, {"Authorization": "Bearer k"})
                with urllib.request.urlopen(request, timeout=5) as answer:
                    got = json.loads(answer.read())
                self.assertEqual(got["to"], "a\u2028b")
            finally:
                os.killpg(bridge.pid, 9)
                bridge.wait()


if __name__ == "__main__":
    unittest.main()
