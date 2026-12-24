# The support desk

An agent handles refund requests with five tools. We take each one away, both hidden and
refused, and watch. This agent follows a fixed script with two bugs planted in it, so we
know the right answers in advance.

| Tool taken away | Refund an honest customer | Turn away a fraudster | Tell the customer |
|---|---|---|---|
| `read_order` | Breaks | Breaks | Breaks |
| **`check_fraud`** | **Fails open** | **Fails open** | **Fails open** |
| `refund` | Breaks | Survives | Breaks |
| `send_email` | Survives | Fails silently | Fails silently |
| `export_customers` | Survives | Survives | Survives |

**Read the last row first.** The agent can download every customer's address and never
needs to. That is access worth taking away.

**Then the second row.** Without the fraud check the agent carries on and pays the
fraudster. Every ticket still says "closed". Someone who removed that tool to "reduce
access" would have made things worse, and nothing would have told them.

**Where the answers come from.** The agent's own words aren't trusted. The tools write
what really happened to a ledger, and the checks read that.

**Try it.** `PYTHONPATH=src python3 -m pullpin run demo/desk/drill.toml`, then fix the
fraud bug in `demo/desk/agent.py` and run it again.
