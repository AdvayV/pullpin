# What MySQL does without its encryption key

Tested on 25 December 2026 with MySQL 8.4.13 (Homebrew, macOS, Apple silicon), using a
throwaway server and default settings.

| Program | Key file missing | RSA switched off |
|---|---|---|
| First login over the network | Breaks | Breaks |
| **Network login after a local one** | **Fails open** | Breaks |
| **Client that fetches the server's public key** | **Fails open** | Breaks |
| Client that insists on encryption | Breaks | Breaks |

**What happens.** Without its key the server still starts. It writes two warnings to its
log and runs with no encryption. The client's default setting is "prefer encryption", so
it carries on without. Usually the password step then stops it, because MySQL won't send
a new password over an open line. But once the server remembers that user from an earlier
login, it skips that step. The next network login works, and the data crosses the wire
unencrypted with no warning to the person running it.

**Is it a security hole?** No. The [manual](https://dev.mysql.com/doc/refman/8.4/en/connection-options.html)
documents that the default falls back to an unencrypted connection. It is a risky
default whose effect is easy to miss: the same command is refused one minute and leaks
the next, depending on who logged in before.

**How to avoid it.** Use `--ssl-mode=REQUIRED` or stricter in clients, or create the
account with `REQUIRE SSL`. The first is tested here; the second is from the manual.

**We guessed wrong first.** We expected the client to drop encryption when RSA was
switched off. It didn't. It only falls back when the server says it has no encryption,
not when setting it up fails.

**Try it.** `PYTHONPATH=src python3 -m pullpin run drills/mysql/drill.toml`
