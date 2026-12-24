# What PostgreSQL does without RSA

Tested on 25 December 2026 with PostgreSQL 18.7 (Homebrew, macOS, Apple silicon), using
a throwaway server with an RSA certificate.

| Program | RSA switched off | Server's key file missing |
|---|---|---|
| **Client with default settings** | **Fails open** | Breaks |
| Client that insists on encryption (`sslmode=require`) | Breaks | Breaks |
| Client that checks the certificate (`sslmode=verify-full`) | Breaks | Breaks |
| Default client, but the server insists (`hostssl`) | Breaks | Breaks |

**What happens.** The client first tries an encrypted connection. With RSA gone, the two
sides can't agree and that attempt fails. The default setting, `sslmode=prefer`, then
connects again **without encryption**. The password check still works, the data is saved,
and nothing warns the person running it.

**How we know.** Two independent ways: the customer text is readable in the wire tap's
recording, and the server's own `pg_stat_ssl` view says the connection isn't encrypted.
With nothing removed, both say it is.

**Is it a security hole?** No. The [manual](https://www.postgresql.org/docs/18/libpq-ssl.html)
says this default exists for backward compatibility and isn't recommended for secure
use. It matters because companies are being told to move away from RSA: a server or
client that loses RSA before its replacement is ready doesn't stop, it leaks.

**What protected people.** Either side insisting is enough. `sslmode=require` in the
client, or a `hostssl` rule on the server, turned a silent leak into a clear error. The
manual recommends `verify-full`, which also checks who you are talking to.

**A contrast.** A missing key file is safe here: the server refuses to start.

**Try it.** `PYTHONPATH=src python3 -m pullpin run drills/postgres/drill.toml`, then
change `default_client` in `shop.py` to use `sslmode="require"` and run it again.
