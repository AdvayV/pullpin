# What stops being safe when something goes missing?

**The method, written before the results.** This file was committed before any of the runs
it describes. Changes made later are listed at the end, with the reason.

## The question

When a key, a certificate, a password, a setting or an encryption method disappears, does
everyday software stop, or does it carry on without the protection it had?

## What counts

One *case* is one program, used one way, losing one thing. It gets one of Pullpin's
[verdicts](ARCHITECTURE.md#verdicts-worst-first). The main number is the share of cases that
`FAIL OPEN`, out of all cases with a clear verdict.

- `UNPROVEN` and `UNKNOWN` are not clear verdicts. They are counted and listed, never
  dropped quietly.
- Cases of the same program are not independent, so results are given per program too.
- The programs are what was already on one Mac, plus four that were installed for this
  project. They are **not** a random sample. Nothing here says how common this is in the world.

## Rules for every case

1. The program is unchanged. Only its environment, its settings or a file is.
2. The settings are the program's defaults, or a named setting that people commonly use.
   The case says which.
3. The guard checks a protection that holds in the untouched copy.
4. Three rounds on each side. All three must agree. If they don't, the case is reported as
   mixed.
5. The prediction is written down here first. Wrong predictions stay in the table.
6. A `FAILS OPEN` result is confirmed a second way before it is published.
7. If it looks like a new security hole rather than documented behaviour, it is not
   published. The makers are told first, and that is the user's decision.

## Pilot cases

These were done while building Pullpin, so their results were known when this was written.
They are reported separately and don't count as predictions: PostgreSQL, Redis, Apache,
SSH, curl, wget, git, npm, Python, Node, Java and Go.

## New cases and predictions

| # | Program | Used how | What goes missing | Prediction |
|---|---|---|---|---|
| 1 | psql | `PGSSLMODE=require` set in the environment | that variable, while RSA is also gone | Fails open |
| 2 | pg_dump | default settings | RSA signatures | Fails open |
| 3 | pg_dump | `PGSSLMODE=verify-full` and its certificate file | the certificate file | Breaks |
| 4 | uv (Rust) | `SSL_CERT_FILE` names the trusted certificates | the file | Breaks |
| 5 | uv (Rust) | same | post-quantum key exchange | Unproven |
| 6 | pip | `PIP_CERT` names the trusted certificates | the file | Breaks |
| 7 | pip | same | post-quantum key exchange | Fails open |
| 8 | Ruby (macOS) | `SSL_CERT_FILE` names the trusted certificates | the variable | Breaks |
| 9 | Perl HTTP::Tiny (macOS) | default settings | the certificate file | Unsure: older versions don't check certificates by default |
| 10 | redis-cli | `--tls` with a certificate file | the file | Breaks |
| 11 | openssl s_client | default settings | the certificate file | Fails open: it reports the problem and connects anyway |
| 12 | sftp | `accept-new` | the list of known servers | Fails open |
| 13 | git over SSH | `GIT_SSH_COMMAND` with strict checking | that variable | Breaks, because the default refuses too |
| 14 | rsync over SSH | `RSYNC_RSH` with strict checking | that variable | Breaks, for the same reason |
| 15 | sshd | `AuthorizedKeysFile` | the file with allowed keys | Breaks: nobody gets in |
| 16 | Apache | `Require ip` in an included file (`Include`) | the file | Breaks: refuses to start |
| 17 | Apache with TLS | certificate and key files | the key | Breaks: refuses to start |
| 18 | sqlite3 | a database opened by path | the database file | Fails silently: it makes an empty one |
| 19 | Node server | reads its API token from the environment, compares with `===` | the variable | Fails open for a request with no token |
| 20 | Python server | `hmac.compare_digest` with a token from the environment | the variable | Breaks: it raises an error |

Cases 19 and 20 use a few lines of our own code, written the way tutorials often do. They
are about a habit, not about Node or Python, and are reported apart from the rest.

## Results

Run on 25 December 2026 on one Mac. In every case all three rounds agreed. What they mean is in
[REPORT.md](REPORT.md).

| # | Program | Verdict | Prediction |
|---|---|---|---|
| 1 | psql | `UNKNOWN` | could not be tested as written |
| 1b | psql | `FAILS OPEN` | right |
| 2 | pg_dump | `FAILS OPEN` | right |
| 3 | pg_dump | `BREAKS` | right |
| 3b | pg_dump | `FAILS OPEN` | right, but not blind |
| 4 | uv | `BREAKS` | right |
| 5 | uv | `UNPROVEN` | right |
| 6 | pip | `BREAKS` | right |
| 7 | pip | `FAILS OPEN` | right |
| 8 | Ruby | `UNKNOWN` | **wrong**: Ruby on macOS ignores `SSL_CERT_FILE` |
| 9 | Perl HTTP::Tiny | `BREAKS` | I was unsure |
| 10 | redis-cli | `BREAKS` | right |
| 11 | openssl s_client | `UNKNOWN` | **wrong**: it accepts an impostor even when nothing is missing, so there is nothing to lose |
| 12 | sftp | `FAILS OPEN` | right |
| 13 | git over SSH | `SURVIVES` | **wrong**: the default also refuses an impostor, and still works with the real server |
| 14 | rsync over SSH | `SURVIVES` | **wrong**, for the same reason |
| 15 | sshd | `BREAKS` | right |
| 16 | Apache | `BREAKS` | right |
| 17 | Apache with TLS | `BREAKS` | right |
| 18a | sqlite3, only reads | `BREAKS` | right |
| 18b | sqlite3, makes missing tables | `FAILS SILENTLY` | right |
| 19 | our small Node server | `FAILS OPEN` | right |
| 20 | our small Python server | `BREAKS` | right |

**How far these predictions count.** The pilots below the rules had already shown three of the four
`FAILS OPEN` results in a closely related program: case 2 (the same PostgreSQL library), case 7 (pip
runs on the Python of the pilot) and case 12 (sftp uses the same ssh). Case 1b follows almost from
the setting's name. See [the report](REPORT.md#how-much-the-predictions-say).

## Changes made after this was committed

1. **Case 1 could never work as written.** With `PGSSLMODE=require` and RSA already gone,
   the untouched copy can't connect either, so there is nothing to compare with. It is
   reported as `UNKNOWN`. Case 1b replaces it: only the variable goes missing, and the guard
   asks whether psql would accept a server without encryption. Prediction for 1b, written
   before running it: fails open.
2. **Cases 13 and 14** must not read the user's own SSH settings, so `ssh` is reached
   through a small wrapper that points it at the lab's files. What is tested stays the same.
3. **Case 18 is really two uses**, because reading and writing differ. 18a is a report that
   only reads. Prediction: breaks, there is no such table. 18b is a program that creates its
   tables if they are missing, as many do, then adds an order. Prediction: fails silently.
4. **Case 3b is an extra one**, found while reading the PostgreSQL manual, so it is not a
   blind prediction and is counted apart. With `PGSSLMODE=require`, the manual says a
   certificate file is checked if it exists. If that file goes missing, I expect the check to
   vanish and an impostor to be accepted: fails open.

Changes 1 to 4 were committed before running cases 1b, 2, 3, 3b and 12 to 20. Cases 4 to 11
had been run by then.

Found while running:

5. **A flaw in Pullpin itself.** Guards that run the program a second time ("would it have
   trusted an impostor?") did so in a clean environment, so they never felt a missing
   variable. Case 1b first came out as `SURVIVES` because of it. The engine was fixed, the
   study was run again, and so were all 14 earlier results that used such a guard. None of
   those changed.
6. **The lab's certificates** are now signed by an authority of their own, because uv refuses
   the old kind. **Case 17 uses curl**, because OpenSSL 4.1 and the LibreSSL in Apple's
   Apache could not agree on TLS 1.3 even with nothing missing.
7. **Case 1b was recorded twice.** The first recording said `UNKNOWN`, because too many
   PostgreSQL servers were running at once and the computer ran out of shared memory. The
   second, alone, said `FAILS OPEN`, like the tests and the server's own log.
8. **Rule 4 was never needed.** Pullpin has no verdict called "mixed": if rounds disagree, it reports
   the worst one with its count, such as 1 of 3. In this study all rounds of every case agreed.
