# Progress

Read this first. It is the only memory shared between work sessions.

## Now

| | |
|---|---|
| Next package | **5.3 Copy small databases, then 5.5 Carry on past the first failure** |
| Unfinished work | none |
| Tests | 214 passing (the PostgreSQL one is skipped where it is missing) |

## Done

| Date | Package | Result |
|---|---|---|
| 2026-12-25 | Phase 0 | Engine and demo shop. All planted bugs found. Eight deliberate breakages all caught by the tests |

| 2026-12-25 | 1.1 Wire tap | Records both directions; a guard finds unencrypted text and gives no answer on silence |
| 2026-12-25 | 1.2 File removal | Works only inside the test copy; also added `prepare` and `{pullpin}` for drills |
| 2026-12-25 | 1.3 PostgreSQL 18.7 | A real `FAILS OPEN` result: without RSA the default client reconnects unencrypted. Confirmed on the wire and by the server. Documented behaviour, not a new hole. See `docs/learn/03-postgres.md`. It replaced an earlier MySQL drill at the user's request (still in Git history) |
| 2026-12-25 | 1.4 Atlas | `pullpin record` saves a dated result and says what changed since last time; `pullpin atlas` lists them. `tools/break_it.py` repeats every deliberate breakage |
| 2026-12-25 | 1.5 Everyday HTTPS clients | wget and Python break without RSA; curl, git and Node are `UNPROVEN` because they ignore the switch. All five refuse an impostor and a missing trust list |

**Gate 1: passed on 25 December 2026.** The question was whether real software produces a
`FAILS OPEN` or `FAILS SILENTLY` result that nobody planted. Two programs did: PostgreSQL's
default client drops encryption when RSA is gone, and Apache serves protected pages to
strangers when an optional rules file or an `.htaccess` file is missing. Both are documented
behaviour. curl and git remain `UNPROVEN` for RSA on macOS.

## Approved by the user

Only the user's own words count. Add a line only when they say yes in a conversation.

| Date | What |
|---|---|
| 2026-12-25 | Large multi-session project; keep working automatically after each limit reset |
| 2026-12-25 | Public repo on the user's GitHub, AGPL-3.0. Automatic sessions may push finished packages once all tests pass |
| 2026-12-25 | "Keep commiting to github to keep track and check the previous version" |
| 2026-12-25 | npm packages in this folder: Wrangler, TypeScript, Vitest, and what they depend on |
| 2026-12-25 | Homebrew: Go, OpenJDK, PostgreSQL 18, and Redis (chosen over Valkey) |
| 2026-12-25 | Agent tests use headless Claude Haiku (`claude -p`). The Ollama model waits for now: don't download one |

## Questions waiting for the user

None yet.

## Lessons

- Never kill a service outright. PostgreSQL left a small block of shared memory behind each
  time, and macOS allows only 32, so drills began to fail. `stop` in `runner.py` now asks
  first and waits. Check with `ipcs -m` if PostgreSQL says "No space left on device".
- Never delete through a shell variable (`rm -rf $x`); the safety check blocks it. Use a
  new folder each time (`mktemp -d`) and leave old ones in the scratch area.
- PostgreSQL on macOS needs `LC_ALL=C`, or it stops with "became multithreaded". Drop all
  `PG...` variables and point `HOME` at the world, so no personal settings are read.
- PostgreSQL's client falls back to no encryption when the TLS handshake fails. MySQL's
  didn't when we tried it, so never assume two programs share a default.
- The user wants PostgreSQL used, not MySQL.
- `OPENSSL_CONF` removes a signature type from programs that use the system's OpenSSL,
  without changing them. It works for Homebrew Python 3.15 with OpenSSL 4.1.1.
- A guard that crashes must count as "no answer", never as a security failure.
- This Mac has no Docker. Go, OpenJDK, PostgreSQL 18, Redis, Apache httpd, git, wget, curl
  and Node 22 are installed. PostgreSQL and OpenJDK are not on the PATH; look in
  `/opt/homebrew/opt/<name>/bin`. Wrangler, TypeScript and Vitest are in `edge/`.
- `claude -p PROMPT --model claude-haiku-5-5 --tools "" --strict-mcp-config
  --setting-sources "" --no-session-persistence --output-format json` answers in about two
  seconds. It uses the user's plan limits, so keep prompts and repeats small.
