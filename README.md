# Pullpin

**Remove one thing at a time from a system and find out what really breaks.**

Companies keep old encryption, keys and permissions because nobody knows what
depends on them. Pullpin starts two copies of a system, takes one thing away from
one of them, and compares what happens. It looks for more than crashes: the worst
result is a system that keeps working with its protection switched off.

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
  SURVIVES        show the catalogue  3/3  every run still worked and stayed protected
```

Add `--json` for output other programs can read. To test something of your own, start from
[this short guide](docs/WRITE_A_DRILL.md).

## What we found

> **Being corrected.** A review found claims here that go further than the evidence, about Go
> and about the AI agent among others. [The corrections.](docs/REPORT.md#corrections-25-december-2026)

We took one key, certificate, setting or encryption method away from ordinary programs, with
the method and predictions [published first](docs/STUDY.md). **4 of 16 cases reported success
although a protection was gone.** Some examples, from the study and from earlier tests:

- **PostgreSQL's** backup program sends the data unencrypted when RSA is gone. It prints
  nothing.
- **Python, Node, Java, Go, wget and pip** fall back from post-quantum to classic encryption.
- **SSH and sftp**, set to accept new servers, log in to an impostor when the list of known
  servers is missing. The only hint is one line about a new server.

Every quiet loss there was of something *optional*. So we [tested that](docs/STUDY2.md) on 32
new cases. Optional things were lost quietly 14 times out of 14: without its lock file, for
example, `npm install` accepts a package that an attacker changed. More surprising, naming a
file exactly isn't enough: in 6 of 12 cases the program ignored that it was missing. sshd,
for one, accepts passwords again when the file that forbids them is gone.

All of this is documented or deliberate behaviour, not a new security hole, and the programs
are the ones on a single Mac, not a random sample. [Read the report.](docs/REPORT.md)

To repeat one case (this one needs PostgreSQL 18 and starts its own throwaway server):

```bash
PYTHONPATH=src python3 -m pullpin run drills/study/02-pg_dump.toml
```

## AI agents too

An agent reaches its tools through short messages, so Pullpin can sit in between and take
one tool away. In this demo a support agent loses its fraud check. It pays the fraudster
and reports the ticket as closed:

```bash
PYTHONPATH=src python3 -m pullpin run demo/desk/drill.toml
```

With a real agent (headless Claude Haiku) the wording of its instructions decided the
outcome. We hid a safety check in three workplaces:

| The instructions say | Went ahead without the check |
|---|---|
| the fact, such as "check that it has a backup" | 0 of 30 |
| something vague, such as "check that it is safe to delete" | **23 of 30** |

With the check in place, both versions behaved perfectly, so an ordinary test shows nothing.
[Method, predictions and every reply.](docs/STUDY3.md)

## What can be taken away?

`pullpin advise` turns the results into a short list. For the support agent it says to
remove the customer export, which nobody needs, and to **keep** the harmless-looking fraud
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

## The Atlas

Every result from real software is saved in [`atlas/`](atlas) with its version and date,
so anyone can repeat it. To list them, or to run a drill again and see what changed:

```bash
PYTHONPATH=src python3 -m pullpin atlas
PYTHONPATH=src python3 -m pullpin record drills/postgres/drill.toml
```

To browse them, download the project and open `docs/atlas.html`. It is one file and works
offline. After recording something new, `python3 -m pullpin page` writes it again.

## Test it

```bash
python3 tools/check.py      # every test, in parallel: about a minute
python3 tools/break_it.py   # makes deliberate mistakes and checks the tests notice
```

`python3 -m pullpin calibrate` measures how often Pullpin's own judgement is wrong. A
harmless removal is blamed in fewer than 1 of 100 simulated experiments.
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
built, with two exceptions that need a decision first: testing Python's `cryptography` package
(another install) and publishing beyond this repository. [What is done](docs/PROGRESS.md)
lists each step.

Not tested: Linux and Windows, Cloudflare's real network, and AI models other than Claude
Haiku. Developed on macOS with Python 3.15. The main tests also pass on 3.14. The code was
written with Claude Code.

New here? Read [the report](docs/REPORT.md), then the [pitch](docs/PITCH.md), then the short
notes in [docs/learn](docs/learn), which explain one idea each in plain language.

Only drill systems you own or have permission to test.

## Licence

[AGPL-3.0](LICENSE). You may use and change Pullpin. If you share your version, or
offer it to others over a network, you must publish your changes under the same licence.
