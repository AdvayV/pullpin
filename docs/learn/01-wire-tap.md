# The wire tap

**What it does.** It sits between two programs, passes everything along unchanged and
keeps a copy. Afterwards a guard asks: can I read the secret in that copy?

**Why we need it.** A program can say "sent securely" and be wrong. Its own logs repeat
the mistake. The bytes on the wire can't: if we can read the customer list there, so can
anyone else on the network.

**Two details worth understanding**

- *One recording per direction.* Networks cut data into pieces, so "customer list" may
  arrive as "custo" and "mer list". Mixing both directions in one file could put other
  bytes in the middle, and we would miss it.
- *Silence is not safety.* If nothing crossed the wire, the guard says "no answer"
  instead of "safe". Otherwise a broken tap would make everything look secure.

**Limit.** It looks for exact text. Compressed or re-encoded data would slip past.

**Try it.** In `src/pullpin/tap.py`, make `unseen` return 0 when nothing was recorded.
Run the tests and see which one complains.
