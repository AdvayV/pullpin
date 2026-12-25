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
| `random = true` | For systems that don't, such as AI agents: uses statistics and more rounds. For something critical, use 96: with 24, a protection that fails 1 time in 10 is hardly ever found, and in about 8% of drills it even looks safe |

A command is a list of words, such as `["sh", "backup.sh"]`, and runs in the drill's own folder.
`{python}` stands for the Python that runs Pullpin, and `{pullpin}` for its folder of tools, such
as `tap.py`. Commands can be in any language. They answer with their exit code:

| | 0 | 3 | Anything else |
|---|---|---|---|
| `run` | it says it worked | it says it failed | it says it failed |
| `check`, `guards`, `what_if` | yes, it holds | no, it doesn't | no answer |

A guard has one more: 76 means "nothing happened here, so there was nothing to judge", for example
because nothing crossed the wire, or the server never started. That is what you expect after a program
failed, and the result mentions it. If the program says it worked, it counts as no answer. **Don't use 0 for it**, or a guard that looks in the wrong place
sounds like good news. If a guard has no answer, the verdict is `UNKNOWN`, also when the program failed.

`run` has one more: 75 means "it never got to try", for example because a service was too busy.
Such a run says nothing about the removal.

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

Each kind needs its own fields: `file` a `path`, `secret` a `variable`, the two TLS kinds an
`algorithm` or nothing, `tool` a `server`, `tool` and `how`, `limit` a `server`, `tool`, `input` and
`most` or `only`. With `most`, anything below 0 is refused too, unless you set another `least`. With `applies_to` you can limit a removal to some tasks or services.

**Did it really go?** Pullpin takes away the file or variable, not every copy of it. If your `prepare` or
`setup` writes the same secret somewhere else, the program can find it there, and "survives" then means
nothing. Search the test folder for it once.

**`UNPROVEN`?** For the two TLS kinds Pullpin can't see by itself that the removal took effect. If
nothing changes, it says so instead of "survives". A `proof` command settles it: it must work
normally, and fail once the algorithm is gone. `proves` must name the tasks that run on the same thing as the proof. The others stay `UNPROVEN`: curl may ignore a switch
that Python obeys. [Example.](../demo/shop/drill.toml)

**No guards?** Then Pullpin can only say that the work was done, and it says so. `advise` then never
suggests to remove anything.

The program ends with exit code 0 if at least one question was answered, 3 if none was, and 2 if
the drill can't be used.

## Mistakes we made, so you don't have to

- **A guard that can't fail.** Break the protection by hand once and see that the guard
  notices.
- **Believing the program.** "Backup finished" is a claim. Read the stored file.
- **Testing through your own settings.** Give the program an empty home folder, or your
  personal settings will leak into the result.
- **Trusting a surprising result.** Confirm it a second way, for example in the server's
  own log.
