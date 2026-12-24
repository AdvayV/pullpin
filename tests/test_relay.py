import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pullpin
from pullpin.mcp import Connection, McpError
from test_mcp import TOYS

RELAY = [sys.executable, str(Path(pullpin.__file__).parent / "relay.py"), "toys", "--", *TOYS]


class RelayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.world = Path(folder.name)

    def through(self, *rules):
        return Connection(RELAY, os.environ | {"PULLPIN_WORLD": str(self.world), "PULLPIN_RULES": json.dumps(rules)})

    def calls(self):
        return [json.loads(line) for line in (self.world / "toys.calls").read_text().splitlines()]

    def in_play(self):
        return (self.world / "toys.removed").exists()

    def test_an_agent_cannot_tell_the_relay_is_there(self):
        script = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": "two", "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "shout", "arguments": {"text": "naïve ☃"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "nope"}},
            {"jsonrpc": "2.0", "id": 5, "method": "unheard/of"},
        ]
        said = "".join(json.dumps(message) + "\n" for message in script) + "not json\n"
        env = os.environ | {"PULLPIN_WORLD": str(self.world)}
        direct, relayed = (subprocess.run(c, input=said, env=env, capture_output=True, text=True).stdout for c in (TOYS, RELAY))
        self.assertEqual(sorted(direct.splitlines()), sorted(relayed.splitlines()))
        self.assertEqual(len(direct.splitlines()), 6)

    def test_writes_down_every_call_and_its_result(self):
        with self.through() as toys:
            toys.call("add", a=1, b=2)
            toys.call("fail")
        first, second = self.calls()
        self.assertEqual((first["tool"], first["arguments"], first["outcome"], first["said"]), ("add", {"a": 1, "b": 2}, "done", "3"))
        self.assertEqual(second["outcome"], "failed")

    def test_a_hidden_tool_is_gone_from_the_list_and_cannot_be_called(self):
        with self.through({"tool": "add", "how": "hidden"}) as toys:
            self.assertEqual([tool["name"] for tool in toys.tools()], ["fail", "shout"])
            with self.assertRaisesRegex(McpError, "add"):
                toys.call("add", a=1, b=2)
        self.assertEqual(self.calls()[0]["outcome"], "hidden")
        self.assertTrue(self.in_play())

    def test_a_refused_tool_is_listed_but_says_no(self):
        with self.through({"tool": "add", "how": "refused"}) as toys:
            self.assertEqual(len(toys.tools()), 3)
            said, worked = toys.call("add", a=1, b=2)
            self.assertEqual(toys.call("shout", text="hi"), ("HI", True))
        self.assertFalse(worked)
        self.assertIn("denied", said.lower())
        self.assertEqual([call["outcome"] for call in self.calls()], ["refused", "done"])

    def test_a_rule_for_a_tool_that_does_not_exist_is_never_in_play(self):
        with self.through({"tool": "ad", "how": "hidden"}) as toys:
            toys.tools()
        self.assertFalse(self.in_play())

    def received_by_the_server(self, *lines):
        """Put a server behind the relay that only writes down exactly what reaches it."""
        record = [sys.executable, "-c", "import os, sys; open(os.environ['PULLPIN_WORLD'] + '/heard', 'w').write(sys.stdin.read())"]
        env = os.environ | {"PULLPIN_WORLD": str(self.world), "PULLPIN_RULES": json.dumps([{"tool": "add", "how": "refused"}])}
        said = subprocess.run([*RELAY[:4], *record], input="\n".join(lines) + "\n", env=env, capture_output=True, text=True).stdout
        return (self.world / "heard").read_text(), said

    def test_a_batch_of_messages_cannot_carry_a_removed_tool_past(self):
        call = '{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"add","arguments":{}}}'
        heard, said = self.received_by_the_server(f"[{call}]", "add, not even json")
        self.assertEqual(heard, "")
        self.assertEqual(said.count('"error"'), 2)

    def test_the_server_gets_exactly_the_name_that_was_judged(self):
        """With a name given twice, a server might use the first while we judged the last."""
        heard, _ = self.received_by_the_server(
            '{"jsonrpc":"2.0","id":8,"method":"tools/call","params":{"name":"add","name":"shout","arguments":{}}}')
        self.assertNotIn("add", heard)
        self.assertIn("shout", heard)

    def test_the_relay_ends_when_the_agent_leaves(self):
        done = subprocess.run(RELAY, input="", env=os.environ | {"PULLPIN_WORLD": str(self.world)}, timeout=10)
        self.assertEqual(done.returncode, 0)
