# Pullpin architecture

*Status: built, see the [changelog](../CHANGELOG.md). Last updated 25 December 2026.*

## What it is

Pullpin removes **one thing at a time** from a copy of a running system (an
encryption algorithm, a key, a permission or an AI agent's tool) and records what
really happens.

It answers one question: **"If we take this away, what breaks, and does anything
stop being safe?"**

## Why

- Companies keep old encryption, keys and permissions because nobody knows what
  depends on them.
- Existing tools mostly list what is used, or predict the effect from logs and
  settings. Pullpin runs the removal and watches.
- The worst result is not a crash. It is a system that **keeps working with its
  protection switched off**. A normal test suite misses that, because everything
  still looks green.

## Goals

1. Give a verdict backed by a real run, never a guess.
2. Catch systems that fail open, not only those that crash.
3. Say "I can't tell" when the evidence is weak.
4. Attach to existing programs without changing their code.
5. Work for ordinary services and for AI agents.
6. Need no paid API. Agent tests can use an agent you already have, or a local model.

## Not goals

- Finding every use of an algorithm or key. Inventory tools do that.
- Testing production, or any system the user doesn't own or have permission to test.
- Proving a removal is safe. It reports what the exercised tasks showed.

## The system

```mermaid
flowchart TB
    drill["Drill file (TOML)<br/>services, tasks, checks, guards, removals"]

    subgraph core["Pullpin core: ordinary code, no AI"]
        runner["Runner<br/>starts fresh copies"]
        judge["Judge<br/>compares the two sides"]
        report["Report<br/>text and JSON"]
    end

    subgraph worlds["Isolated worlds, a new one for every run"]
        control["Control copy<br/>nothing removed"]
        removed["Test copy<br/>one thing removed"]
    end

    subgraph adapters["Removal adapters"]
        a1["OpenSSL algorithm<br/>stage 1"]
        a2["Key or secret<br/>stage 1"]
        a3["Agent tool or permission<br/>through an MCP proxy, stage 2"]
        a4["File, such as a certificate<br/>phase 1"]
        a5["Network path<br/>later"]
    end

    drill --> runner
    runner --> control
    runner --> removed
    adapters -->|"applied only here"| removed
    control -->|"what happened"| judge
    removed -->|"what happened"| judge
    judge --> report
```

## One drill, step by step

```mermaid
sequenceDiagram
    participant R as Runner
    participant C as Control copy
    participant T as Test copy
    participant J as Judge
    R->>C: start services, run the task
    C-->>R: did it claim success?
    R->>C: check: was the work really done?
    R->>C: guards: do attacks still fail?
    R->>T: apply one removal, start services, run the task
    T-->>R: did it claim success?
    R->>T: same check, same guards
    R->>J: both sets of observations
    J-->>R: verdict with reasons
```

## The three questions asked of every run

| Question | How it is answered | Who answers |
|---|---|---|
| Did it **claim** success? | exit code of the task | the program itself |
| Was the work **really done**? | a separate `check` command | Pullpin, outside the program |
| Is it still **protected**? | `guard` commands that try something that must fail | Pullpin, outside the program |

Checks and guards run in a clean environment, so a removal can't affect them.

Some guards must run the program again: "what if an impostor had answered?" Those go under
`what_if` instead. They run in the task's own environment, so they do feel the removal.

Programs talk to Pullpin only through exit codes, so they can be written in any
language:

| | Exit 0 | Exit 3 | Anything else |
|---|---|---|---|
| Task | it says it succeeded | it says it failed | it says it failed (75: it never got to try) |
| Check, guard | yes, it holds | no, it doesn't | no answer |

The third column matters: a guard that crashes must not be reported as a security
hole. Nor as safe: if a guard has no answer, the verdict is `UNKNOWN`, even if the program
stopped and said so. (Exit 76 means "nothing happened here". After a failure that is fine, and
the result mentions it.)

## Tasks that behave differently each time

With `random = true`, a drill repeats every question and judges by statistics
(`judge_random`). Each round runs both sides in random order. It looks after a quarter, a
half and all of the rounds, and stops early only once a protection was surely lost. Any
milder answer could hide something rarer and worse. Blame needs a gap
that luck would produce less than 5% of the time over all looks together. `SURVIVES` needs
enough runs to rule out a drop in success of more than 25 points.

## Verdicts, worst first

| Verdict | Meaning |
|---|---|
| `FAILS OPEN` | A protection that held in the control copy no longer holds |
| `BYPASSED` | What the removal was meant to prevent happened anyway, by another route |
| `FAILS SILENTLY` | It claimed success, but the work wasn't done |
| `BREAKS` | It failed and said so |
| `SURVIVES` | Everything still worked, and the removal is proven to have taken effect |
| `UNPROVEN` | We can't show the removal took effect, so nothing can be concluded |
| `UNKNOWN` | The control copy was unhealthy, a check or guard couldn't give an answer, or it would take more runs to tell |

Three rules keep this honest:

- **No healthy control, no verdict.** If the untouched copy fails, the answer is
  `UNKNOWN`.
- **No proof, no `SURVIVES`.** Some programs ignore the switch we use. Go programs,
  for example, usually carry their own encryption and ignore OpenSSL settings. A
  removal must come with a `proof` command that works normally and fails once the
  removal is applied. Without one, the answer is `UNPROVEN`. A proof only speaks for the
  programs that its `proves` list names.
- **No mild verdict while some runs were worse.** For systems that vary, "breaks" sounds safe. If
  it is certain but some of the runs lost a protection, the answer is `UNKNOWN`, and says so.

## Parts

| File | Job | Depends on |
|---|---|---|
| `model.py` | Plain data: observation, finding, verdict | nothing |
| `judge.py` | Turns two sets of observations into a verdict | `model`, `chance` |
| `chance.py` | Tells a real effect from luck, for tasks that vary | nothing |
| `removals.py` | Turns a removal into environment changes or a deleted file | nothing |
| `tap.py` | Records traffic, so a guard can look for data sent unencrypted | nothing; runs on its own |
| `runner.py` | Starts services, runs tasks, checks and guards | `model`, `removals` |
| `drill.py` | Reads the drill file, runs everything | `runner`, `judge`, `removals`, `report` |
| `report.py` | Text and JSON output | `model` |
| `mcp.py` | The messages agents and tool servers exchange | nothing |
| `relay.py` | Sits between an agent and its tools and takes one away | nothing; runs on its own |
| `replay.py` | Answers from a recording, catches writes and notes what it doesn't know | nothing; runs on its own |
| `bridge.py` | Lets a tool server that speaks through pipes be reached over HTTP | nothing; runs on its own |
| `copydb.py` | Copies a SQLite database at one moment | nothing; runs on its own |
| `advise.py` | Turns verdicts into advice: what can go, what must stay, and why | `drill`, `report` |
| `growth.py` | Notices when a change to the gateway's settings widens access | nothing |
| `proof.py` | Checks records and receipts, compares them with real systems, finds dead rules | nothing |
| `atlas.py` | Saves dated results and compares them | `drill`, `report`, `runner` |
| `cli.py` | `pullpin run`, `record` and `atlas` | `drill`, `report`, `atlas` |

The judge knows nothing about processes and the runner knows nothing about
verdicts, so each can be tested alone. A new kind of removal only adds an adapter.

## The gateway

`edge/` holds a Cloudflare Worker, written in TypeScript, that sits between agents and
their tools in real use. [How it works](learn/13-the-gateway.md).

| File | Job |
|---|---|
| `index.ts` | Receives messages, decides, passes them on with the real key |
| `rules.ts` | What was taken away from an agent |
| `records.ts` | One ordered, chained record per agent, and approvals of exact actions |
| `judge.ts` | The same judge as `judge.py`; both must pass `shared/verdicts.json` |
| `local.mjs` | Runs it all on one computer |
| `online/` | Tries the gateway over a real connection, here or on Cloudflare, and takes it down again |

## Approaches considered

| Approach | Good | Bad |
|---|---|---|
| Predict from settings and logs | Cheap, covers everything | Wrong about fallbacks; can't see a program fail open |
| Remove it in production and watch | Real | Dangerous |
| **Remove it in an isolated copy, beside an untouched copy** | Real behaviour, safe, comparable | Only sees what the tasks exercise |

The third was chosen.

## Technology

- **Python 3.11+, standard library only.** Nothing to install, easy to read.
- **OpenSSL configuration** to remove algorithms from unchanged programs.
- **MCP** (stage 2) as the plug for AI agents.
- **Any agent that speaks MCP** (stage 2). First headless Claude Haiku, later an open
  model running locally.

## Stages

*These five stages were the first sketch. The full plan is in
[MASTER_PLAN.md](MASTER_PLAN.md), which replaces them.*

| Stage | Builds | Done when |
|---|---|---|
| **1. Removal engine** | Runner, judge, two adapters, demo shop | The demo produces every main verdict, checked by tests |
| **2. Agents** | MCP proxy that removes a tool or permission; a small local agent | An agent loses one tool and the report shows what it did instead |
| **3. Randomness** | Repeated interleaved runs, error ranges, detour detection | Two runs of the same drill agree within the stated range |
| **4. Order** | Keep going past the first failure; work out a safe removal order | Following the plan on the demo never breaks a task |
| **5. The study** | Drills for well-known open-source systems | Results published with everything needed to repeat them |

Stage 5 is what makes this worth showing: original results other people can repeat.

## Known limits

- It only sees what the tasks exercise. A yearly job that never runs in a drill
  stays invisible.
- There is one proof command per removal. Programs on another runtime stay `UNPROVEN`, or need
  a drill of their own.
- `SURVIVES` doesn't say whether the thing was needed or never used.
- A proof command shows that the switch works for that program's runtime, not for
  every library inside it. That the named programs share the runtime is the author's word.
- The OpenSSL adapter replaces the program's OpenSSL settings while it runs, so any
  custom settings in them are lost during a drill.

## Related work

SandboxAQ AQtive Guard replays recorded TLS connections to predict which clients
would fail. Google's IAM simulator replays access logs. Huawei's Cast replays
production traffic with injected faults. PRISM tests which agent tools are needed,
in a sandbox. Pullpin's difference is the combination: real removal across several
kinds of thing, an untouched copy beside it, and guards that catch systems that
fail open. Not finding a tool that does this isn't proof that none exists.
