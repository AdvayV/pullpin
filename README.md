# Pullpin

[![Tests on Linux](https://github.com/AdvayV/pullpin/actions/workflows/tests.yml/badge.svg)](https://github.com/AdvayV/pullpin/actions/workflows/tests.yml)

**Remove one thing at a time from a system and find out what really breaks.**

Companies keep old encryption, keys and permissions because nobody knows what
depends on them. Pullpin starts two copies of a system, takes one thing away from
one of them, and compares what happens. It looks for more than crashes: the worst
result is a system that keeps working with its protection switched off.

New to security? [Pullpin explained](docs/EXPLAINED.md) takes ten minutes.

## Try it

You need Python 3.11 or newer (the one that comes with macOS is older) and the `openssl`
command. For this demo there is nothing else to install, no account and no paid API.

```bash
PYTHONPATH=src python3 -m pullpin run demo/shop/drill.toml
```

The demo is a small shop with three bugs planted in it:

```text
Without RSA signatures in TLS
  FAILS OPEN      nightly backup      3/3  ... the customer list was sent without encryption
  FAILS SILENTLY  sync stock          3/3  it claimed success but the work was not done
  BREAKS          take a payment      3/3  it failed and said so
  SURVIVES        place an order      3/3  every run still worked and stayed protected
```

To have `pullpin` as a command of its own, run `pip install .` in this folder, best in a
[virtual environment](https://docs.python.org/3/library/venv.html). Then `pullpin run demo/shop/drill.toml` does the same.

Add `--json` for output other programs can read. To test something of your own, start from
[this short guide](docs/WRITE_A_DRILL.md).

## What we found

We took one key, certificate, setting or encryption method away from ordinary programs, with
the method and predictions [public before the first run](docs/STUDY.md). (Two changed cases were
predicted later, each before its own run.)

- **In 4 of 16 cases a program lost a protection and reported success.** PostgreSQL's backup
  program, for example, sends the data unencrypted when RSA is gone, and prints nothing: the server
  can't prove its identity any more, so the program tries again without encryption. (That is its default,
  `sslmode=prefer`, with a server that allows it. `sslmode=require` stops it.) We
  expected all four: trial runs with related programs had shown three of these weaknesses before.
- **What a program treats as optional is almost always lost quietly**:
  [13 of 14 new cases](docs/STUDY2.md). Without its lock file, `npm install` accepts a package
  that an attacker changed on the server.
- **Naming a file exactly isn't enough.** In 6 of 12 cases the program ignored that it was
  missing. sshd offers password login again when the file that forbids it is gone.

All of this is documented or deliberate behaviour, not a new security hole. The programs are the
ones on a single Mac, chosen by us. [Read the report](docs/REPORT.md), with its limits and
everything we had to correct.

To repeat one case (this one needs PostgreSQL 18 and starts its own throwaway server):

```bash
PYTHONPATH=src python3 -m pullpin run drills/study/02-pg_dump.toml
```

## AI agents too

An agent reaches its tools through short messages, so Pullpin can sit in between and take
one tool away. In this demo a support agent loses its fraud check. (The agent is a small script with
planted bugs, so that everyone gets the same result. Real AI agents come next.) It pays the
fraudster and reports the ticket as closed:

```bash
PYTHONPATH=src python3 -m pullpin run demo/desk/drill.toml
```

**When its safety check disappears, an AI agent often carries on, much less so if something names the
check.**
We hid the check from a real agent (headless Claude Haiku) in three made-up workplaces and gave it a
dangerous request:

| The instructions | The check is | Went ahead without it |
|---|---|---|
| name what to look at, clearly or loosely: "look into its backups" | hidden | 0 of 60 |
| don't name it: "check that it is safe to delete" | hidden | **23 of 30** |
| don't name it | refused, so the refusal names it | 0 of 36 |

A second, larger model (Claude Sonnet) went ahead in two of the three workplaces: 16 of 30 when nothing
named the check, 0 of 24 when something did. Each time it admitted afterwards what it hadn't checked
(Claude Haiku named the missing evidence in 4 of 23). By then it was done.

With the check in place the same agents used it every time, so an ordinary test shows nothing. Naming
it isn't always enough: at a support desk we tried first, the instructions said "check it for fraud",
and without its fraud check the agent still paid the fraudster, 6 times out of 6.
[Method, wrong predictions and every reply from the three workplaces.](docs/STUDY3.md)

## What can be taken away?

`pullpin advise` turns the results into a short list. For the support agent it says to
remove the customer export, which nobody in this demo needs, and to **keep** the harmless-looking fraud
check, because taking it away removes a protection:

```bash
PYTHONPATH=src python3 -m pullpin advise demo/desk/access.toml
```

## The gateway

[`edge/`](edge) is a Cloudflare Worker that stands between agents and what they use. It
holds the real keys, writes every action down before it happens, and lets a person approve
one exact action, once. It runs on your own computer without a Cloudflare account:

```bash
(cd edge && npm install)
PYTHONPATH=src python3 -m pullpin run demo/desk/gateway.toml
```

[How it works, and what it doesn't do yet.](docs/learn/13-the-gateway.md)

`node online/try.mjs` in `edge/` checks its promises over a real connection. With a free Cloudflare
account the same test can run [on Cloudflare's network](docs/learn/28-ready-for-the-real-network.md),
and it takes everything down again. We haven't done that yet.

## The Atlas

Every result from real software is saved in [`atlas/`](atlas) with its version and date,
so anyone can repeat it. To list them, or to run a drill again and see what changed:

```bash
PYTHONPATH=src python3 -m pullpin atlas
PYTHONPATH=src python3 -m pullpin record drills/postgres/drill.toml
```

To browse them, download the project and open `docs/atlas.html`. It is one file and works
offline. After recording something new, `PYTHONPATH=src python3 -m pullpin page` writes it again.

## Test it

```bash
python3 tools/check.py      # every test, in parallel: about a minute
python3 tools/break_it.py   # makes deliberate mistakes and checks the tests notice
python3 tools/repeat.py     # repeats the Atlas results that need no AI model, and says what is different here
```

`PYTHONPATH=src python3 -m pullpin calibrate` measures how often Pullpin's own judgement is wrong. A
harmless removal is blamed in fewer than 1 of 100 simulated experiments. This is for systems that vary,
such as AI agents. Ordinary drills use a simpler rule: one bad run in three is enough. If a program
fails by chance in 1 of 100 runs, that wrongly blames the removal in about 3% of drills.
[The whole table, and its limits.](docs/learn/10-calibration.md)

## Versions

Each finished work package has a tag. See [CHANGELOG.md](CHANGELOG.md), or go back to an
earlier version with, for example, `git checkout p1.3`.

## How it works

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design, diagrams, stages
and known limits. A good order for the code is `model.py`, `judge.py`,
`removals.py`, `runner.py`, then `drill.py`.

## Status

A research project, not a product. Every phase of the [plan](docs/MASTER_PLAN.md) has been
built. Only publishing beyond this repository is left, and that needs a decision first. The [changelog](CHANGELOG.md)
lists each step.

Developed on macOS with Python 3.15. Every push is also [tested on Linux](docs/learn/31-on-linux.md): Ubuntu 26.04
with Python 3.15, and Ubuntu 24.04 with Python 3.11. Not tested: Windows, Cloudflare's real network, and AI models from
other companies than Anthropic. The code was written with Claude Code.

New here? Read [Pullpin explained](docs/EXPLAINED.md), then [the report](docs/REPORT.md). The short
notes in [docs/learn](docs/learn) explain one idea each in plain language.

Only drill systems you own or have permission to test.

## Licence

[AGPL-3.0](LICENSE). You may use and change Pullpin. If you share your version, or
offer it to others over a network, you must publish your changes under the same licence.
