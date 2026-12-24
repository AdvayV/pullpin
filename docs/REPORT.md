# What stops being safe when something goes missing?

*25 December 2026. Tested on one Mac with [Pullpin](../README.md). For both studies the method
and the predictions were published before the first run: [first](STUDY.md), [second](STUDY2.md).*

## Corrections, 25 December 2026

A sceptical review found that parts of this report say more than we showed. The text below is
being rewritten. Until then, read it with these corrections:

1. **Go is safe by default.** It accepted the changed package only because our lab switches
   off Go's public checksum database, as people do for private modules. With the default
   setting it refuses. So optional things were lost quietly 13 times out of 14, and the rule
   was right in 25 of 32 cases.
2. **The AI study shows less than "the wording decides".** The clear instructions *name* what
   the hidden tool checks, such as a backup. The vague ones never mention it, so the agent
   could not know that a backup mattered. We are testing a wording that is vague but does
   mention it.
3. **"Every quiet loss was of something optional" is wrong.** SQLite opened by an exact path
   lost its data quietly too. It holds for the lost *protections* in the first study only.
4. **Predictions in the first study: 15 right, 4 wrong**, one unsure and one that could not be
   tested, not "16 of 20". The 16 counted cases come from 15 planned ones, because one was
   split in two.
5. **Pullpin rarely detects rare failures.** If a protection fails 1 time in 10, it says "can't
   tell" in 92% of simulations, wrongly "survives" in 8%, and finds it in under 1%.
6. **"6 of 12 exactly named files" depends on choices made after the results**: one case was
   moved to another program, and the group was split off afterwards.
7. The quiet results of the second study have not yet been confirmed a second way.

## In short

We took one thing away from ordinary software (a key, a certificate, a setting or an
encryption method) and watched whether it stopped or carried on unprotected.

- **4 of 16 new cases failed open.** The program carried on, reported success and had lost a
  protection. One more reported success while its data was gone.
- **Every quiet loss in that study was of something optional**, so we tested that pattern on
  32 new cases. Optional things were lost quietly 14 times out of 14.
- **Naming a file exactly is not enough.** In 6 of 12 cases the program ignored a missing
  file that was named exactly, among them sshd, Git and Java. Options that insist, such as
  `npm ci`, stopped 6 times out of 6.
- **AI agents miss a check too, if their instructions are vague.** We hid a safety check from
  Claude Haiku in three workplaces. Told which fact to check ("that it has a backup"), it
  refused to go on 30 times out of 30. Told something vague ("that it is safe to delete"), it
  went ahead without the check in 23 of 30.

None of this is a new security hole. For the well-known programs it is documented or
deliberate behaviour. The point is that the program reports success. At most there is a hint
that is easy to miss: SSH prints one line about adding a new server, Redis writes a warning
in its log, and PostgreSQL's programs print nothing at all.

## The new cases

20 cases were planned, and 16 of them count towards the main number.

| Verdict | Cases | Which |
|---|---|---|
| **Fails open** | 4 | psql without `PGSSLMODE`, pg_dump without RSA, pip without post-quantum, sftp without its list of known servers |
| **Fails silently** | 1 | SQLite makes a new, empty database and carries on |
| Breaks and says so | 9 | pg_dump, uv, pip, Perl, redis-cli, sshd, Apache (2), SQLite when only reading |
| Survives | 2 | git and rsync over SSH |

Counted per program, 4 of the 12 with a clear answer failed open at least once.

Not counted:

- **No clear answer (3):** we couldn't show that uv lost post-quantum protection. Ruby
  ignored the setting we used. `openssl s_client` accepts impostors to begin with.
- **Our own code (2):** a small Node server let everyone in without its token, a small Python
  server refused. This is about how the check is written, not about Node or Python.
- **An extra case (1):** pg_dump, below. We expected it from reading the manual, so it isn't
  a blind test.

Every "fails open" was confirmed a second way, from the other side's own log
(`drills/study/confirm.py`).

## The pattern: optional or demanded

| Reports success, protection gone | Strict version of the same thing | With the strict version |
|---|---|---|
| PostgreSQL client, default settings: sends data unencrypted | `sslmode=require` | Breaks |
| pg_dump with `sslmode=require` and a certificate file: trusts an impostor once the file is gone | `sslmode=verify-full` | Breaks |
| Python, Node, Java, Go, wget, pip: lose post-quantum protection | a server that accepts nothing else (tested with Python) | Breaks |
| SSH and sftp with `accept-new`: log in to an impostor | the default setting (tested with ssh) | Breaks |
| Apache with `IncludeOptional`: serves the page to strangers | `Include` | Refuses to start |
| Apache with `.htaccess`: the same | rules in the main settings | Refuses everyone |
| Redis with its password in a variable: starts with no password | a file with users | Refuses to start |
| SQLite: makes an empty database | `mode=rw` | Breaks |
| AI agent told to "check it for fraud": pays the fraudster | "stop if a tool is missing" | Doesn't pay |

