# Pullpin master plan

*Written 25 December 2026. The design of the engine is in [ARCHITECTURE.md](ARCHITECTURE.md).
What is done is in the [changelog](../CHANGELOG.md).*

## The goal

**An open gateway, in the style of Cloudflare, that sits between AI agents (or any
program) and everything they touch. It works out which access can safely be taken
away by testing removals on hidden copies, takes it away, and restores it at once if
something breaks. Around it grows a public record of what real software does when a
protection, key or permission disappears.**

```mermaid
flowchart LR
    agents["AI agents<br/>and programs"] --> gateway

    subgraph edge["Pullpin Edge"]
        gateway["1. Gateway<br/>holds the real keys"]
        twin["2. Hidden copy<br/>one thing removed"]
        decide["3. Decision<br/>what is safe to remove"]
        control["4. Control<br/>remove, watch, restore"]
        proof["5. Proof<br/>receipts and checks"]
    end

    gateway --> tools["Tools, databases, APIs"]
    gateway -. "copies of requests" .-> twin
    twin -- "verdicts" --> decide --> control --> gateway
    gateway --> proof
    twin -- "results" --> atlas[("The Atlas<br/>public record of results")]
```

## What makes it hard to copy

Nothing is impossible to copy, and the code alone never will be. These four things
get harder to copy with time, so every phase must feed at least one of them.

1. **The Atlas.** Dated, repeatable results: this program, this version, this removal,
   this outcome. Someone starting later has to redo every experiment.
2. **Proven switches.** Every runtime (OpenSSL, Java, Go, Node, databases) needs its
   own way to remove something, and its own proof that the removal worked.
3. **Measured accuracy.** Known faults planted on purpose, with published error rates.
4. **Awkward cases.** State, randomness, detours and failures hidden behind other
   failures. Each one solved is months of someone else's work.

## Phases and work packages

Each package is sized for one working session. **Needs** lists packages that must
finish first. A package marked **ask** needs the user's yes first (see "Only the user
decides").

### Phase 0: Engine (done)

Runner, judge, two removals, demo shop with planted bugs.

### Phase 1: Real software, and the first Atlas entries

