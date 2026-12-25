# Acting on the advice, carefully

The gateway can now take a tool away while it runs, and has four ways to be careful.

**1. A trial that undoes itself.** A person removes a tool with a trial period. If the
agent keeps asking for it during the trial, it was needed after all, and it comes back by
itself. How often it must ask is up to the person (`restoreAfter`). *After* the trial nothing comes
back without a person. Otherwise a hijacked agent could get any tool back just by asking often enough.

**2. A shared budget.** Each use of a tool can have a price. All agents in a group spend
from one daily budget, so ten agents can't each do "just a little" harm.

**3. A pause before what can't be undone.** The action waits, a person can see it and stop
it, and only then may it happen. Ordinary actions aren't slowed down. Once a person has stopped
something, waiting isn't enough any more for that tool: each action needs an approval, until a
person gives the tool back with `/restore`. Otherwise the agent could change a detail and ask again
at three in the morning.

**4. Has the world changed?** Someone approves a refund because the order says 30 was paid.
If the order says something else by the time the refund happens, the approval no longer
counts. The gateway looks at the order when the refund is asked for, shows it to the person, and
looks again just before it happens.

**Watching the settings themselves.** `python3 -m pullpin growth old.json new.json` fails if
a change gives anyone more access: a raised limit, a dropped approval, a new approver, a
server that points elsewhere. It also reports settings it doesn't know. A check that stays
quiet about what it doesn't understand is easy to walk around.

**Limits.** The fingerprint covers what you tell it to look at, and there is a tiny gap
between looking and acting. The budget resets at midnight UTC, so a burst around midnight
can spend two days' worth.

**Try it.** Read the tests named "during a trial" and "after the trial" in
`edge/test/gateway.test.ts`, then make the trial never end and see which one fails.
