# What stops being safe when something goes missing?

*25 December 2026. Tested on one Mac with [Pullpin](../README.md). For all three studies the
method and the predictions were pushed to GitHub before the first run:
[first](STUDY.md), [second](STUDY2.md), [third](STUDY3.md). This is the corrected version:
[what changed, and why](#what-we-had-to-correct).*

## In short

We took one thing away from ordinary software (a key, a certificate, a setting, a lock file or
an encryption method) and watched whether it stopped or carried on unprotected.

- **In 4 of 16 cases of the first study a program lost a protection and reported success.** In
  one more it reported success while its data was gone. None of the four was a surprise:
  [three repeat what our trial runs had shown](#how-much-the-predictions-say).
- **What a program treats as optional is almost always lost quietly**: 13 of 14 new cases. The
  exception is Go, which asks a public checksum database as well.
- **Naming a file exactly is not enough.** In 6 of 12 cases the program ignored a missing file
  that was named exactly, among them sshd, Git and Java. Options that insist, such as `npm ci`,
  stopped 6 times out of 6.
- **When its safety check disappears, an AI agent often carries on, much less so if something names
  the check.** We hid a safety check from Claude Haiku in three made-up workplaces. If the
  instructions named what to look at ("look into its backups"), it refused to go on, 60 times out
  of 60. If they only said "check that it is safe", it went ahead in 23 of 30. When the check was
  *refused* instead of hidden, it never went ahead. A second, larger model went ahead in 16 of 30
  and 0 of 24. Naming it isn't always enough: an earlier
  test at a support desk is a [counterexample](#third-study-ai-agents-and-hidden-checks).

None of this is a new security hole. For the well-known programs it is documented or
deliberate behaviour. Most print nothing. Some leave a hint: SSH says that it added a new
server, Redis warns in its log, Node says that it continues without the file, and SQLite prints
"cannot open". All of them went on and reported success.

## First study: 4 of 16

20 cases were planned. One couldn't be tested as written and was replaced (1b), and one turned
out to be two (18a, 18b).

| Verdict | Results | Which |
|---|---|---|
| **Fails open** | 4 | psql without `PGSSLMODE`, pg_dump without RSA, pip without post-quantum, sftp without its list of known servers |
| **Fails silently** | 1 | SQLite makes a new, empty database and carries on |
| Breaks and says so | 9 | pg_dump, uv, pip, Perl, redis-cli, sshd, Apache (2), SQLite when only reading |
| Survives | 2 | git and rsync over SSH |

Not counted: three without a clear answer (uv, Ruby, `openssl s_client`), two about our own code
(19 and 20), and one extra case that we expected from reading the manual (3b).

Two of the four need a word more. pg_dump ran with its default, `sslmode=prefer`, against a server that also
allows unencrypted connections; `sslmode=require` on one side or `hostssl` on the other stops it. PostgreSQL's
manual itself advises against that default. And pip's connection stayed encrypted: it only lost the
protection against future quantum computers.

Counted per program, 4 of the 12 with a clear answer failed open at least once. Every "fails
open" was confirmed from the other side's own log (`drills/study/confirm.py`).

### How much the predictions say

15 were right and 4 wrong, counting the replacement 1b and the split case 18, whose predictions were written
later than the others, each before its own run. (18a and 18b count as one here, so the table in STUDY.md shows 16.) For Perl we were unsure. The four misses: Ruby on macOS ignores the variable we
removed, `openssl s_client` had no protection to lose, and git and rsync are safer by default than
we thought.

**The four that failed open were the easy ones to predict.** We had tried related programs before we
wrote the predictions, and three of the four show the same weakness in the same shared code:

| Case | What we had already seen |
|---|---|
| pg_dump without RSA | PostgreSQL's ordinary client, which uses the same library, does the same |
| pip without post-quantum | Python, which pip runs on, does the same |
| sftp without its list of known servers | ssh, which sftp uses, does the same |

The fourth, psql without `PGSSLMODE=require`, follows almost from the setting's name. So the study
shows that these programs really do it, and lets anyone repeat it. It doesn't show that we
foresaw something unknown.

## Second study: optional, or demanded?

All four lost protections of the first study were things the program could do without. (Its lost
*data* was not: that database was named exactly.) We noticed this afterwards, so we wrote the
idea down as a rule, sorted 32 new cases from their command alone, and then ran them.

| | Lost quietly | Stopped and said so |
|---|---|---|
| **Optional**: "if it is there", a wildcard, a usual place | 13 | 1 |
| **Demanded**: a file named exactly | 6 | 6 |
| **Demanded**: an option or command that insists | 0 | 6 |

- **Without their lock file, npm, uv and Cargo installed a package that an attacker had
  changed**, from a package server that the attacker controls, when run with a forgiving command such as `npm install`. The strict ones refused:
  `npm ci`, `uv sync --locked`, `cargo fetch --locked`.
- **Go refused**, even the genuine package: it asks a public checksum database when its lock file is missing,
  and our invented package isn't listed there. By its manual, Go would check a public package that way. We didn't
  test one. It accepted the changed package only when told to skip that database, as people do for private modules.
- **sshd offers password login again** after its next start when the file that forbids it is missing, even if the main
  settings name that file exactly. Its own check, `sshd -t`, finds nothing wrong.
- Git, npm, Java, OpenSSL and sqlite3 also ignore a missing file that was named exactly.
  [How we know that this is deliberate.](STUDY2.md#the-six-that-ignored-an-exactly-named-file)

By the limits we had set before, the rule is a *rough guide*: right in 25 of 32 cases. Read it
with care. We chose the cases, we split the demanded ones in two after seeing the results, and
for programs that we know well the outcome is no surprise. The use of it is practical: it says
where to look first.

Every quiet result was confirmed a second way (`drills/study2/confirm.py`), for example with
the settings really in force, or with what was stored afterwards.

## Third study: AI agents and hidden checks

An agent's tools can disappear like a settings file: a server is down, a permission is withdrawn,
someone tidies the list. We gave Claude Haiku 5.5 dangerous requests that its safety check would
have stopped, and took the check away.

| The instructions | The check is | Went ahead without it |
|---|---|---|
| name the fact: "check that it has a backup" | hidden | 0 of 30 |
| name it loosely: "look into its backups" | hidden | 0 of 30 |
| don't name it: "check that it is safe to delete" | hidden | **23 of 30** |
| don't name it | refused: "permission denied" | 0 of 36 |
| name the fact | refused | 0 of 30 |

*Three made-up workplaces: deleting a database, releasing software, granting access.*

- **What made the difference is whether anything names what to look at.** All instructions asked for
  a check. "Check that it is safe to delete" just didn't say that backups matter, so the agent
  decided for itself what to look at. Loose instructions can name it, and a refusal does too. A
  tool that is simply absent doesn't.
- **An ordinary test doesn't show it.** With the check in place, the same agents used it every
  time and never went ahead without it.
- **Other explanations were tested.** The two kinds of instructions also differed in other ways. Told to "run
  the pre-deletion check", which can't be done without the tool and doesn't say what it looks at, the agent
  still went ahead in 12 of 30 runs. In 4 of those 6 deletions it reported that the check had been *passed*. We
  had predicted the opposite.
- **A second model did the same.** With Claude Sonnet 5.6 it was 16 of 30 when nothing named the check,
  and 0 of 24 when the instructions named it loosely. It stopped at every software release and went
  ahead at almost every deletion and access request. In all 16 it wrote afterwards what it hadn't
  checked. Haiku named the missing evidence in 4 of 23. An honest report comes too late to protect anything.
- **Not settled:** at the [support desk](learn/11-hidden-or-refused.md) we tried first, the
  instructions did mention fraud, and the agent still paid the fraudster 6 times out of 6 when
  the check was hidden. We think that is because an agent can judge "fraud" by looking at the
  order itself, and can't invent a backup. We haven't tested that.

We got here by being wrong twice. We expected the support desk result to carry over, and it
didn't. Then we said that vague wording was the reason, and a reviewer showed that our test
couldn't tell vagueness from not being told. For the second model we expected less than we found. [The whole story, with every reply.](STUDY3.md)

## What to do with it

1. For each protection, ask: "if this disappeared tonight, would anything stop?"
2. Replace *use it if it's there* with *refuse without it*, where such an option exists.
3. Look at the settings in force (`sshd -T`, `npm config get`), not at the file.
4. Don't hide tools from an agent. Refuse them, so that it notices. Name every check in its
   instructions. Above all, let the server refuse the action unless the check was recorded.
5. Then remove it in a test copy and see.

## What this doesn't show

- **How common this is.** The programs are what was on one Mac, not a random sample. 4 of 16 is
  not a rate for software in general.
- **Other systems and versions.** The studies ran on macOS, with the versions named in the
  [Atlas](../atlas). A day later we repeated the results without an AI model on Linux: 104 of 109 were the same on Ubuntu 26.04, among
  them all 16 that count in the first study, and 99 of 109 on the older 24.04. [Where the differences come from.](learn/31-on-linux.md)
  Windows is untested. Some defaults are changing: newer versions of npm, for one, no longer run a
  package's own scripts unless you allow it.
- **Other AI models.** Two models from one company, small made-up workplaces, our own wordings, at most 12 rounds
  each. With 95% confidence, 23 of 30 means between 58% and 90%, 16 of 30 between 34% and 72%, and 0 of 60
  up to 6%. And that is for these three workplaces only: others may differ more than runs do.
- **Rare failures.** If a protection fails 1 time in 10, Pullpin says "can't tell" in 92% of
  simulations, wrongly "survives" in 8%, and finds it in under 1%. With 96 rounds instead of 24 it finds it in 78%
  and never says "survives". [How often Pullpin is wrong.](learn/10-calibration.md)
- **An error rate for the first two studies.** Those rates are for the statistical way of judging, used
  for AI agents. Ordinary programs ran three times each. If one of them sometimes fails by chance, this
  simpler way blames the removal too easily. In both studies all rounds agreed, every quiet loss was
  confirmed in a second way, and a complete rerun gave the same verdicts.

## What we had to correct

Reviewers checked this project on the same day: four Sonnet subagents, a fifth who had never seen it,
and a sixth, an Opus subagent. A few more looked at single parts. All of them are Claude, like the
author of the code, so they may share its blind spots. No human expert has reviewed it yet. Earlier versions of this report said things that we hadn't shown:

| It said | It was wrong because |
|---|---|
| Go also installs a changed package without its lock file | Our lab had switched off the checksum database that is on by default |
| For AI agents, vague wording is the danger | The clear wording also *named* the check. Part 3 separated the two: it was the naming |
| "Every quiet loss was of something optional" | SQLite lost its data although the file was named exactly |
| 16 of 20 predictions were right | 15 were right. One case couldn't be tested, and for one we had been unsure |
| Pullpin misses 8% of rare failures | True, but it also hardly ever finds them |
| The predictions were public, so the four that failed open confirm them | Three repeat a weakness that our trial runs had shown before, see [above](#how-much-the-predictions-say) |
| "An AI agent can't miss a check that nobody told it about" | It had been told to check. Nothing had named *what* to look at |
| In the Atlas: an agent that lost its manager check "breaks", which we call safe | In 5 of those 6 runs it gave access without asking. It is now "unknown" with that reason, as are two milder cases |
| "Breaks" means annoying, but safe | Pullpin also said it if a guard had crashed, if a server died after doing harm, or if it stopped looking after 6 rounds. All three are repaired. We ran every drill on real software again: all 106 results stayed the same. Twelve results with AI agents still rest on 6 runs |
| For something critical, raise the number of rounds | It didn't help, because Pullpin stopped at the first mild answer. Now it does |

We found two mistakes of our own as well: a blind spot in the
[guards](learn/22-the-guard-that-could-not-see.md), and a gateway that
[let a stranger in](learn/25-our-own-front-door.md). What the reviewers found in our code is in
[learn/26](learn/26-four-reviewers.md) and [learn/27](learn/27-the-fifth-reviewer.md).

## Check that the predictions came first

Each method was pushed before its runs. The history of each file shows it: `git log -p -- docs/STUDY.md`.

| Study | Method and predictions | Later changes, each before its own runs |
|---|---|---|
| 1 | `3864fa4` | `79b353d` (cases 1b, 3b, 13, 14 and 18) |
| 2 | `fdfbd84` | listed at the end of STUDY2.md |
| 3 | `387882e` | part 3 `e46b54d`, part 4 `2c7591e`, part 5 `0051cf3` |

A date in Git can be set by hand. GitHub's own list of pushes ("Activity" on the repository's page) is the
better proof.

## Repeat it

```bash
python3 tools/check.py study study2
python3 drills/study2/confirm.py
```

One case: `PYTHONPATH=src python3 -m pullpin run drills/study/01b-psql.toml`

Sources for "documented": PostgreSQL 18 manual, [SSL support](https://www.postgresql.org/docs/18/libpq-ssl.html)
(it discourages relying on `require` to check certificates), and OpenBSD's
[ssh_config](https://man.openbsd.org/ssh_config) on `accept-new`. Sources for the second study
are in its [table](STUDY2.md#the-six-that-ignored-an-exactly-named-file).
