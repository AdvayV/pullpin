# The relay: standing between an agent and its tools

**What it does.** An AI agent doesn't touch your systems directly. It sends short
messages to a *tool server*: "which tools do you have?", "use the refund tool". The relay
sits in the middle, passes messages both ways, and can make one tool disappear.

**Two ways to lose a tool**

- *Hidden*: the tool is missing from the list, as if it never existed.
- *Refused*: the agent sees it, but every use is denied.

Real companies do both, and an agent may react differently to each.

**It must not be fooled.** A gate that reads a message differently from the server behind
it can be bypassed. If a message names a tool twice, we might judge the second name while
the server uses the first. So once the relay has judged a message, it passes on *its own
reading* of it, not the original words. It also refuses anything it can't read.

**It leaves evidence.** Misspell a tool's name and nothing is removed, and everything
"survives". So the relay writes a marker only when the server really has that tool.
Without the marker the verdict is `UNPROVEN`.

**Our own test was too weak.** `tools/break_it.py` turned both protections off, and the
tests still passed, because the toy server behind the relay happened to be strict too. The
tests now use a server that writes down exactly what reaches it.
