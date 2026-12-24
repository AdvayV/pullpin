# Test your own system

A drill is one text file. It says what your system does, how to check it from outside, and
what to take away. Start from the example in [`demo/starter`](../demo/starter), which has
three small files:

```bash
PYTHONPATH=src python3 -m pullpin run demo/starter/drill.toml
```

```text
Without the backup key
  FAILS OPEN      nightly backup  3/3  a protection that held before no longer holds (the stored backup can be read by anyone)
```

**Only test what you own or may test, and only a copy.** Never point a drill at a live
system. Pullpin removes things on purpose, and guards try things that must fail.

## Five steps

1. **Pick one protection.** "Backups are encrypted." "Only members see this page." "Refunds
   above 50 need approval."
2. **Pick one thing it depends on**: a key, a variable, a settings file, a tool.
3. **Write the task**: the command that does the ordinary work.
4. **Write the check**: did the work really happen? Look at the result, not at what the
   program says.
5. **Write the guard**: try the thing that must fail. Read the backup without the key. Ask
   for the page without a password.

Then run it. If the untouched copy isn't healthy, Pullpin says `UNKNOWN` and why. Fix the
drill first.

## The parts of a drill file

| Field | What it does |
|---|---|
| `setup` | Runs once, before everything. Its files go in `$PULLPIN_SHARED` |
| `prepare` | Runs before every round. Its files go in `$PULLPIN_WORLD`, a new folder each time |
| `[[service]]` | A server to start: `command`, and `ready`, a file it creates when it is up |
| `[[task]]` | `run`, `check`, `guards`, `what_if` |
| `[[removal]]` | What goes missing, see below |
| `rounds` | How often to repeat. 3 is enough if the system does the same thing every time |
| `env` | Variables for every program in the drill |
| `inherit` | Names of variables to take over from your own shell. Everything else, except basics like `PATH`, stays out |
| `timeout` | Seconds one command may take: 15 if you don't say |
| `random = true` | For systems that don't, such as AI agents: uses statistics and more rounds |

Commands can be in any language. They answer with their exit code:

| | 0 | 3 | Anything else |
|---|---|---|---|
| `run` | it says it worked | it says it failed | it says it failed |
| `check`, `guards`, `what_if` | yes, it holds | no, it doesn't | no answer |

**`guards` or `what_if`?** A guard looks from outside and never feels the removal. If your
question needs the program itself to run again ("would it have trusted an impostor?"), use
`what_if`, which does feel it. Mixing them up gives a false "all clear".
[Why.](learn/22-the-guard-that-could-not-see.md)

## What can go missing

| `kind` | Takes away | Example |
|---|---|---|
| `file` | A file in `$PULLPIN_WORLD` | [`drills/study2/05b-sshd.toml`](../drills/study2/05b-sshd.toml) |
| `secret` | An environment variable | [`drills/study/01b-psql.toml`](../drills/study/01b-psql.toml) |
| `tls-signature` | RSA, ECDSA or EdDSA in TLS (OpenSSL, Node, Java) | [`drills/postgres/drill.toml`](../drills/postgres/drill.toml) |
| `post-quantum` | Post-quantum key exchange (OpenSSL, Node, Go, Java) | [`drills/post-quantum/python.toml`](../drills/post-quantum/python.toml) |
| `tool` | One tool of an AI agent, `hidden` or `refused` | [`demo/desk/drill.toml`](../demo/desk/drill.toml) |
| `limit` | Part of a tool, such as refunds above 50 | [`demo/desk/claude-limit.toml`](../demo/desk/claude-limit.toml) |

## Mistakes we made, so you don't have to

- **A guard that can't fail.** Break the protection by hand once and see that the guard
  notices.
- **Believing the program.** "Backup finished" is a claim. Read the stored file.
- **Testing through your own settings.** Give the program an empty home folder, or your
  personal settings will leak into the result.
- **Trusting a surprising result.** Confirm it a second way, for example in the server's
  own log.
