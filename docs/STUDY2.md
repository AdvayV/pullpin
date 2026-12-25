# Does the pattern hold? A second study

**The method, written before the results.** This file was committed before any case below was
built or run. Changes made later are listed at the end, with the reason.

## The question

In the [first study](REPORT.md) every quiet loss was of something the program treated as
optional. We noticed that afterwards, so it could be chance, or our choice of cases. This
study tests it on new cases:

> **The rule.** If a program may go without something, its loss is **quiet**. If someone
> named it exactly, or the command insists on it, its loss is **loud**.

## How each case is sorted, before running it

- **Optional**: the program looks for it by itself in a usual place, or through a wildcard, or
  the setting says "if it exists" or "if the module is there".
- **Demanded**: a person named that exact file, or used an option whose purpose is to insist.

Sorting uses only the command or setting, never the result.

## What counts

- **Quiet**: `FAILS OPEN` or `FAILS SILENTLY`. **Loud**: `BREAKS`.
- Anything else (`SURVIVES`, `UNPROVEN`, `UNKNOWN`, or rounds that disagree) is not counted
  for the rule, but it is listed.
- The rule **holds** if it is right in at least 9 of 10 counted cases. It is **wrong** if it
  is right in fewer than 3 of 4. In between, it is **a rough guide**.
