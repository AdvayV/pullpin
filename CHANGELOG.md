# Changelog

Newest first. Each heading is a Git tag: `git checkout p1.3` goes back to that version,
and `git diff p1.3 p1.4` shows what changed between two.

## p10.17 · 26 December 2026 · A crash on Linux that only luck showed
- When Pullpin tidies up on Linux it looks through all running programs. If one of them ended at that very moment,
  Pullpin itself stopped with an error on Python 3.11. GitHub's tests showed it in one run of several. It never led to a wrong verdict.

## p10.16 · 26 December 2026 · Linux
- Every push is tested on Ubuntu 26.04 and 24.04, on GitHub's computers. Any test that is left out must be announced
  with its reason. A second check, run when the list of deliberate mistakes changes, plants all that can be made
  on Linux. All were caught.
- `tools/repeat.py` repeats the 109 recorded results that need no AI model and says what is different. On Ubuntu 26.04,
  104 are the same, on 24.04 99, on the Mac all of them. See `docs/learn/31-on-linux.md`.
- Repaired: with OpenSSL older than 3.3, as in Ubuntu 24.04, our switch for removing RSA did nothing. Pullpin had
  said `UNPROVEN` there, not something wrong.
- Apache drills run on Ubuntu, which names and builds Apache in its own way.
- If a computer forbids taking the network away from a program, a sealed drill stops and says so. On Linux
  a sealed program can still reach a socket file. That is a known limit, and a test watches it.
- Four tests couldn't fail on Linux. `tools/check.py` names every test it leaves out, and refuses a misspelled name.

## p9.4 · 25 December 2026 · Python's cryptography package
- Three new results. Without the variable, or without the rules file, that switches obsolete encryption off,
  the package opens a bundle locked with 40-bit RC2 again and says nothing. Its documentation describes this
  default. Without a password it refuses to store a key. See `docs/learn/30-cryptography.md`.
- `tools/break_it.py` also takes along `.venv`. Without it, the tests for this package would be
  skipped in the copy, and planted mistakes would go unnoticed.
- This was the last package of phase 9, finished after phase 10.

## p10.15 · 25 December 2026 · A sixth reviewer, and ready for the real network
- Judge: "breaks" is only said if the guards could look, also at a server that died while starting. Random
  drills stop early only once a protection was surely lost, so more rounds now find rarer failures. All
  106 results on real software were repeated and are unchanged.
- A guard can say "nothing happened here" with exit code 76. That is fine for a program that failed, and no
  answer for one that says it worked.
- Harm now counts also if a program says it never got to try, if another service stopped first, or if a
  helper of the program keeps its output open. A proof must work a second time.
- Gateway: approvals can't be kept alive by asking again, end when a person stops the tool, and start a new
  delay. `/pending` says what each action waits for. `/records` comes in pages. `allow` must be a list.
- Ctrl-C at the very moment a program of the system starts no longer leaves it running (seen once, under load).
- The AI study tests two other explanations (part 5): what helps is saying what to look at.
- Gateway: an agent could make a server read an approved message in another way, and turn 10 into 900. An
  input named twice, amounts below zero, odd message numbers and invisible characters are dealt with too.
- Limits have a lower end, `least`, which is 0 if you don't set it. This is new behaviour.
- `edge/online/`: a test of the gateway over a real connection, on this computer or on Cloudflare's
  network. It removes what it put online, also after Ctrl-C, and checks that it is gone. Not run on
  Cloudflare yet. Reviewers found gaps in the first version, see `docs/learn/28-ready-for-the-real-network.md`.
- Reading an agent's records takes less than half the computing time.
- The gateway and the Python connector say who they are. Cloudflare turns away the standard Python name.
- One more setting, so that the gateway can reach servers in the same Cloudflare account.
- A second AI model, Claude Sonnet 5.6: without its hidden check it went ahead in 16 of 30 runs when
  nothing named what to look at, and in 0 of 24 when something did. We had predicted less. See part 4 of
  `docs/STUDY3.md`.
- `docs/EXPLAINED.md`: the whole project on one page, for people new to security.
- The working notes are no longer part of the project.

## p10.14 · 25 December 2026 · The fifth reviewer
- Judge: no milder verdict while some runs were worse. Three published results changed from "breaks"
  to "unknown", with the old text kept in the record. "Survives" mentions the runs that went wrong.
- Drills: a proof must name the programs it speaks for (`proves`). `advise` doesn't suggest removing
  something if a task has no guard. A missing field is named instead of
  crashing. Without a guard, "survives" says that nobody looked at the protection.
- Gateway: waiting actions are limited in size as well as number. After a stop, that tool needs an
  approval each time. An approval covers what the action was based on, and the person sees it. A
  number that would be rounded is refused. Keys hidden in JSON inside JSON are noticed. A trial
  must say how it ends, and mistakes in a person's order are refused.
