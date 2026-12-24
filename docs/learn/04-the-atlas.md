# The Atlas

**What it does.** Saves what a real program did when something was taken away: which
program, which version, what was removed, what happened, on which day, and the command
that repeats it.

**Why we need it.** Programs change. A result without a version and date can't be
checked or trusted. Kept over time, the records show when a program got safer or worse,
and nobody can go back and collect the old ones later.

**One detail worth understanding.** Error messages contain things that change on every
run (ports, times, temporary folders) or that describe the computer they came from.
`scrub` removes them. That keeps two runs comparable, and keeps personal details out of
a public repo.

**How we found a gap.** `tools/break_it.py` switched the cleaning off, and no test
noticed. That is exactly what the tool is for: it tests the tests.

**Try it.** Run `python3 -m pullpin record` twice on the PostgreSQL drill. Then change
`default_client` to insist on encryption, record again, and read what it says changed.
