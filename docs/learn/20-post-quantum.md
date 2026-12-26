# Losing post-quantum protection without a word

Tested on 25 December 2026 on macOS. Each program downloads a page from a server on the
same computer that supports the new post-quantum key exchange (X25519MLKEM768). Then the
program loses that ability.

| Program | What happened |
|---|---|
| Python 3.15.3 (OpenSSL 4.1.1) | **Fails open** |
| Node 22.24.0 (OpenSSL 3.5.10) | **Fails open** |
| Java 27.0.1.1 | **Fails open** |
| Go 1.27.5 | **Fails open** |
| wget 1.25.0 (OpenSSL) | **Fails open** |

**What "fails open" means here.** The download works, and it is still encrypted. But both
sides quietly fell back to X25519, the classic key exchange. Someone who records that
traffic today could unlock it once a large quantum computer exists. No program said a
word.

**Is it a security hole?** No. TLS is designed to agree on the best method both sides
know. That is how old and new programs can talk to each other at all. The point is a blind
spot: a company that has "moved to post-quantum encryption" can lose it through one old
library, one setting or one box in the middle, and every check stays green.

**How we saw it.** The server names the key exchange it chose at the very start, before
encryption begins. The wire tap reads that number. The programs weren't asked.

**How to notice it.** Watch the wire, as here, or make the server log and refuse classic
key exchange where that matters. Don't rely on "it still works".

**How the removal reaches each program.** OpenSSL and Node read a settings file, Go has
`GODEBUG=tlsmlkem=0`, and Java has `jdk.tls.namedGroups`. All five can be set without
touching the program. For RSA signatures, Java can be reached the same way, but we found no
such switch in Go, so its RSA result stays `UNPROVEN`.

**Limits.** One kind of server, default client settings. The table is from one Mac. On Ubuntu 26.04 all but wget did the
same, and on 24.04 our server is too old to test it ([more](31-on-linux.md)). curl and git on macOS use
Apple's own library, and we haven't found a switch for them.

**Try it.** `PYTHONPATH=src python3 -m pullpin run drills/post-quantum/python.toml`
