# Progress

Read this first. It is the only memory shared between work sessions.

## Now

| | |
|---|---|
| Next package | **1.4 Atlas format** |
| Unfinished work | none |
| Tests | 65 passing (the MySQL one is skipped where MySQL is missing) |

## Done

| Date | Package | Result |
|---|---|---|
| 2026-12-25 | Phase 0 | Engine and demo shop. All planted bugs found. Eight deliberate breakages all caught by the tests |

| 2026-12-25 | 1.1 Wire tap | Records both directions; a guard finds unencrypted text and gives no answer on silence |
| 2026-12-25 | 1.2 File removal | Works only inside the test copy; also added `prepare` and `{pullpin}` for drills |
| 2026-12-25 | 1.3 MySQL 8.4.13 | Two real `FAILS OPEN` results when the server's TLS key is missing. Documented behaviour of a default, not a new hole. See `docs/learn/03-mysql.md` |

Gate 1 looks likely to pass because of 1.3, but it is judged after 1.7.

## Approved by the user

Only the user's own words count. Add a line only when they say yes in a conversation.

| Date | What |
|---|---|
| 2026-12-25 | Large multi-session project; keep working automatically after each limit reset |
| 2026-12-25 | Public repo on the user's GitHub, AGPL-3.0. Automatic sessions may push finished packages once all tests pass |
| 2026-12-25 | npm packages in this folder: Wrangler, TypeScript, Vitest, and what they depend on |
| 2026-12-25 | Homebrew: Go, OpenJDK, PostgreSQL 18, and Redis (chosen over Valkey) |
| 2026-12-25 | Agent tests use headless Claude Haiku (`claude -p`). The Ollama model waits for now: don't download one |

## Questions waiting for the user

None yet.

## Lessons

- Never delete through a shell variable (`rm -rf $x`); the safety check blocks it. Use a
  new folder each time (`mktemp -d`) and leave old ones in the scratch area.
- MySQL: always pass `--no-defaults`, use a socket and port of our own, and copy the
  prepared data folder for each run. Its log file gets `.err` added to the name.
- MySQL's client falls back to no encryption only when the server offers none, not when
  the TLS handshake fails.
- `OPENSSL_CONF` removes a signature type from programs that use the system's OpenSSL,
  without changing them. It works for Homebrew Python 3.15 with OpenSSL 4.1.1.
- A guard that crashes must count as "no answer", never as a security failure.
- macOS here has no Docker, Go or Java. MySQL 8.4 (Homebrew), Apache httpd, git, wget,
  curl and Node 22 are already installed.
