# The same drills on Linux

Tested on 26 December 2026 on GitHub's own computers, with Ubuntu 26.04 (Python 3.15, OpenSSL 3.5) and
Ubuntu 24.04 (Python 3.11, OpenSSL 3.0). Until then everything had run on one Mac.

**Why it matters.** Most servers run Linux. A result from one Mac could be a habit of that Mac.

**What came out.** `tools/repeat.py` runs every recorded result again and compares the verdicts. It leaves out the 38
results with an AI model, which need an account.

| Computer | The same | Different |
|---|---|---|
| The Mac again | 109 of 109 | |
| Ubuntu 26.04 | 104 of 109 | 5 |
| Ubuntu 24.04 | 99 of 109 | 10 |

All 16 results that count in the first study are the same on Ubuntu 26.04. So are 31 of the 32 in the second study. The
other one can't be tested there, because it needs a `wget` that uses OpenSSL.

**Where the differences come from**

| Program | On the Mac | On Ubuntu | Why |
|---|---|---|---|
| curl, RSA removed | `UNPROVEN` | `BREAKS` | Apple's curl uses Apple's library, which ignores our switch. Ubuntu's uses OpenSSL |
| Ruby, without its list of trusted certificates | `UNKNOWN` | `BREAKS` | Apple's Ruby never read that list, so there was nothing to lose |
| wget on 26.04, three results | `BREAKS`, `FAILS OPEN` twice | `UNPROVEN`, `UNKNOWN` twice | Ubuntu 26.04 builds it with another library, GnuTLS. It ignores OpenSSL's settings, and agreed on no quantum-safe key with our server |
| Eight quantum-safe results on 24.04 | mostly `FAILS OPEN` | `UNKNOWN` | Our own test server runs on OpenSSL 3.0, which can't do it yet. One of the eight also needs Python 3.15. Nothing was there to be lost |

Note the wget row: the same version number, 1.25.0, but built in another way. **A version number doesn't tell you how
a program protects itself.** No difference went the dangerous way: where Pullpin couldn't tell on Linux, it said so.

**What was broken, and is repaired**

- *The switch that removes RSA did nothing with OpenSSL 3.0.* We mark names that a version may not know with a
  question mark. OpenSSL understands that only since version 3.3. Before, it dropped the whole line without a word, so RSA stayed.
  Pullpin noticed that nothing had changed and said `UNPROVEN`, which is what [the proof](05-clients-and-honesty.md) is for. Now there
  are three lines, for three generations of OpenSSL, and each version uses the last one that it can read. We have tried it on 3.0, 3.5
  and 4.1. For 3.2 we read its source code and imitated it.
- *Pullpin could crash while tidying up.* After each round it looks through all running programs for any it has
  left behind. With Python 3.11, if one ended at the moment it was looked at, Pullpin stopped with an error. That
  needs bad luck: the same code passed several times, then failed once on GitHub. Pressing "run again" would have hidden it.
- *Apache didn't start.* Ubuntu calls it `apache2`, and has one of its parts built in.

**Tests that couldn't fail.** Four tests check that Pullpin leaves no program running. They used a program of the
system, because macOS hides what such a program carries. Linux doesn't hide it, so a second safety net caught what the first
one let through, and the tests passed even with the first one broken. We found three by reading, and the fourth by planting
[deliberate mistakes](../../tests/breakages.toml) on Linux as well: 297 of 298 were caught. Now those programs carry
nothing on either system. A second round missed another one, which the first had caught. That test only worked on a fast enough
computer. Now it doesn't depend on speed. In the third round, all 304 that can be made on Linux were caught.

**Skipped isn't passed.** A test whose program is missing used to be skipped with one quiet line. Now
`tools/check.py` lists each one with its reason. On GitHub every exception must be announced, and the run also fails
if an announced one is no longer needed. The first version of this check had a hole itself. If a program printed something
at the wrong moment, a skipped test went unnoticed. Three independent reviewers (other Claudes) found that
and nine other weak spots. We changed the code or the text for all ten.

**Limits.** Ubuntu only, on ordinary PC processors. No Windows. The [seal](14-replay.md) is weaker on Linux than on macOS. GitHub's
computers are a fresh installation, not a server that has been changed for years.

**Try it.** `python3 tools/repeat.py redis` repeats the Redis results on your computer. Leave the word out for all of them.
Or open the [test runs](https://github.com/AdvayV/pullpin/actions) and look at "Compare Linux with the Atlas".
