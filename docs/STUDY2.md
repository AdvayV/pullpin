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

## Changes made after this was committed

None yet.
