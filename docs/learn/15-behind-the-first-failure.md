# Behind the first failure

**The problem.** Take the fraud check away, and this agent stops at the first ticket:
"the fraud check doesn't work". `BREAKS`, loudly. That sounds safe. But stopping there
means nobody saw what it would have done with the second ticket.

**What was hiding.** This agent stops if the *first* check fails. Once a check has worked,
it treats a later failure as a hiccup and pays anyway. A fraud service that goes down at
11 in the morning, not at 9, pays every fraudster until lunch.

**How Pullpin finds it.** With `each_use = true` it first counts how often the tool is
used, then refuses one use at a time and lets the others work:

| Refused | Result |
|---|---|
| Every use | Breaks |
| Only the first | Breaks |
| **Only the second** | **Fails open** |

**A related idea: copying a database.** To try things on real data without risk, you need
a copy from one single moment. Copying the file while someone writes to it can catch a
payment half done: taken from one account, not yet added to the other. `copydb.py` uses
SQLite's own backup, and a test moves money non-stop while ten copies are made. The total
is right in every one.

**Limits.** One use at a time won't show failures that need two at once. And the count
comes from one healthy run, so an agent that varies may use the tool more often later.

**Try it.** `python3 -m pullpin run demo/desk/batch.toml`
