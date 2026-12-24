"""The small part of the Model Context Protocol that Pullpin needs.

An agent and a tool server exchange one JSON message per line. The agent asks which
tools exist (tools/list) and uses them (tools/call).
"""

import json
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import IO, Any

VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]  # newest first


class McpError(Exception):
    def __init__(self, message: str, code: int = -32603):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    inputs: dict[str, dict]  # each input's name and JSON type; all are required
    run: Callable[..., str]

    def describe(self) -> dict:
        schema = {"type": "object", "properties": self.inputs, "required": list(self.inputs), "additionalProperties": False}
        return {"name": self.name, "description": self.description, "inputSchema": schema}


# --- the server's side --------------------------------------------------------

class ToolServer:
    def __init__(self, name: str, tools: list[Tool]):
        self.name = name
        self.tools = {tool.name: tool for tool in tools}

    def serve(self, incoming: IO[str], outgoing: IO[str]) -> None:
        for line in incoming:
            answer = self.answer(line)
            if answer is not None:
                outgoing.write(answer + "\n")
                outgoing.flush()

    def answer(self, line: str) -> str | None:
        number = None
        try:
            message = understand(line)
            number = message.get("id")
            if "id" not in message:
                return None  # a notification: nobody is waiting for an answer
            reply = {"result": self.handle(message["method"], message.get("params") or {})}
        except McpError as problem:
            reply = {"error": {"code": problem.code, "message": str(problem)}}
        return json.dumps({"jsonrpc": "2.0", "id": number} | reply)

    def handle(self, method: str, params: dict) -> dict:
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0],
                    "capabilities": {"tools": {}}, "serverInfo": {"name": self.name, "version": "1"}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [tool.describe() for tool in self.tools.values()]}
        if method == "tools/call":
            return self.call(params.get("name"), params.get("arguments") or {})
        raise McpError(f"Method not found: {method}", -32601)

    def call(self, name: str, arguments: dict) -> dict:
        tool = self.tools.get(name)
        if tool is None:
            raise McpError(f"Unknown tool: {name}", -32602)
        if set(arguments) != set(tool.inputs):
            raise McpError(f"{name} needs exactly these inputs: {', '.join(tool.inputs) or 'none'}", -32602)
        try:
            said, failed = tool.run(**arguments), False
        except Exception as problem:  # a tool's own failure is something the agent should read
            said, failed = f"{type(problem).__name__}: {problem}", True
        return {"content": [{"type": "text", "text": str(said)}], "isError": failed}


def understand(line: str) -> dict:
    try:
        message = json.loads(line)
    except ValueError:
        raise McpError("Parse error", -32700) from None
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        raise McpError("Invalid request", -32600)
    return message


# --- the agent's side ---------------------------------------------------------

class Connection:
    """Start a tool server and talk to it. Use it in a with statement."""

    def __init__(self, command: list[str], env: Mapping[str, str]):
        self.command, self.env, self.count = command, env, 0

    def __enter__(self) -> "Connection":
        self.process = subprocess.Popen(self.command, env=dict(self.env), text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            self.request("initialize", protocolVersion=VERSIONS[0], capabilities={}, clientInfo={"name": "pullpin", "version": "1"})
            self.send({"method": "notifications/initialized"})
        except McpError:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_) -> None:
        for pipe in (self.process.stdin, self.process.stdout):
            try:
                pipe.close()
            except BrokenPipeError:
                pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def tools(self) -> list[dict]:
        return self.request("tools/list")["tools"]

    def call(self, name: str, **arguments: Any) -> tuple[str, bool]:
        """What the tool said, and whether it worked."""
        result = self.request("tools/call", name=name, arguments=arguments)
        return "\n".join(part.get("text", "") for part in result["content"]), not result.get("isError", False)

    def request(self, method: str, **params: Any) -> dict:
        self.count += 1
        self.send({"id": self.count, "method": method, "params": params})
        while line := self.process.stdout.readline():
            message = json.loads(line)
            if message.get("id") == self.count:
                if "error" in message:
                    raise McpError(message["error"]["message"], message["error"]["code"])
                return message["result"]
        raise McpError("the tool server stopped")

    def send(self, message: dict) -> None:
        try:
            self.process.stdin.write(json.dumps({"jsonrpc": "2.0"} | message) + "\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            raise McpError("the tool server stopped") from None
