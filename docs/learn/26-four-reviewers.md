# Four reviewers, one night

On 25 December 2026 four Sonnet subagents reviewed this project, each with one job: attack the
gateway, find wrong answers in the engine, test everything as a newcomer without a screen, and
check every published claim. Each worked in its own copy and had to *prove* what it reported.
We then repeated every proof before changing anything.

**What the attacker did.** It got past the gateway in 14 ways. The best three:

| Trick | Why it worked |
|---|---|
| Use a web API through the entrance meant for tool servers | Only one of two entrances checked the list of allowed requests |
| Ask for a refund of `-1e400` | We judged the number we read (minus infinity), then sent what we wrote (`null`) |
| Let the server answer with an error | We wrote "done" for everything that wasn't clearly a failure |

**What the engine reviewer found.** Ways to get "survives" when it isn't true: two tests with
the same name (one was never run), runs without an answer that were left out of the count, a
background helper that kept the removed key for the next round, and a variable from your own
shell. A TLS 1.2 connection wasn't counted as "not quantum safe".

**The rule we took from it.** *What isn't clear must count against the conclusion.* A run
without an answer now counts against "survives" and against blame. An unclear reply from a
server is recorded as "unknown", never as "done". What can't be written down whole isn't
passed on.

**What the newcomer and the sceptic found** is in [the report](../REPORT.md) and in the
changes to the [studies](../STUDY2.md). The sceptic's part hurt most: some of our published
sentences said more than we had shown.

**The second round.** The two who knew the code attacked the repaired version once more. The
engine's new judging held: both judges, Python and TypeScript, agreed on 20,000 random cases.
The gateway's repairs did not all hold. The worst new flaw came from a repair: when a removal *on
trial* ended, it also gave back what had been taken away *for good*. An agent could also ask for
so much that the list of waiting actions became too long to show to a person. All of it is fixed
and tested. A repair is new code, so it needs the same suspicion as the code it repairs.

**Why four reviewers instead of one?** Each looked for one kind of mistake only. The attacker
didn't care about spelling, and the sceptic didn't care about code. Two of them found the same
flaw (two tests with one name) on their own, which is a good sign that it mattered.

**And then a fifth**, who had never seen the project, [found more](27-the-fifth-reviewer.md).

**Try it.** The attacks are now tests. Run `(cd edge && npx vitest run attacks)`.
