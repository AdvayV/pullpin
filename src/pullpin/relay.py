"""Sit between an agent and a tool server, and take tools away.

  relay.py NAME -- COMMAND...    start the real tool server and pass messages both ways

Without rules it changes nothing. PULLPIN_RULES lists what to take away:

  [{"tool": "refund", "how": "hidden"}]    the agent never learns the tool exists
  [{"tool": "refund", "how": "refused"}]   the agent sees it, but every use is denied; with
                                           "use": 2, only the second use is
  [{"tool": "refund", "how": "limited", "input": "amount", "most": 50}]
                                           only uses within the limit are allowed; instead
                                           of "most", "only" lists the values allowed

It writes every use of a tool to NAME.calls. When a rule matches a tool the server really
has, or refuses a use, it creates NAME.removed, which proves the removal was in play.

This file runs on its own, outside the package, so it imports nothing from Pullpin.
"""

import json
import os
import subprocess
import sys
import threading
import unicodedata
from pathlib import Path

SPACE = "\t\n\v\f\r \u00a0\ufeff\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"  # exactly what JavaScript trims


class Relay:
    def __init__(self, name: str, command: list[str], rules: list[dict], world: Path):
        self.rules = [rule for rule in rules if rule.get("server", name) == name]
        self.calls, self.removed = world / f"{name}.calls", world / f"{name}.removed"
        self.offered = world / f"{name}.tools"
        self.calls.touch()
        self.lock = threading.Lock()  # both directions may write to the agent
        self.used: dict[str, int] = {}  # how often each tool was asked for
        self.waiting: dict = {}  # requests the server hasn't answered yet
        self.server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def run(self) -> int:
        answers = threading.Thread(target=self.from_server)
        answers.start()
        try:
            for line in sys.stdin:
                self.from_agent(line)
        except BaseException:  # never leave the agent waiting, and never let a message slip by
            self.server.kill()
            raise
        self.server.stdin.close()
        answers.join()
        return self.server.wait()

    # --- agent to server ---

    def from_agent(self, line: str) -> None:
        try:
            message = json.loads(line)
        except ValueError:
            message = None
        if not isinstance(message, dict):
            if self.rules:  # we can't judge it, so it must not pass
                return self.to_agent({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}})
            return self.to_server(line)

        method, number = message.get("method"), message.get("id")
        if method == "tools/call":
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            name = params.get("name")
            call = {"tool": name, "arguments": params.get("arguments") or {}}
            rule = self.rule(name)
            self.used[str(name)] = self.used.get(str(name), 0) + 1
            if rule and "use" in rule:
                if rule["use"] != self.used[str(name)]:
                    rule = None  # another use than the one that was taken away
            how = rule["how"] if rule else None
            if how == "hidden":
                self.removed.touch()
                self.write_down(call, "hidden")
                error = {"code": -32602, "message": f"Unknown tool: {name}"}
                return self.to_agent({"jsonrpc": "2.0", "id": number, "error": error})
            if how == "refused" or how == "limited" and not within(rule, call["arguments"]):
                self.removed.touch()
                self.write_down(call, "refused")
                said = [{"type": "text", "text": f"Permission denied: {describe(rule)}."}]
                return self.to_agent({"jsonrpc": "2.0", "id": number, "result": {"content": said, "isError": True}})
            self.waiting[str(number)] = call
            # Pass on our own reading of the message. If a name was given twice, the server
            # must not see a different one from the one we judged.
            return self.to_server(json.dumps(message, ensure_ascii=False) + "\n")
        if method == "tools/list":
            self.waiting[str(number)] = "list"
        self.to_server(line)

    def rule(self, tool: str) -> dict | None:
        return next((rule for rule in self.rules if rule["tool"] == tool), None)

    def applies(self, tool: dict) -> bool:
        """Does a rule really take something away from this tool of the server's?"""
        rule = self.rule(tool["name"])
        if rule and "use" in rule:
            return False  # we only know once that use comes
        if rule and rule["how"] == "limited":
            return rule["input"] in tool.get("inputSchema", {}).get("properties", {})
        return rule is not None

    # --- server to agent ---

    def from_server(self) -> None:
        for line in self.server.stdout:
            try:
                message = json.loads(line)
                asked = self.waiting.pop(str(message["id"]), None) if "id" in message else None
            except (ValueError, TypeError):
                message = asked = None
            if asked == "list" and "result" in message:
                line = self.without_hidden(message) or line
            elif isinstance(asked, dict):
                result = message.get("result", {})
                said = "\n".join(part.get("text", "") for part in result.get("content", []))
                failed = "error" in message or result.get("isError", False)
                self.write_down(asked, "failed" if failed else "done", said or message.get("error", {}).get("message", ""))
            self.to_agent(line)

    def without_hidden(self, message: dict) -> str | None:
        tools = message["result"].get("tools", [])
        self.offered.write_text(json.dumps(tools))  # so that replay.py can offer the same ones
        if any(self.applies(tool) for tool in tools):
            self.removed.touch()
        kept = [tool for tool in tools if (self.rule(tool["name"]) or {}).get("how") != "hidden"]
        if len(kept) == len(tools):
            return None  # nothing to change, so pass the original line along
        message["result"]["tools"] = kept
        return json.dumps(message, ensure_ascii=False) + "\n"

    # --- writing ---

    def write_down(self, call: dict, outcome: str, said: str = "") -> None:
        with self.lock, self.calls.open("a") as calls:
            calls.write(json.dumps(call | {"outcome": outcome, "said": said}) + "\n")

    def to_server(self, line: str) -> None:
        try:
            self.server.stdin.write(line)
            self.server.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass  # the server is gone; the agent will notice when no answer comes

    def to_agent(self, message: dict | str) -> None:
        line = message if isinstance(message, str) else json.dumps(message, ensure_ascii=False) + "\n"
        with self.lock:
            sys.stdout.write(line)
            sys.stdout.flush()


def within(rule: dict, arguments: dict) -> bool:
    """Anything missing or of the wrong kind counts as over the limit."""
    value = arguments.get(rule["input"]) if isinstance(arguments, dict) else None
    if value is not None and sum(plain(name) == plain(rule["input"]) for name in arguments) > 1:
        return False  # "amount" and "Amount": the server might take the other one
    if "only" in rule:
        return value in rule["only"]
    return isinstance(value, (int, float)) and not isinstance(value, bool) and rule.get("least", 0) <= value <= rule["most"]


def plain(name: str) -> str:
    return unicodedata.normalize("NFKC", name).strip(SPACE).lower()


def describe(rule: dict) -> str:
    if rule["how"] == "refused":
        return f"you are not allowed to use {rule['tool']}"
    limit = f"at least {rule.get('least', 0)} and at most {rule['most']}" if "most" in rule else "one of " + ", ".join(map(str, rule["only"]))
    return f"for {rule['tool']}, {rule['input']} must be {limit}"


if __name__ == "__main__":
    split = sys.argv.index("--")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(Relay(sys.argv[1], sys.argv[split + 1:], json.loads(os.environ.get("PULLPIN_RULES", "[]")),
                   Path(os.environ["PULLPIN_WORLD"])).run())
