import json
import os
import sys
import unittest
from pathlib import Path

from pullpin.mcp import Connection, McpError
from toy_tools import SERVER

TOYS = [sys.executable, str(Path(__file__).parent / "toy_tools.py")]


def ask(method, params=None, number=1):
    return json.loads(SERVER.answer(json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params or {}})))


class ToolServerTest(unittest.TestCase):
    def test_agrees_on_a_version_it_knows(self):
        self.assertEqual(ask("initialize", {"protocolVersion": "2025-03-26"})["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(ask("initialize", {"protocolVersion": "1999-01-01"})["result"]["protocolVersion"], "2025-06-18")

    def test_lists_its_tools_with_their_inputs(self):
        tool = ask("tools/list")["result"]["tools"][0]
        self.assertEqual((tool["name"], tool["inputSchema"]["required"]), ("add", ["a", "b"]))

    def test_runs_a_tool(self):
        result = ask("tools/call", {"name": "add", "arguments": {"a": 2, "b": 3}})["result"]
        self.assertEqual((result["content"][0]["text"], result["isError"]), ("5", False))

    def test_a_tool_that_fails_is_a_result_the_agent_can_read(self):
        result = ask("tools/call", {"name": "fail", "arguments": {}})["result"]
        self.assertTrue(result["isError"])
        self.assertIn("shelf", result["content"][0]["text"])

    def test_refuses_what_it_does_not_understand(self):
        for line, code in {
            "not json": -32700,
            "[]": -32600,
            '{"id": 1, "method": "ping"}': -32600,
            '{"jsonrpc": "2.0", "id": 1}': -32600,
            '{"jsonrpc": "2.0", "id": 1, "method": "fly"}': -32601,
            '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "nope"}}': -32602,
            '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "add", "arguments": {"a": 1}}}': -32602,
            '{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "add", "arguments": {"a": 1, "b": 2, "c": 3}}}': -32602,
        }.items():
            with self.subTest(line):
                self.assertEqual(json.loads(SERVER.answer(line))["error"]["code"], code)

    def test_never_answers_a_notification(self):
        self.assertIsNone(SERVER.answer('{"jsonrpc": "2.0", "method": "notifications/initialized"}'))


class ConnectionTest(unittest.TestCase):
    def test_talks_to_a_real_server_process(self):
        with Connection(TOYS, os.environ) as toys:
            self.assertEqual([tool["name"] for tool in toys.tools()], ["add", "fail", "shout"])
            self.assertEqual(toys.call("add", a=20, b=22), ("42", True))
            self.assertEqual(toys.call("fail")[1], False)
            with self.assertRaisesRegex(McpError, "nope"):
                toys.call("nope")

    def test_says_so_when_the_server_dies(self):
        with self.assertRaisesRegex(McpError, "stopped"):
            Connection([sys.executable, "-c", "pass"], os.environ).__enter__()
