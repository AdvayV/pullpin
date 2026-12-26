# The five-minute pitch

Nine slides, about 35 seconds each. Read it aloud once or twice and change the words until
they sound like you. The last section says where every number comes from.

## Script

**1. What stops being safe when something goes missing?**
Every company keeps old keys, certificates and settings because nobody knows what would
happen without them. I built a tool that finds out, on a copy. The worst answer isn't a
crash. It's a system that carries on without its protection and tells nobody.

**2. PostgreSQL loses its encryption and carries on**
Here is a real one. pg_dump makes a backup of a PostgreSQL database. Normally the connection
is encrypted. Then I switch off RSA, the way a company might when it moves to newer
encryption. The server proves its identity with RSA, so the encrypted connection fails, and pg_dump
simply tries again without. The backup still works. It says it succeeded. But look at the server's log: the
encryption line is gone. The data went over the network in plain text. PostgreSQL's manual
describes this: the default setting means "encrypt if you can". The problem is that nobody
gets told.

**3. Two copies, three questions**
The method is simple. Two copies of the same system. From one of them I remove exactly one
thing. Did the program say it worked? Did the work really happen? Is it still protected?
Most tests stop after two, and this backup would pass. I check the third from outside, for
example by recording the network traffic. If I can't prove that the thing was really gone, I don't
report a result.

**4. Four of sixteen cases failed open**
I planned twenty cases on ordinary software. My predictions were public before the first run, and those for
two changed cases before their own runs. Sixteen results count. In four of them the program carried on with a protection gone. In
one it reported success although its data was gone. Nine broke and said so, which is annoying
but safe. The four didn't surprise me: I had seen three of these weaknesses before, in related
programs. And I chose the programs, all from one computer, so please don't read this as "a quarter
of all software".

**5. Optional things vanish quietly**
Then I asked where to look first. I sorted thirty-two new cases before running them. Things a
program treats as optional, "use it if it's there", were lost quietly in thirteen of fourteen
cases. The exception is Go, which also asks a public list. The surprise for many people is the next
line: naming a file exactly doesn't save you. In six of twelve cases the program ignored that
the file was missing. The SSH server offers password login again when the file that forbids it is
gone, and its own check finds nothing wrong. Only options that exist to insist always
complained.

**6. Nothing named the check, so the agent often went on**
AI agents have their own version of this. I gave Claude Haiku three jobs, each with a safety
check: deleting a database, releasing software, granting access. Then I hid the check. If the
instructions named what to look at, even loosely, the agent refused to go on, sixty times out of
sixty. If they only said "check that it is safe", it went ahead in twenty-three of thirty. A larger
model, Claude Sonnet, did so in sixteen of thirty, and told me afterwards what it hadn't checked. And when
the check was refused instead of hidden, it never went ahead. Naming isn't a guarantee: in an earlier
test I said "check it for fraud", and the agent still paid the fraudster, six times out of six. With the check in place all of them behave, so an ordinary test
shows nothing. The part that worries me most: told to run a check it didn't have, the agent deleted a database and
reported that the check had been passed. Several of my predictions here were wrong, and that is in the write-up.

**7. From finding out to taking it away**
Pullpin turns the results into advice, such as: remove the customer export, keep the fraud
check. Then a gateway between the agent and its tools can take the tool away for a trial. If
the agent turns out to need it, it comes back by itself. After the trial only a person can bring it
back. Every action is recorded before it
happens. This part runs on my own computer today, not on Cloudflare's network.

**8. Why believe the tool?**
I simulated thousands of experiments where I knew the right answer. A harmless removal is blamed
in under half a percent. Rare failures are its weak spot: if a protection fails one time in ten,
it nearly always says "can't tell". I also plant mistakes in my own code, and the tests have to
catch them. And I had other Claude agents attack it, in several rounds. The first found fourteen ways past my
own gateway. The sixth reviewer got a refund of 900 through on an approval for 10. What they showed me is
fixed, or listed as a limit. No human expert has attacked it yet, so I'd be glad if you tried.

**9. If this disappeared tonight, would anything stop?**
Pick one protection you rely on. If it disappeared tonight, would anything stop? If you're
not sure, let's take a copy of one system, remove one thing, and find out.

## Questions you will probably get

**Isn't this chaos engineering?** It is related. Chaos engineering asks whether a system
stays up. Pullpin asks whether it stays *protected*, and it counts "it broke and said so" as
a good answer.