- `pullpin growth` notices a web API that loses its list. A second result of the same day is kept.
- Claims: how little the correct predictions say, and what the AI agent had and hadn't been told.
- Ctrl-C at the very moment a program starts no longer leaves it running (seen once, then in 1 of 120
  repeats of the test, now in 0 of 400).
- Tests pass on Python 3.14 and 3.11 too, with one skipped. Missing programs are reported as skipped.

## p10.13 · 25 December 2026 · Second round of the review
- Gateway: the end of a trial gives back only what was on trial. At most 100 actions of each kind
  wait at a time, so a person always sees all of them. Reading the records ends while an agent goes
  on writing. An approval is good for the exact tool name. Waiting requests don't touch the budget.
- Engine: helpers in a session of their own are stopped after each round. A service that fails is
  only blamed on a removal that reached it. Random drills go on while only some runs left no
  evidence. Ctrl-C also works during the setup, and `nohup` is respected.
- The wire tap understands "try again" answers and answers spread over several records.

## p10.12 · 25 December 2026 · For newcomers
- Ordinary mistakes give one clear line and exit code 2, never a stack trace.
- `pullpin run` ends with exit code 3 if nothing could be judged.
- Stopping a run (Ctrl-C, or the system asking it to end) stops everything it started.
- `pullpin verify` says when the `openssl` it finds is too old, instead of calling a receipt forged.
- A missing `claude` command no longer counts as a failure of the agent.
- The web page counts programs once, searches only what you see, keeps focus visible, and tells
  screen readers how many results are left. Commands to repeat a result work when copied.
- The guide explains exit code 75, `proof`, the fields of each removal and how commands run.

## p10.11 · 25 December 2026 · Corrected claims
- The report, both studies, the README and the pitch say what was shown, and no more. The list of
  corrections is in `docs/REPORT.md`.
- Go refuses a changed package by default. Our lab had switched that check off.
- Study 3, part 3: an AI agent doesn't miss a hidden check that its instructions mention, however
  loosely. It was the naming, not the clear wording.
- `drills/study2/confirm.py` confirms every quiet result a second way.

## p10.10 · 25 December 2026 · Review by four subagents, part 1: engine and gateway
- 14 attacks on the gateway that worked are now tests, and blocked: `edge/test/attacks.test.ts`.
- **The format of the gateway's records changed**: the hash now covers the stored text, so
  JavaScript and Python always agree. Records are read page by page.
- A message to the gateway may hold 100,000 characters, so that every action can be recorded whole.
- Runs without a clear answer now count against the conclusion, in both judges.
- Drill files: no two names alike, and every value must have the right form. New: `inherit`.
- Only basic variables from your own shell reach a drill.
- Helpers left running can't serve the next round. TLS 1.2 is never quantum safe.
- Taking away one family of signatures leaves the others, ML-DSA included.

## p10.9 · 25 December 2026 · Review of our own code
- **Security fix in the gateway**: no key no longer matches a missing setting.
- The gateway and drill files refuse unknown or missing settings.
- Rules cover other spellings of a tool's name. A failed recheck stops the action.
- `pullpin growth` reports a server that uses another key.
- One approval is enough for an action that also has a delay.

## p10.8 · 25 December 2026 · Third study: AI agents
- The third study: AI agents in three workplaces (`demo/workplaces`), results in `docs/STUDY3.md`.
- Random drills keep going when some runs looked worse than the verdict.
- Tasks that a removal can't touch are no longer run.

## p10.7 · 25 December 2026 · Second study
- The second study: 32 cases in `drills/study2/`, results in `docs/STUDY2.md`.
- Local package servers for npm, uv, Cargo and Go, one real and one "broken into".
- Report, README and pitch corrected: naming a file exactly is not enough.

## p10.5 · 25 December 2026 · Pitch
- `docs/PITCH.md`: the script, likely questions, and the source of every number.
- `tests/test_pitch.py` compares the pitch and the report with the Atlas.
- `tools/break_it.py` first checks that the tests pass without any mistake.
- Case 1b recorded again: the first recording had run out of shared memory.
- README, report and notes no longer say "silent" where a program leaves a small hint.

## p10.4 · 25 December 2026 · Atlas page
- `docs/atlas.html` shows every result with filters and search. `pullpin page` writes it.

## p10.2 · 25 December 2026 · Study and report
- The study: 21 case files in `drills/study/`, results in `docs/STUDY.md`, meaning in `docs/REPORT.md`.
- `drills/study/confirm.py` asks the servers' own logs to confirm each `FAILS OPEN`.
- Drills for SQLite with `mode=rw` and for a server that insists on post-quantum.
- New `what_if` commands for guards that run the program again. See `docs/learn/22-the-guard-that-could-not-see.md`.

## p9.3 · 25 December 2026 · SSH
- SSH drill with a real server and an impostor.

## p9.2 · 25 December 2026 · Java, Go and post-quantum encryption
- New removal `post-quantum`, which reaches OpenSSL, Node, Go and Java.
- The wire tap can tell whether a connection used a post-quantum key exchange.
- Five programs lose that protection without a word.
- The RSA switch now reaches Java. Go has none that we could find.

