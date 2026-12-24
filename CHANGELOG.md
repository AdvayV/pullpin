# Changelog

Newest first. Each heading is a Git tag: `git checkout p1.3` goes back to that version,
and `git diff p1.3 p1.4` shows what changed between two.

## p1.4 · 25 December 2026 · The Atlas
- `pullpin record` runs a drill on real software and saves a dated result. It says
  whether any verdict changed since last time.
- `pullpin atlas` lists every result, worst first.
- `tools/break_it.py` makes 24 deliberate mistakes and checks that the tests notice.

## p1.3 · 25 December 2026 · PostgreSQL
- First result from real software: without RSA, PostgreSQL 18.7's default client
  reconnects without encryption.
- New: a wire tap, removing a file, and a `prepare` step for each test copy.
- Fixed: services were killed outright, which leaked shared memory.
- An earlier MySQL drill was replaced. It is in commit `fc0e1fa`.

## p0 · 25 December 2026 · The engine
- Runner, judge, two kinds of removal, and a demo shop with planted bugs.
