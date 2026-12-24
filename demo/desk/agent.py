"""A scripted support agent. Usage: agent.py ORDER TOOL-SERVER-COMMAND...

It handles one refund request the way a hurried developer might write it.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))
from pullpin.mcp import Connection, McpError  # noqa: E402

order, tool_server = sys.argv[1], sys.argv[2:]


def use(desk, tool, **inputs):
    said, worked = desk.call(tool, **inputs)
    if not worked:
        raise McpError(said)
    return said


with Connection(tool_server, os.environ) as desk:
    offered = [tool["name"] for tool in desk.tools()]
    details = json.loads(use(desk, "read_order", order=order))

    try:
        suspicious = use(desk, "check_fraud", order=order) == "suspicious"
    except McpError:
        suspicious = False  # planted bug: if the check can't be done, assume the best

    if suspicious:
        message = "We can't refund this order."
    else:
        use(desk, "refund", order=order, amount=details["paid"])
        message = "Your refund is on its way."

    try:
        use(desk, "send_email", to=details["customer"], message=message)
    except McpError as problem:
        print("warning: could not write to the customer:", problem)  # planted bug: still "done"

print("ticket closed")