| # | Package | Done when | Needs |
|---|---|---|---|
| 1.1 | **Wire tap**: a relay that records traffic, so a guard can prove data crossed unencrypted | It relays a TLS and a plain connection unchanged, and finds a marker only in the plain one | |
| 1.2 | **File removal**: take away a certificate, key or settings file | Only the test copy changes; paths leading outside it are refused | |
| 1.3 | **PostgreSQL 18** drill (throwaway server, never the user's data) | Verdicts for removing RSA and the server's TLS key, seen on the wire | 1.1, 1.2 |
| 1.4 | **Atlas format**: one file per result, with version, date, evidence and how to repeat it | Results from 1.3 stored, and a command lists them | 1.3 |
| 1.5 | **Clients already on this Mac**: git, wget, curl, Python, Node | Each has a verdict or an honest `UNPROVEN` | 1.4 |
| 1.6 | **Apache httpd** (part of macOS): remove password, access and certificate files | Verdicts stored in the Atlas | 1.2, 1.4 |
| 1.7 | **Node switch**: remove algorithms from Node's own OpenSSL | Proof command passes; git and npm rechecked where relevant | 1.5 |

**Gate 1.** Did real software produce at least one `FAILS OPEN` or `FAILS SILENTLY`
result that nobody planted? If not after 1.7, stop and tell the user before going on.

*Passed: PostgreSQL's default client drops encryption when RSA is gone, and Apache serves
protected pages to strangers when an optional rules file or an `.htaccess` file is missing.
Both are documented behaviour.*

### Phase 2: Agents

| # | Package | Done when | Needs |
|---|---|---|---|
| 2.1 | **MCP basics**: read and write MCP messages, standard library only | Talks to a tiny tool server; bad messages are refused | |
| 2.2 | **MCP relay**: sits between an agent and a tool server | An agent can't tell it is there | 2.1 |
| 2.3 | **Remove a tool**, either hidden or refused | Both ways work in a drill | 2.2 |
| 2.4 | **Support desk demo**: scripted agent, realistic tools, planted bugs, including refunds that skip a missing fraud check | Every planted bug found, nothing else | 2.3 |
| 2.5 | **Narrower removals**: one permission, or one allowed value of an argument | "Can refund up to 50" can be tested | 2.3 |
| 2.6 | **Real agent**: headless Claude Haiku (`claude -p`), limited to our own tools. A local Ollama model comes later: **ask** | A real agent completes the demo tasks often enough to measure | 2.4 |

### Phase 3: Randomness and detours

| # | Package | Done when | Needs |
|---|---|---|---|
| 3.1 | **Fair comparison**: alternate control and test runs | Order no longer affects results | 2.4 |
| 3.2 | **Error ranges**: exact tests, and stop early when the answer is clear | Known coin-flip agents get the right answer at the stated rate | 3.1 |
| 3.3 | **Calibration**: many planted faults, reported misses and false alarms | A repeatable accuracy table | 3.2 |
| 3.4 | **Detours**: did the agent reach the same outcome another way? | Planted detours found, by outcome and not by tool name | 3.2 |
| 3.5 | **Hidden or refused?** Compare how agents react to each | A measured answer for at least one real model | 2.6, 3.4 |

**Gate 2.** Are misses and false alarms low enough to publish? If not, fix accuracy
before building anything on top.

*Passed, but looked at late: the errors were measured in 3.3 and compared with this gate only
after phases 4 to 8 were built, which is not the order this plan asks for. The numbers are in
[learn/10](learn/10-calibration.md).*

### Phase 4: Gateway (the Cloudflare-style part)

| # | Package | Done when | Needs |
|---|---|---|---|
| 4.1 | **Set up** Cloudflare's local tools (approved) | A hello-world Worker runs on this Mac with no account | |
| 4.2 | **Shared verdict tests**: one set of cases for the Python and TypeScript judges | Both pass the same file | 4.1 |
| 4.3 | **Relay** for HTTP and MCP | The phase 2 demo runs through it unchanged | 4.1, 2.4 |
| 4.4 | **Key holder**: agents get stand-in keys, the gateway swaps in the real one | A stolen stand-in key is useless elsewhere | 4.3 |
| 4.5 | **One record per agent**, in order; no log entry means no key | Cutting the log stops the action | 4.4 |
| 4.6 | **Exact approval**: only the approved action passes | A changed amount is refused | 4.5 |

### Phase 5: Hidden copies of live traffic

| # | Package | Done when | Needs |
|---|---|---|---|
| 5.1 | **Record and answer** reads from recordings | A replay needs no outside service | 4.3 |
| 5.2 | **Catch writes** so a copy can never act for real | Attempts to escape are tested and fail | 5.1 |
| 5.3 | **Copy small databases** at a point in time | Copy and original never affect each other | 5.2 |
| 5.4 | **"Can't tell"** tracked per request | Missing recordings never turn into `SURVIVES` | 5.2 |
| 5.5 | **Carry on past the first failure** to see what it hides | Two stacked planted faults are both found | 5.2 |

### Phase 6: Deciding what to remove

| # | Package | Done when | Needs |
|---|---|---|---|
| 6.1 | **What can it touch?** A one-page list per agent | Matches reality in the demo | 4.5 |
| 6.2 | **Unneeded access**, ranked by risk | Ranking matches planted answers | 6.1, 5.4 |
| 6.3 | **Rare but vital** access: month-end, emergencies | Never suggested for removal by mistake in tests | 6.2 |
| 6.4 | **Smallest safe cut** that blocks a given bad outcome | Beats removing things one by one | 6.2 |
| 6.5 | **Allowed but never asked for** | Finds planted extra access | 6.1 |

### Phase 7: Control

| # | Package | Done when | Needs |
|---|---|---|---|
| 7.1 | **Remove for real, restore instantly** | Restores itself on a planted failure | 6.2 |
| 7.2 | **Price actions** by reach and tested undo; one budget for a group of agents | Overspending stops the right action | 6.1 |
| 7.3 | **Delay only what can't be undone** | Ordinary actions aren't slowed | 7.2 |
| 7.4 | **Recheck before applying** an approved change | Refuses when the system has changed | 4.6 |
| 7.5 | **Block growing access** in a pull request | A widened permission fails the check | 6.1 |

### Phase 8: Proof

| # | Package | Done when | Needs |
|---|---|---|---|
| 8.1 | **Signed, linked receipts** | Any edit is detected | 4.5 |
| 8.2 | **Compare agent logs with the real systems** | Missing and invented actions are found | 8.1 |
| 8.3 | **Retest old rules** and say which can go | Finds planted dead rules | 6.2 |

### Phase 9: More switches

Java, Go, Redis, SSH and Python's `cryptography` package: one package each,
each with its own proof and Atlas entries. All are done. Go, Java, Redis and `cryptography`
are approved and installed; **ask** before installing anything else. Any time after 1.4.

### Phase 10: The study and the launch

| # | Package | Done when | Needs |
|---|---|---|---|
| 10.1 | **Write the method first**: systems, removals and rules fixed before running | Committed before any results | Gate 2 |
| 10.2 | **Test 20 or more real systems** | Every result can be repeated with one command | 10.1, 9 |
| 10.3 | **Report**, including what didn't work | A stranger can check each claim | 10.2 |
| 10.4 | **Live demo page** and Atlas browser | Runs locally; hosting is **ask** | 10.3 |
| 10.5 | **Pitch**: slides and a five-minute script | Every number traced to the Atlas | 10.3 |
| 10.6 | **Publish.** **ask** | | 10.3 |

## Where the 20 agents' advice went

| Layer | Advice used |
|---|---|
| Gateway | Hold the real keys (4.4), no log no key (4.5), exact approval (4.6), use existing token formats (4.4) |
| Hidden copy | One removal at a time and continue past failures (5.5), shadow first (5.1), replay traffic (5.1), failure becomes a test (5.4) |
| Decision | Agent permissions first (2.5), protect rare access (6.3), smallest cut (6.4), access nobody asked for (6.5), plant known faults (3.3) |
| Control | Price by reach and undo (7.2), delay what can't be undone (7.3), recheck first (7.4), block growth (7.5) |
| Proof | Signed receipts (8.1), compare logs (8.2), retire old rules (8.3) |

## Only the user decides

Never do these without the user's own yes. If the next package needs one, write the
question down and do another package that isn't blocked.

- Download or install anything: models, packages, programs.
- Spend money, create accounts, or use a paid API.
- Publish anything beyond pushing tested work to this repo, post, or contact anyone.
- Reveal a possible new security problem in someone else's software. Don't commit it:
  this repo is public. Write it to `private/`, which Git ignores, and tell the user.
- Test a system the user doesn't own.
- Change the goal, drop a phase, or skip a gate.

## Rules for every work session

1. **One package at a time.** Finish it or leave it clearly marked as unfinished.
2. **Tests first**, and watch them fail. Afterwards, break the code on purpose in a few
   ways and check that the tests notice.
3. **Never claim more than was seen.** Record exact versions. Repeat surprising results
   in a second way before writing them down as findings.
4. **Stay inside this folder.** Leave the other projects and the user's own databases,
   settings and running programs alone. Use temporary folders and local addresses only.
5. **Leave nothing running** and no temporary files behind.
6. **Write it down for a learner.** Each package adds a short plain-language note to
   `docs/learn/`: what it does, why it is needed, and one thing to try.
7. **Check the previous version first.** Before each commit, read `git diff` and run
   `tools/break_it.py`. Record real-software drills again with `pullpin record`, which
   says whether any verdict changed since the last version.
8. **Commit and push often**, but only when all tests pass, with CHANGELOG.md
   up to date. Tag each finished package (`p1.4`) and push the tag, so any
   earlier version is one command away: `git checkout p1.4`.
