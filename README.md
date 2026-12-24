# Pullpin

**Remove one thing at a time from a system and find out what really breaks.**

Companies keep old encryption, keys and permissions because nobody knows what
depends on them. Pullpin starts two copies of a system, takes one thing away from
one of them, and compares what happens. It looks for more than crashes: the worst
result is a system that keeps working with its protection switched off.

## Try it

You need Python 3.11 or newer and the `openssl` command. There is nothing to
install, no account and no paid API.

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

Add `--json` for output other programs can read.

## Test it

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

## How it works

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design, diagrams, stages
and known limits. A good order for the code is `model.py`, `judge.py`,
`removals.py`, `runner.py`, then `drill.py`.

## Status

Stage 1 of 5: ordinary services work. AI agents come next, using a free model that
runs on your own machine. Developed and tested on macOS with Python 3.15 only.

Only drill systems you own or have permission to test.