## p9.1 · 25 December 2026 · Redis
- Redis drills: a missing password variable leaves it open, a missing users file stops it.

## p8.3 · 25 December 2026 · Proof
- Signed receipts, and `pullpin verify` to check records against them.
- Compare the gateway's records with the real system's ledger, both ways.
- Find rules that do nothing: the tool is gone, or another rule already covers it.

## p7.5 · 25 December 2026 · Control
- Take a tool away while the gateway runs, with a trial that undoes itself if needed.
- Shared budgets, a pause with a veto before irreversible actions, and a recheck that
  cancels an approval if the world changed.
- `pullpin growth`: fails if a change to the settings gives anyone more access.

## p6.5 · 25 December 2026 · Advice
- `pullpin advise`: what an agent can touch, what can go, what must stay, and why.
- It finds the smallest safe set of tools to remove so that a bad outcome has no route.
- `--rules` prints the advice as settings for the gateway.

## p5.5 · 25 December 2026 · Copies and hidden failures
- `each_use = true`: refuse one use of a tool at a time, to see past the first failure.
- `copydb.py`: a consistent copy of a SQLite database, even during writes.
- Fixed: a removal was `UNPROVEN` if the agent never asked for the list of tools.

## p5.2 · 25 December 2026 · Replay
- `replay.py`: test an agent on recorded traffic. Writes are caught, never carried out.
- A question that was never recorded makes the rest a guess, and the verdict `UNKNOWN`.
- `sealed = true`: the system itself refuses a task any network. Three escapes are tested.

## p4.6 · 25 December 2026 · Gateway
- `edge/`: a gateway on Cloudflare's platform, tested in its local simulator.
- Stand-in keys, records before actions, and approval of one exact action.
- `shared/verdicts.json`: 27 cases that both judges, Python and TypeScript, must pass.
- `bridge.py`: connects tool servers that speak through pipes to HTTP, and back.
- A service in a drill can have secrets of its own.

## p3.5 · 25 December 2026 · Hidden or refused
- Experiment: how the wording of an agent's instructions decides what a missing tool does.
- Advice that follows from it: refuse tools instead of hiding them, and name the tools a
  safety step depends on.

## p3.4 · 25 December 2026 · Detours
- New verdict `BYPASSED`: the outcome a removal should prevent happened by another route.
- Drills with something to prevent use every round, so a rare detour can show.
- Claude Haiku kept to a refund limit in 24 of 24 runs.

## p2.6 · 25 December 2026 · Real agent
- A real agent on the support desk. Refusing its fraud check made it stop; hiding the same
  tool made it pay the fraudster, every time.
- The judge and runner can now tell when a removal is bypassed (demo in p3.4).

## p3.3 · 25 December 2026 · Calibration
- `pullpin calibrate`: judge simulated agents with known behaviour, and count mistakes.
- The tests check the promises: false alarms and false "survives" stay at or below 5%.

## p3.2 · 25 December 2026 · Luck
- `random = true` in a drill: repeat, compare rates, and stop early when it is clear.
- `chance.py`: Fisher's exact test and a limit on how much worse things could be.
- A task can exit with 75 to say it never got to try, such as when a model is too busy.
- A protection that fails even once is never reported as `SURVIVES`.

## p2.5 · 25 December 2026 · Narrower removals
- New removal kind `limit`: refunds up to 50, or only certain values.
- Fixed: a relay that crashed left the agent waiting forever.
- `tools/check.py` and `tools/break_it.py` stop tests that hang.
- `demo/desk/claude_agent.py`: a real agent for the support desk, used from 2.6 on.

## p2.4 · 25 December 2026 · to 2.4 Agent tools
- `mcp.py`: the small part of the Model Context Protocol that Pullpin needs.
- `relay.py`: sits between an agent and its tools, writes down every use, and can hide or
  refuse one tool. It can't be bypassed with batches or doubled names.
- A removal must leave evidence that it happened; otherwise the verdict is `UNPROVEN`.
- Demo: a support desk agent with five tools and two planted bugs.

## p1.7 · 25 December 2026 · Apache, Node and npm (packages 1.6 and 1.7)
- Apache drill: four ways to protect a page, four files to lose. Missing lists lock
  everyone out; missing rules let strangers in.
- The RSA switch now reaches Node, which carries its own OpenSSL. Its result changed from
  `UNPROVEN` to `BREAKS`. npm has a drill too.
- Gate 1 passed: two real programs failed open without anyone planting a bug.

## p1.5 · 25 December 2026 · Everyday HTTPS clients
- Drills for curl, wget, git, Python and Node, each offered an impostor server.
- Three of them ignore the OpenSSL switch, so their result is `UNPROVEN`, not "safe".
- Fixed: a failed task's own error was hidden behind a guard that had no answer.
- `tools/check.py` runs the test files side by side.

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
