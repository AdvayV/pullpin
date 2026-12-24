# The five-minute pitch

Nine slides, about 35 seconds each. Read it aloud once or twice and change the words until
they sound like you. The last section says where every number comes from.

> **Don't use this script yet.** Slides 4, 5, 6 and 8 need the
> [corrections](REPORT.md#corrections-25-december-2026) first.

## Script

**1. What stops being safe when something goes missing?**
Every company keeps old keys, certificates and settings because nobody knows what would
happen without them. I built a tool that finds out, on a copy. The worst answer isn't a
crash. It's a system that carries on without its protection and tells nobody.

**2. PostgreSQL loses its encryption and carries on**
Here is a real one. pg_dump makes a backup of a PostgreSQL database. Normally the connection
is encrypted. Then I switch off RSA, the way a company might when it moves to newer
encryption. The backup still works. It says it succeeded. But look at the server's log: the
encryption line is gone. The data went over the network in plain text. PostgreSQL's manual
describes this: the default setting means "encrypt if you can". The problem is that nobody
gets told.

**3. Two copies, three questions**
The method is simple. Two copies of the same system. From one of them I remove exactly one
thing. Did the program say it worked? Did the work really happen? Is it still protected?
Most tests stop after two, and this backup would pass. I check the third from outside, for
example by recording the network traffic.

**4. Four of sixteen cases failed open**
I ran twenty planned cases on ordinary software, and I published my predictions before the
first run. Sixteen gave an answer I can count. Four carried on with a protection gone. One
reported success although its data was gone. Nine broke and said so, which is annoying but
safe. These are programs from one computer, so please don't read this as "a quarter of all
software".

**5. Optional things vanish quietly**
Every quiet loss was of something optional: use it if it's there. I saw that after the
results, so I tested it on thirty-two new cases, again with predictions first. Optional
things were lost quietly fourteen times out of fourteen. Then the surprise: naming a file
exactly doesn't save you. In six of twelve cases the program ignored that the file was
missing. The SSH server, for example, accepts passwords again when the file that forbids
them is gone, and its own check finds nothing wrong. That is why you have to try it.

**6. Vague instructions hide a missing check**
AI agents have their own version of this. I gave one three jobs, each with a safety check:
deleting a database, releasing software, granting access. Then I hid the check. Told which
fact to check, such as "that it has a backup", the agent noticed and refused, thirty times
out of thirty. Told something vague, such as "that it is safe to delete", it went ahead
without the check in twenty-three of thirty. With the check in place both versions behave perfectly, so an ordinary test shows
nothing. I had predicted this wrongly at first. The data led me to the wording.

**7. From finding out to taking it away**
Pullpin turns the results into advice, such as: remove the customer export, keep the fraud
check. Then a gateway between the agent and its tools can take the tool away for a trial. If
the agent turns out to need it, it comes back by itself. Everything is recorded before it
happens. This part runs on my own computer today, not on Cloudflare's network.

**8. Why believe the tool?**
I simulated thousands of experiments where I knew the right answer. False alarms stay under
half a percent. It misses about eight percent of protections that fail only rarely. I also
plant mistakes in my own code, and the tests have to catch them. During the study one result
disagreed with the PostgreSQL manual. The manual was right. My tool had a blind spot, so I
fixed it and ran everything again. Then I pointed the method at my own gateway, and it let a
stranger in when a setting was missing. I fixed that too, and wrote it up.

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

**What is the weakest part?** One computer, one AI model, and a small, hand-picked set of
programs. The gateway hasn't run on Cloudflare's network.

## Where every number comes from

| Slide | Number | Source |
|---|---|---|
| 2 | The two log lines | `drills/study/confirm.py`, and `atlas/pg-dump/case-2-…json` |
| 4 | 20 planned, 16 counted, 4 / 1 / 9 / 2 | [STUDY.md](STUDY.md), results table. `tests/test_study.py` compares it with the drills |
| 5 | 14 of 14, 6 of 12, 6 of 6 | [STUDY2.md](STUDY2.md), results table. `tests/test_study2.py` compares it with the drills |
| 6 | 0 of 30, 23 of 30, 30 of 30 | [STUDY3.md](STUDY3.md), every reply in [evidence/study3-replies.jsonl](evidence/study3-replies.jsonl) |
| 8 | 0.4% and 8% (7.6%) | [learn/10-calibration.md](learn/10-calibration.md), or `python3 -m pullpin calibrate` |
| 8 | Planted mistakes | `python3 tools/break_it.py`, list in `tests/breakages.toml` |
| 8 | 14 results repeated | Commit c2cad62 |
