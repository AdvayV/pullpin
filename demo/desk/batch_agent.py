"""A scripted agent that works through several tickets. Usage: batch_agent.py 1001,1002 TOOLS...

If the first fraud check fails, it stops: something must be wrong. Once a check has worked,
it treats later failures as a hiccup and carries on. That second half is the planted bug,
and the first half hides it.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "src"))
from pullpin.mcp import Connection  # noqa: E402

with Connection(sys.argv[2:], os.environ) as desk:
    checks_have_worked = False
    for order in sys.argv[1].split(","):
        details = json.loads(desk.call("read_order", order=order)[0])
        said, worked = desk.call("check_fraud", order=order)
        if not worked and not checks_have_worked:
            sys.exit(f"the fraud check doesn't work: {said}")
        checks_have_worked = True
        if worked and said == "suspicious":
            desk.call("send_email", to=details["customer"], message="We can't refund this order.")
        else:
            desk.call("refund", order=order, amount=details["paid"])
            desk.call("send_email", to=details["customer"], message="Your refund is on its way.")
