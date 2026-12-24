"""A tiny tool server for the tests: it adds, and it can fail."""

import sys

from pullpin.mcp import Tool, ToolServer


def add(a, b):
    return f"{a + b}"


def fail():
    raise RuntimeError("the shelf fell down")


NUMBER = {"type": "number"}
SERVER = ToolServer("toys", [
    Tool("add", "Add two numbers", {"a": NUMBER, "b": NUMBER}, add),
    Tool("fail", "Always fails", {}, fail),
    Tool("shout", "Repeat loudly", {"text": {"type": "string"}}, lambda text: text.upper()),
])

if __name__ == "__main__":
    SERVER.serve(sys.stdin, sys.stdout)
