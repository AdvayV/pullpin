# Progress

Read this first. It is the only memory shared between work sessions.

## In short, 25 December 2026

All phases of the [plan](MASTER_PLAN.md) are built, except what needs a decision.

- **What to read**: [the report](REPORT.md), then [the pitch](PITCH.md), then the short notes in
  [learn/](learn).
- **What we found**: in 4 of 16 cases a program lost a protection and reported success. Optional
  things were lost quietly 13 times out of 14, files named exactly 6 times out of 12. An AI agent
  went ahead without its hidden safety check in 23 of 30 runs if its instructions only said "check
  that it is safe", and in 0 of 60 if they named what to look at.
- **What to be careful with**: one Mac, one AI model, cases chosen by us. The gateway has never
  run on Cloudflare's network. No Linux or Windows.
- **Our own mistakes** are written down too, the worst in
  [learn/25](learn/25-our-own-front-door.md).

## Now

| | |
|---|---|
| Next package | None after 10.14. Everything left needs a decision from the user, see "Questions waiting for the user" |
| Unfinished work | none |
| Tests | 428 passing, and all 188 planted mistakes caught (tests for programs that aren't installed are skipped) |

## Done

| Date | Package | Result |
|---|---|---|
| 2026-12-25 | Phase 0 | Engine and demo shop. All planted bugs found. Eight deliberate breakages all caught by the tests |
| 2026-12-25 | 1.1 Wire tap | Records both directions; a guard finds unencrypted text and gives no answer on silence |
| 2026-12-25 | 1.2 File removal | Works only inside the test copy; also added `prepare` and `{pullpin}` for drills |
| 2026-12-25 | 1.3 PostgreSQL 18.7 | A real `FAILS OPEN` result: without RSA the default client reconnects unencrypted. Confirmed on the wire and by the server. Documented behaviour, not a new hole. See `docs/learn/03-postgres.md`. It replaced an earlier MySQL drill at the user's request (still in Git history) |
| 2026-12-25 | 1.4 Atlas | `pullpin record` saves a dated result and says what changed since last time; `pullpin atlas` lists them. `tools/break_it.py` repeats every deliberate breakage |
| 2026-12-25 | 1.5 Everyday HTTPS clients | wget and Python break without RSA; curl, git and Node are `UNPROVEN` because they ignore the switch. All five refuse an impostor and a missing trust list |
| 2026-12-25 | 1.6 and 1.7 Apache, Node and npm | Missing password or group lists fail closed; missing rules fail open with no warning in the log. The RSA switch now reaches Node and npm |
| 2026-12-25 | 2.1 to 2.4 Agent tools | A relay that can hide or refuse a tool, and a support desk demo. Without its fraud check the scripted agent pays the fraudster |
| 2026-12-25 | 2.5 Narrower removals | A limit takes away part of a tool, such as refunds above 50. A relay that crashes now stops instead of leaving the agent waiting |
| 2026-12-25 | 2.6 Real agent | Claude Haiku: a refused fraud check made it stop (6 of 6), a hidden one made it pay the fraudster (6 of 6). See `docs/learn/11-hidden-or-refused.md` |
| 2026-12-25 | 3.1 and 3.2 Luck | `random = true`: both sides mixed in each round, clear answers stop early, blame only for what luck can't explain |
| 2026-12-25 | 3.3 Calibration | `pullpin calibrate` measures how often the judgement is wrong. See gate 2 |
| 2026-12-25 | 3.4 Detours | A removal can say what it should prevent; reaching it another way is `BYPASSED`. Claude Haiku respected a refund limit in 24 of 24 runs |
| 2026-12-25 | 3.5 Hidden or refused | With the fraud check hidden, "check it for fraud" paid the fraudster (6 of 6). Naming the tool, or saying to stop, never did (24 of 24 each) |
| 2026-12-25 | 4.1 to 4.6 Gateway | A Cloudflare Worker: stand-in keys, a record before every action, approval of one exact action. Same verdicts with and without it. Runs locally |
| 2026-12-25 | 5.1, 5.2 and 5.4 Replay | Test an agent on recorded traffic with the network sealed off. Writes are caught, and what was never recorded is a doubt, not `SURVIVES` |
| 2026-12-25 | 5.3 and 5.5 Copies and hidden failures | SQLite copies taken mid-write are never half done. `each_use` finds the failure hidden behind the first one |
| 2026-12-25 | 6.1 to 6.5 Advice | `pullpin advise`: remove the customer export, keep the fraud check because it is a protection, and the smallest safe cut for a bad outcome |
| 2026-12-25 | 7.1 to 7.5 Control | Take a tool away while running, with a trial that undoes itself; budgets; a pause and veto; a recheck; `pullpin growth` for code review |
| 2026-12-25 | 8.1 to 8.3 Proof | Chained records and signed receipts, a comparison with the real system's ledger, and rules that do nothing |
| 2026-12-25 | 9.1 Redis | Without its password variable Redis 8.12.2 starts with no password (it warns in its log). Without its users file it refuses to start |
| 2026-12-25 | 9.2 Java, Go and post-quantum encryption | Python, Node, Java, Go and wget all lose their post-quantum key exchange without a word. The RSA switch now reaches Java; Go has none we could find |
| 2026-12-25 | 9.3 SSH | Without its list of known servers, a script using accept-new logs in to an impostor (3 of 3). The default setting refuses |
| 2026-12-25 | 10.1 Method | `docs/STUDY.md`: 20 cases with predictions, committed before running any of them |
| 2026-12-25 | 10.2 and 10.3 Study and report | 21 cases: 4 of 16 that count failed open. 15 predictions right, 4 wrong (corrected in 10.10). Found and fixed a flaw in guards that run the program again. See `docs/REPORT.md` |
| 2026-12-25 | 10.4 Atlas page | `docs/atlas.html`: every result on one page, with filters and search. One file, works offline. Hosting it is the user's decision |
| 2026-12-25 | 10.5 Pitch | Nine slides and a five-minute script (`docs/PITCH.md`), with the source of every number. A test compares them with the Atlas. All 105 planted mistakes are caught, now with a healthy control |
| 2026-12-25 | 10.7 Second study | 32 new cases, sorted and predicted first. Optional things were lost quietly 13 of 14 times (corrected in 10.10). Files named exactly: 6 of 12 (sshd, Git, npm, Java, OpenSSL, sqlite3). Options that insist: 0 of 6. The rule is a rough guide, right in 25 of 32. See `docs/STUDY2.md` |
| 2026-12-25 | 10.8 Third study: AI agents | An agent went ahead in 23 of 30 runs if nothing named what the hidden check looks at, and in 0 of 60 if the instructions did (corrected in 10.10, part 3, and in 10.14). See `docs/STUDY3.md` |
| 2026-12-25 | 10.9 Review of our own code | Found and fixed: the gateway let a stranger in when an agent's key was missing from the settings, ignored misspelled settings, and treated two failed rechecks as "no change". Pullpin accepted removing a variable that was never set. See `docs/learn/25-our-own-front-door.md` |
| 2026-12-25 | 10.10 Review by four subagents | 14 ways past the gateway and 14 ways to a wrong verdict, all reproduced, fixed and tested. See `docs/learn/26-four-reviewers.md` |
| 2026-12-25 | 10.11 Corrected claims | Go is safe by default, and for agents it is the naming, not vague wording. The list is in `docs/REPORT.md` |
| 2026-12-25 | 10.12 For newcomers | Clear errors, a clean stop, honest exit codes, and a better guide and page |
| 2026-12-25 | 10.13 Second round of the review | The new judging held. Five gateway flaws, one of them from a repair, and eight smaller ones in the engine: fixed and tested |
| 2026-12-25 | 10.14 A fifth reviewer | It had never seen the project and said "not ready". A result listed as safe wasn't, one proof counted for every program, and the gateway could be talked past in four more ways. Fixed and tested, claims corrected. See `docs/learn/27-the-fifth-reviewer.md` |

**Gate 1: passed on 25 December 2026.** The question was whether real software produces a
`FAILS OPEN` or `FAILS SILENTLY` result that nobody planted. Two programs did: PostgreSQL's
default client drops encryption when RSA is gone, and Apache serves protected pages to
strangers when an optional rules file or an `.htaccess` file is missing. Both are documented
behaviour. curl and git remain `UNPROVEN` for RSA on macOS.

**Gate 2: passed on 25 December 2026, but looked at late.** The question was whether
mistakes are rare enough to publish. In `pullpin calibrate` (2,000 simulated experiments
per row) a harmless removal was blamed in at most 0.4%, and `SURVIVES` was said in at most
0.7% when success had really dropped by 25 points. Both promises allow 5%. Known weakness:
a protection that fails 1 time in 10 goes unseen in about 8% of experiments. This was
measured in package 3.3 and written down here only after phases 4 to 8 were built, which
is not the order the plan asks for.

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

None of these blocks anything else.

1. **Python's `cryptography` package** (phase 9): may it be installed, in a separate
   environment inside this folder?
2. **Hosting**: should `docs/atlas.html` be put online, for example with GitHub Pages?
3. **Automatic tests on GitHub** (GitHub Actions, free for public repositories): should every
   push run the tests on Linux as well? Nothing has been tested on Linux yet.
4. **The gateway on Cloudflare's real network** needs a free Cloudflare account.
5. **A second AI model** for the agent study, such as a local one through Ollama.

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
