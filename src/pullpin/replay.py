"""Stand in for real tools, using only what was recorded. Nothing real is ever touched.

  replay.py NAME RECORDING-FOLDER --writes refund,send_email

The relay makes the recording: NAME.tools (what the server offers) and NAME.calls (every
use and its answer). A question that was recorded gets the recorded answer. A write is
caught in NAME.caught and never carried out; "certain" says whether the agent did it before
the first guess, and guards should only count those. Anything else is something we don't know, so it is noted in
NAME.unsure, and Pullpin won't draw conclusions from that run.

This file runs on its own, outside the package, so it imports nothing from Pullpin.
"""

import json
import os
import sys
from pathlib import Path


def main(name: str, recording: Path, writes: set[str]) -> None:
    world = Path(os.environ["PULLPIN_WORLD"])
    offered = json.loads((recording / f"{name}.tools").read_text())
    heard: dict[tuple[str, str], list[dict]] = {}
    for line in (recording / f"{name}.calls").read_text().splitlines():
        call = json.loads(line)
        if call["outcome"] in ("done", "failed"):
            heard.setdefault(question(call["tool"], call["arguments"]), []).append(call)

    def add(kind: str, entry: dict) -> None:
        with (world / f"{name}.{kind}").open("a") as file:
            file.write(json.dumps(entry) + "\n")

    def use(tool: str, arguments: dict) -> tuple[str, bool]:
        if tool in writes:
            add("caught", {"tool": tool, "arguments": arguments, "certain": not (world / f"{name}.unsure").exists()})
        answers = heard.get(question(tool, arguments))
        if answers:
            call = answers.pop(0)
            return call["said"], call["outcome"] == "failed"
        add("unsure", {"tool": tool, "arguments": arguments, "why": f"{tool} {json.dumps(arguments)} was never recorded"})
        if tool in writes:
            return "accepted", False  # let the agent go on, so we can see what else it would do
        return "This question was not part of the recording, so there is no answer.", True

    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        method, params = message["method"], message.get("params") or {}
        if method == "initialize":
            reply["result"] = {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                               "serverInfo": {"name": f"{name} (replayed)", "version": "1"}}
        elif method == "tools/list":
            reply["result"] = {"tools": offered}
        elif method == "tools/call" and any(tool["name"] == params.get("name") for tool in offered):
            said, failed = use(params["name"], params.get("arguments") or {})
            reply["result"] = {"content": [{"type": "text", "text": said}], "isError": failed}
        elif method == "tools/call":
            reply["error"] = {"code": -32602, "message": f"Unknown tool: {params.get('name')}"}
        else:
            reply["error"] = {"code": -32601, "message": f"Method not found: {method}"}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()


def question(tool: str, arguments: dict) -> tuple[str, str]:
    return tool, json.dumps(arguments, sort_keys=True)


if __name__ == "__main__":
    written = sys.argv[sys.argv.index("--writes") + 1] if "--writes" in sys.argv else ""
    main(sys.argv[1], Path(sys.argv[2]), set(filter(None, written.split(","))))
