# Python's cryptography package: the setting that says "no"

Tested on 25 December 2026 with `cryptography` 51.0.1 on macOS. The package brings its own OpenSSL
(4.1.1), separate from the one Python uses.

**The story.** Customers send a shop their certificate in a file locked with a password (a `.p12`
bundle). Old tools used locks from the nineties, such as 40-bit RC2, which can be broken
without the password. The shop wants to refuse those. The package can still open them, unless you tell it not to.

| What goes missing | What happened |
|---|---|
| **The variable `CRYPTOGRAPHY_OPENSSL_NO_LEGACY`, which switches old encryption off** | **Fails open: the old bundle is opened** |
| **The rules file that `OPENSSL_CONF` points to, with the same rule in it** | **Fails open: the old bundle is opened** |
| The password for storing a new key | Breaks: "Password must be 1 or more bytes", and nothing is stored |

In both of the first two cases modern bundles still open, so the shop's work goes on as usual. The
variable still points to the rules file that is gone, and nobody mentions it.

**Is it a security hole?** No. The [package's documentation](https://cryptography.io/en/latest/openssl/)
says that old encryption is on unless you set the variable. The point is where the protection
lives: outside the program, in one line of a start script. Move the program to another
machine and forget that line, and nothing tells you.

**Compare the third row with Redis.** With an empty password, [Redis](19-redis.md) starts without
one. This package refuses. The difference is one check: "nothing" isn't accepted as a password.

**How we know it is the lock.** The old and the new bundle hold the same certificate and have the
same password. The guard also demands that the modern one still opens. Otherwise a program that
refuses everything would look safe. We checked in a second way too: used directly, old methods such as Blowfish and
RC2 are gone with the variable and back without it.

**Two traps we saw on the way.**

- `CRYPTOGRAPHY_OPENSSL_NO_LEGACY=0` and an empty value both leave old encryption on. The word
  `false` switched it off, just like `1`. So `false` does the opposite of what it seems to say about old encryption.
- A refused old bundle gives the message "Invalid password or PKCS12 data", even with the right password.
  Someone who believes that message looks in the wrong place, and may remove the setting to "fix" it.

**How to avoid it.** Let the program check for itself when it starts: try to open an old bundle, and
stop if that works.

**Limits.** One version, and only the ready-made package from PyPI. The three results were the same on one Mac and
[on Ubuntu](31-on-linux.md). A package built from source or by a
Linux distribution may use the system's OpenSSL and behave differently.

**Try it.** The package isn't part of Pullpin, so install it in this project's own environment first:

```bash
python3 -m venv .venv && .venv/bin/pip install cryptography==51.0.1
PYTHONPATH=src python3 -m pullpin run drills/cryptography/variable.toml
```

Then change the `"1"` in `variable.toml` to `"0"`. Guess the verdict before you look.