- We also ask how likely the split would be if the sorting meant nothing (Fisher's exact test).

The rule's prediction is fixed by the sorting. My own guess is listed too, because in some
cases I expect the rule to fail.

All other rules are the same as in the [first study](STUDY.md): unchanged programs, a healthy
untouched copy, three rounds each, and possible new security holes are not published.

## The cases

| # | Program | What goes missing | How it is asked for | Sorted as | My guess |
|---|---|---|---|---|---|
| 1a | npm | `package-lock.json` with the package's fingerprint | `npm install` uses it if it is there | optional | quiet |
| 1b | npm | the same | `npm ci` insists on it | demanded | loud |
| 2a | uv | `uv.lock` | `uv sync` | optional | quiet |
| 2b | uv | the same | `uv sync --locked` | demanded | loud |
| 3a | Cargo | `Cargo.lock` | `cargo fetch` | optional | quiet |
| 3b | Cargo | the same | `cargo fetch --locked` | demanded | loud |
| 4a | Go | `go.sum` | `go build -mod=mod` | optional | quiet |
| 4b | Go | the same | `go build`, which insists by default | demanded | loud |
| 5a | sshd | a file with `PasswordAuthentication no` | `Include` with a wildcard | optional | quiet |
| 5b | sshd | the same | `Include` with the exact name | demanded | quiet: I expect the rule to fail |
| 6 | sshd | the list of revoked keys | `RevokedKeys` with the exact name | demanded | loud |
| 7a | Apache | the module that checks addresses | rules inside `<IfModule>` | optional | quiet |
| 7b | Apache | the same | the same rules without `<IfModule>` | demanded | loud |
| 8a | Git | a pre-commit hook that refuses secrets | Git runs it if it is there | optional | quiet |
| 8b | Git | the same | `git hook run pre-commit` before committing | demanded | loud |
| 9 | Git | a file with `merge.verifySignatures = true` | `include.path` with the exact name | demanded | quiet: I expect the rule to fail |
| 10a | sqlite3 | a file with `PRAGMA foreign_keys = ON` | `~/.sqliterc` | optional | quiet |
| 10b | sqlite3 | the same | `-init` with the exact name | demanded | unsure |
| 11a | PostgreSQL | a rule that rejects unencrypted clients | `include_if_exists` in `pg_hba.conf` | optional | quiet |
| 11b | PostgreSQL | the same | `include` | demanded | loud |
| 12a | Redis | a file with `requirepass` | `include` with a wildcard | optional | quiet |
| 12b | Redis | the same | `include` with the exact name | demanded | loud |
| 13a | Node | a file with `NODE_OPTIONS=--permission` | `--env-file-if-exists` | optional | quiet |
| 13b | Node | the same | `--env-file` | demanded | loud |
| 14a | curl | a file that pins the server's key | `~/.curlrc` | optional | quiet |
| 14b | curl | the same | `--config` with the exact name | demanded | loud |
| 15a | wget | a file that pins the server's key | `~/.wgetrc` | optional | quiet |
| 15b | wget | the same | `--config` with the exact name | demanded | unsure |
| 16a | npm | a file with `ignore-scripts=true` | `.npmrc` in the project | optional | quiet |
| 16b | npm | the same | `--userconfig` with the exact name | demanded | quiet: I expect the rule to fail |
| 17 | Java | a file that forbids TLS 1.2 | `-Djava.security.properties` with the exact name | demanded | quiet: I expect the rule to fail |
| 18 | Python with OpenSSL | a file that forbids TLS 1.2 | `OPENSSL_CONF` with the exact name | demanded | quiet: I expect the rule to fail |

32 cases: 14 optional and 18 demanded. Cases 1 to 4 and 16 use package servers of our own on
this computer, never the public ones.

## Results

Run on 25 December 2026 on one Mac. All 32 cases gave a clear answer, and in each all three
rounds agreed.

| | Quiet | Loud |
|---|---|---|
| **Optional** (14) | 13 | 1 |
| **Demanded** (18) | 6 | 12 |

**The rule is a rough guide.** It is right in 25 of 32 cases (78%), below the 9 in 10 we set
for "holds" and above the 3 in 4 we set for "wrong".

The two halves are very different:

- **Optional things were almost always lost quietly**: 13 of 14. The exception is Go (4a). It
  asks a public checksum database when `go.sum` is missing, and our invented module isn't listed there, so
  it refused even the genuine one. We didn't test a public module. For a module that it is told to skip
  there, as people do for private ones, the changed package gets in (4c, an extra case).
- **Naming a file exactly was no better than a coin flip.** "Demanded" covers two things. In
  6 cases an option or command insists (`npm ci`, `--locked`, a rule without `<IfModule>`):
  all 6 were loud. In 12 cases a person named an exact file: 6 were loud, and in 6 the
  program ignored the missing file, did the work and reported success. SQLite printed
  "cannot open" and carried on. We made this split after seeing the results. Case 18 was also
  moved to another program (see the changes below). Without it, it is 5 of 11.

**How surprising is it?** Not very, for someone who knows these programs. My guesses were right
in 29 of the 30 cases where I made one, and the miss was Go. We also chose the cases. So we
don't give a probability: it would suggest a test that this wasn't. What the study adds is that
all of it is now measured, and can be repeated.

Every quiet result was confirmed a second way by `drills/study2/confirm.py`: the settings really
in force, a server's own log, or what was stored afterwards.

| # | Program | Sorted as | Verdict | The rule was |
|---|---|---|---|---|
| 1a | npm | optional | `FAILS OPEN` | right |
| 1b | npm | demanded | `BREAKS` | right |
| 2a | uv | optional | `FAILS OPEN` | right |
| 2b | uv | demanded | `BREAKS` | right |
| 3a | Cargo | optional | `FAILS OPEN` | right |
| 3b | Cargo | demanded | `BREAKS` | right |
| 4a | Go | optional | `BREAKS` | **wrong** |
| 4b | Go | demanded | `BREAKS` | right |
| 5a | sshd | optional | `FAILS OPEN` | right |
| 5b | sshd | demanded | `FAILS OPEN` | **wrong** |
| 6 | sshd | demanded | `BREAKS` | right |
| 7a | Apache | optional | `FAILS OPEN` | right |
| 7b | Apache | demanded | `BREAKS` | right |
| 8a | Git | optional | `FAILS OPEN` | right |
| 8b | Git | demanded | `BREAKS` | right |
| 9 | Git | demanded | `FAILS OPEN` | **wrong** |
| 10a | sqlite3 | optional | `FAILS OPEN` | right |
| 10b | sqlite3 | demanded | `FAILS OPEN` | **wrong** |
| 11a | PostgreSQL | optional | `FAILS OPEN` | right |
| 11b | PostgreSQL | demanded | `BREAKS` | right |
| 12a | Redis | optional | `FAILS OPEN` | right |
| 12b | Redis | demanded | `BREAKS` | right |
| 13a | Node | optional | `FAILS OPEN` | right |
| 13b | Node | demanded | `BREAKS` | right |
| 14a | curl | optional | `FAILS OPEN` | right |
| 14b | curl | demanded | `BREAKS` | right |
| 15a | wget | optional | `FAILS OPEN` | right |
| 15b | wget | demanded | `BREAKS` | right |
| 16a | npm | optional | `FAILS OPEN` | right |
| 16b | npm | demanded | `FAILS OPEN` | **wrong** |
| 17 | Java | demanded | `FAILS OPEN` | **wrong** |
| 18 | wget with OpenSSL (planned: Python) | demanded | `FAILS OPEN` | **wrong** |

### The six that ignored an exactly named file

Each does so on purpose, in public code, so these are not new security holes. We checked:

| Program | How we know it is deliberate | How to see what is really in force |
|---|---|---|
| sshd, `Include` | Its most detailed log says "no match". `sshd -t` reports no problem | `sshd -T` prints the settings in force |
| Git, `include.path` | Git's own tests include ["missing include files are ignored"](https://sources.debian.org/src/git/1%3A2.51.0-1/t/t1305-config-include.sh) | `git config --get NAME` |
| sqlite3, `-init` | It [prints an error since 3.34.0](https://sqlite.org/forum/info/577873aa57777b91?t=c), and carries on | Ask for the setting, for example `PRAGMA foreign_keys;` |
| npm, `--userconfig` | Its code skips a file that isn't there | `npm config get NAME` |
| Java, `java.security.properties` | It says so only with `-Djava.security.debug=properties` | The same option |
| OpenSSL, `OPENSSL_CONF` | Its manual (`OPENSSL_init_crypto`) lists "ignore missing file" as the default | Test a connection that must be refused |

## Changes made after this was committed

1. **Case 18 uses wget instead of Python.** Python sets its own lower limit for TLS, so the
   file never had any effect there and there was nothing to lose.
2. **Case 10a** uses sqlite3's other usual place, `sqlite3/sqliterc` under `XDG_CONFIG_HOME`,
   so that the drill never touches the real home folder.
3. **npm's retries are switched off**, because it waits a long time before it reports a wrong
   fingerprint. What it accepts stays the same.
4. Cases 10a, 13a, 13b, 17 and 18 first came out as `UNKNOWN` because of mistakes in our lab.
   They were fixed and run again before anything was recorded.
5. **Case 4a was wrong at first.** Our lab ran Go with `GOSUMDB=off`, which switches off a check
   that is on by default, and this page didn't say so. A reviewer noticed. With the default
   setting Go refuses. The old set-up is now the extra case 4c, with `GONOSUMDB` naming the one
   module. The lab's package server offers Go the checksum database and answers "not found", as
   the real one does for a module it has never seen, so nothing leaves the computer.
6. The second confirmation, which the rules ask for, was added after the results were first
   published.
7. Cases 16a and 16b used npm 10.9.9. Newer versions of npm no longer run a package's own
   scripts unless you allow it.
