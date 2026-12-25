# Optional, or demanded?

**The idea.** Settings often ask for something in one of two ways:

- *Use it if it's there*: a wildcard, "if exists", a file the program looks for by itself.
- *I want exactly this*: a file name, or an option that insists.

You would expect the first to vanish quietly and the second to complain.

**What we found** ([all 32 cases](../STUDY2.md)). The first half is true almost every time:
13 of 14. The second is a coin flip: in 6 of 12 cases the program carried on without a file that was
named exactly. Only options that exist to insist, such as `npm ci` or `--locked`, always complained (6 of 6).

**The example to remember.** An SSH server's main settings say:

```text
Include /etc/ssh/extra/security.conf
```

That file says `PasswordAuthentication no`. Delete the file, and the server starts as usual
and accepts passwords again. `sshd -t`, which checks the settings, reports no problem. Only
`sshd -T`, which prints the settings *in force*, shows it.

**Why programs do this.** It is on purpose. A server that refuses to start because of one
missing file can lock you out of your own machine. "Keep going" is the friendly choice for
availability, and the risky one for protection.

**Lock files.** `npm install`, `uv sync` and `cargo fetch` make a new lock file when it is
missing. The old one held the package's fingerprint. Without it, nobody notices that a package
was changed. Use the strict command on build servers. **Go is the exception.** It asks a public
checksum database as well, and refuses what isn't listed there. We first got this wrong, because our own test had
switched that database off.

**How a rule should be tested.** We noticed the pattern after the first study, so we wrote
the rule down, sorted new cases before running them, and fixed in advance what would count
as "holds" and "wrong". It came out in between. Had we only looked for examples that fit,
we would now believe that naming a file is enough, and it fails half the time.

**Try it.** `PYTHONPATH=src python3 -m pullpin run drills/study2/05b-sshd.toml`
