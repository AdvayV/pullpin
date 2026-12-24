# What stops being safe when something goes missing?

*25 December 2026. Tested on one Mac with [Pullpin](../README.md). The method and the
predictions were [published first](STUDY.md).*

## In short

We took one thing away from ordinary software (a key, a certificate, a setting or an
encryption method) and watched whether it stopped or carried on unprotected.

- **4 of 16 new cases failed open.** The program carried on, reported success and had lost a
  protection. One more reported success while its data was gone.
- **Every quiet loss was of something the program treated as optional.** When a setting
  demanded it, the loss was loud. Most of the quiet failures have such a setting.
- **An AI agent did the same.** When its fraud check disappeared, Claude Haiku paid the
  fraudster 6 times out of 6. Told to stop if a tool is missing, it paid 0 out of 24.

None of this is a new security hole. For the well-known programs it is documented behaviour,
or follows from how the setting is meant to work. The point is that the program reports success. The PostgreSQL programs print nothing at all.
Two others leave a hint: SSH prints one line about adding a new server, and Redis writes a
warning in its log.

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

**What to do with it.** For each protection, ask: "if this disappeared tonight, would
anything stop?" If not, look for the setting that turns *use it if it's there* into *refuse
without it*. Then remove it in a test copy and check.

## How good were the predictions?

16 of 20 were right. The four misses:

- Ruby on macOS ignores the variable we removed.
- `openssl s_client` had no protection to lose.
- git and rsync survived where we expected them to break. Their default setting is safer than
  we assumed.

## What this doesn't show

- **How common this is.** The programs are what was on one Mac, not a random sample. 4 of 16
  is not a rate for software in general.
- **That the pattern always holds.** We saw it after the results were in. It needs a new set
  of cases, chosen in advance, to be tested properly.
- **Other systems and versions.** Everything ran on macOS, with the versions named in the
  [Atlas](../atlas).
- **Other AI models.** The agent was one model, Claude Haiku 5.5, in one made-up support desk.

## A mistake we found in our own tool

Case 1b first came out as "survives". That contradicted the manual, so we looked closer:
some guards never felt what had been removed. The tool was fixed, the test for it was
added, and every earlier result that could have been affected was run again. None changed.

## Repeat it

```bash
python3 tools/check.py study
```

One case: `PYTHONPATH=src python3 -m pullpin run drills/study/01b-psql.toml`

Sources for "documented": PostgreSQL 18 manual, [SSL support](https://www.postgresql.org/docs/18/libpq-ssl.html)
(it discourages relying on `require` to check certificates), and OpenBSD's
[ssh_config](https://man.openbsd.org/ssh_config) on `accept-new`.