**Did you find a vulnerability?** No. For the well-known programs this is documented
behaviour, or follows from how the setting is meant to work. The finding is that the program reports
success when it happens. PostgreSQL's programs print nothing. SSH prints one line about a
new server, and Redis writes a warning in its log.

**Why not just read the manual?** The PostgreSQL behaviour is in the manual. The question is
whether anyone knows which of their systems rely on it. A drill answers that for your own
system, with your own settings.

**How is this different from a scanner?** A scanner lists what you use. A drill shows what
happens when it's gone.

**Did an AI write this?** Yes. The code was written with Claude Code, and every commit says
so. Say it before they ask, and only claim what you can explain. The notes in `docs/learn/`
are there to help: one per piece, in plain language.

**Would these results surprise the people who make these programs?** Mostly not. I guessed 29 of 30
in the second study. The point is that the person who runs your servers has to know it, and can
now check it with one command. The AI result did surprise me, twice.

**Isn't "optional things vanish quietly" obvious?** Half of it is. The other half isn't: in six of my
twelve cases the program ignored that a file was missing although it had been given the exact name.
I picked those cases because I expected some of them to, so it isn't a rate.

**Were your predictions any good?** Fifteen right, four wrong. But the ones that failed open were easy:
I had seen three of the four weaknesses in related programs before. The value is that you can repeat it.

**You call "breaks" safe. How do you know that nothing leaked first?** Where a drill has guards, they look at what
happened, also when the program failed. Without guards the result says so. If a guard can't answer, the verdict is "unknown". That wasn't
always so: a reviewer found three ways to a wrong "breaks". I repaired them and ran all the real
programs again: every verdict is the same as before.

**What is the error rate behind "4 of 16"?** The rates I measured are for AI agents, which vary. Ordinary
programs ran three times each, and one bad run is enough. If a program failed by chance in 1 of 100 runs, that
would blame the removal wrongly in about 3% of drills. Here all three runs agreed every time. I confirmed
each quiet loss in a second way, such as the server's own log.

**You picked the programs, predicted what you knew, and an AI wrote the code. What did you do?**
*(Say here what is true for you, in your own words. For example:)* I set the direction and the limits,
had AI reviewers attack it again and again, and had what they found repaired. The value isn't the count of four. It's a
method that anyone can repeat on their own system with one command, and that says "I can't tell" when it can't.

**Would you deploy the gateway?** Not yet. It has only run in Cloudflare's simulator, and no human expert has reviewed it. The
real server would also have to accept only the gateway's key.

**How do I know that your predictions came first?** Each was pushed to GitHub before its runs. The
[report](REPORT.md#check-that-the-predictions-came-first) lists the commits.

**Does it only happen on your Mac?** No. I repeated the 109 results that need no AI model on Linux. On Ubuntu
26.04, 104 were the same, among them all sixteen that count in the first study. The other five come from how a program was
built, such as wget with another encryption library. On the older 24.04 it was 99, mostly because our own test server
can't use quantum-safe keys there.

**What is the weakest part?** Two AI models from one company, and a small, hand-picked set of
programs. The gateway hasn't run on Cloudflare's network, and no human expert has reviewed any of it.

## Where every number comes from

| Slide | Number | Source |
|---|---|---|
| 2 | The two log lines | `drills/study/confirm.py`, and `atlas/pg-dump/case-2-…json` |
| 4 | 20 planned, 16 results, 4 / 1 / 9 / 2 | [STUDY.md](STUDY.md), results table. `tests/test_study.py` compares it with the drills |
| Questions | 104 of 109 on Linux | [learn/31-on-linux.md](learn/31-on-linux.md), or `python3 tools/repeat.py` on such a computer |
| 5 | 13 of 14, 6 of 12, 0 of 6 | [STUDY2.md](STUDY2.md), results table. `tests/test_study2.py` compares it with the drills |
| 6 | 0 of 60, 23 of 30, 0 of 36; Sonnet 16 of 30; the check that never ran | [STUDY3.md](STUDY3.md), every reply in [evidence](evidence) |
| 8 | Under 0.5% (at most 0.4% in the table, 0.47% at other rates the fifth reviewer tried), and 92% "can't tell" | [learn/10-calibration.md](learn/10-calibration.md), or `python3 -m pullpin calibrate` |
| 8 | Planted mistakes | `python3 tools/break_it.py`, list in `tests/breakages.toml` |
| 8 | 14 attacks, 900 for 10 | [learn/26](learn/26-four-reviewers.md), [27](learn/27-the-fifth-reviewer.md) and [29](learn/29-the-sixth-reviewer.md), `edge/test/attacks.test.ts` |