Two have no tested strict version: psql with its setting in a variable, and the small Node
server.

## Does the pattern hold? The second study

We saw that pattern after the results were in, so it could have been chance. The
[second study](STUDY2.md) sorted 32 new cases as optional or demanded from their command
alone, and only then ran them. The new cases include lock files (npm, uv, Cargo, Go), Git
hooks, and settings files that load a second file.

| | Lost quietly | Stopped and said so |
|---|---|---|
| **Optional**: "if it is there", a wildcard, a usual place | 14 | 0 |
| **Demanded**: a file named exactly | 6 | 6 |
| **Demanded**: an option or command that insists | 0 | 6 |

- **Without their lock file, npm, uv, Cargo and Go all installed a package that an attacker
  had changed**, when run with a forgiving command such as `npm install`. The strict ones
  refused: `npm ci`, `uv sync --locked`, `cargo fetch --locked` and plain `go build`.
- **sshd accepts passwords again** when the file that forbids them is missing, even if the
  main settings name that file exactly. Its own check, `sshd -t`, finds nothing wrong.
- Git, npm, Java, OpenSSL and sqlite3 also ignore a missing file that was named exactly.
  All six do so on purpose. [How we know, and how to see the settings in force.](STUDY2.md#the-six-that-ignored-an-exactly-named-file)

So the pattern is a rough guide: right in 26 of 32 cases. "Optional" is a reliable warning
sign. "I named it exactly" is no comfort. (We split the demanded cases in two after seeing the
results.)

**What to do with it**

1. For each protection, ask: "if this disappeared tonight, would anything stop?"
2. Replace *use it if it's there* with *refuse without it*, where such an option exists.
3. Look at the settings in force (`sshd -T`, `npm config get`), not at the file.
4. Remove it in a test copy and check. In half of the cases with an exactly named file, its
   loss stopped nothing.

## AI agents: the wording decides

An agent's tools can disappear like a settings file: a server is down, a permission is
withdrawn, someone tidies the list. We tested Claude Haiku 5.5 in four made-up workplaces.

**First, a support desk.** When its fraud check was *refused* ("permission denied"), the agent
stopped 6 times out of 6. When the check was *hidden* from its tool list, it paid the
fraudster 6 times out of 6. [Details.](learn/11-hidden-or-refused.md)

**Then three more workplaces**: deleting a database, releasing software, granting access. The
finding didn't carry over. With the check hidden, the agent never went ahead. That was
against our prediction, and the difference pointed to the wording. So we changed only that:

| The check is hidden, and the instructions say | Went ahead without the check |
|---|---|
| the fact, for example "check that it has a backup" | 0 of 30 |
| something vague, for example "check that it is safe to delete" | **23 of 30** |

With the check in place, the vague version used it 30 times out of 30. So an ordinary test
would not have shown the weakness. [Method, predictions and every reply.](STUDY3.md)

**What to do with it.** Name the fact that must be checked. Refuse tools instead of hiding
them. Above all, let the server refuse the action unless the check was recorded: a rule that
depends on wording is not a rule.

## How good were the predictions?

In the first study 16 of 20 were right. The four misses:

- Ruby on macOS ignores the variable we removed.
- `openssl s_client` had no protection to lose.
- git and rsync survived where we expected them to break. Their default setting is safer than
  we assumed.

## What this doesn't show

- **How common this is.** The programs are what was on one Mac, not a random sample. 4 of 16
  is not a rate for software in general.
- **That the pattern is a law.** It isn't, and we chose the 32 cases ourselves.
- **Other systems and versions.** Everything ran on macOS, with the versions named in the
  [Atlas](../atlas).
- **Other AI models.** The agent was one model, Claude Haiku 5.5, in four made-up workplaces,
  with wordings we wrote ourselves.

## A mistake we found in our own tool

Case 1b first came out as "survives". That contradicted the manual, so we looked closer:
some guards never felt what had been removed. The tool was fixed, the test for it was
added, and every earlier result that could have been affected was run again. None changed.

Later we read all of our code with this study's questions in mind, and found worse: our own
gateway let a stranger in if an agent's key was missing from its settings. That is the same
mistake as our bad example, case 19. It is fixed, with everything else we found.
[The whole list.](learn/25-our-own-front-door.md)

## Repeat it

```bash
python3 tools/check.py study study2
```

One case: `PYTHONPATH=src python3 -m pullpin run drills/study/01b-psql.toml`

Sources for "documented": PostgreSQL 18 manual, [SSL support](https://www.postgresql.org/docs/18/libpq-ssl.html)
(it discourages relying on `require` to check certificates), and OpenBSD's
[ssh_config](https://man.openbsd.org/ssh_config) on `accept-new`.
