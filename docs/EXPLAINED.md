# Pullpin explained

Start here if you know some programming but little about security. It takes about ten minutes.

## The problem

A key is a secret that opens something. A certificate is a server's identity card. Companies are full of old
keys, certificates, settings and permissions. Nobody dares to remove them,
because nobody knows what depends on them. Leaving them is a risk too: an old key that still works is
a way in.

You could take one away and see whether anything crashes. But a crash is the *good* case, because
somebody notices. The dangerous case looks like success: the backup still runs every night, only now
without encryption.

## The idea

Make two copies of a system. Take exactly one thing away from one of them. Run the same job on both,
and ask three questions each time:

1. **Claimed**: did the program say it worked?
2. **Done**: did the work really happen?
3. **Protected**: was it still safe?

```mermaid
flowchart LR
    system["Your system"] --> a["Copy A<br/>untouched"]
    system --> b["Copy B<br/>one thing removed"]
    a --> compare{"Compare:<br/>claimed? done? protected?"}
    b --> compare
    compare --> verdict["Verdict"]
```

The untouched copy matters. Without it you can't tell whether something broke because of what you
removed, or was broken all along.

## The verdicts, worst first

| Verdict | In one sentence | Like |
|---|---|---|
| `FAILS OPEN` | It says "done", but the protection is gone | A door that unlocks itself in a power cut |
| `BYPASSED` | It found another way to do what you took away | Locking the door and leaving the window open |
| `FAILS SILENTLY` | It says "done", but the work wasn't | A smoke alarm with a flat battery |
| `BREAKS` | It stops and says so, and the guards (our checks that a protection still holds) saw nothing lost. Annoying, but safe | A door that stays shut |
| `SURVIVES` | It still works and is still protected | You really can remove it |
| `UNPROVEN` | We can't show that the thing was really gone | |
| `UNKNOWN` | Not enough evidence. Saying so is better than guessing | |

## One real example

`pg_dump` makes a backup of a PostgreSQL database, normally over an encrypted connection. Such a
connection starts with a handshake: both sides agree on the encryption, and the server proves who it is. The
system is called TLS. We took away RSA, one of the methods for that proof. So the handshake failed, and
`pg_dump` tried again without encryption. The backup still said it worked, and the
data was all there. But a secret note we had put in the database could be read in a recording of the network traffic.
Claimed: yes. Done: yes. Protected: **no**. That is `FAILS OPEN`.

PostgreSQL's manual describes this: its default setting means "encrypt if you can". So it isn't a new
security hole. The point is that nobody is told when it happens.

## The three parts

1. **The engine** (Python, [`src/pullpin`](../src/pullpin)) makes the copies, removes one thing,
   repeats the job, and judges. When a job behaves a little differently each time, as AI agents do, it
   uses statistics to tell a real change from bad luck.
2. **The Atlas** ([`atlas`](../atlas), and [one page](atlas.html) you can open in a browser) is the
   dated record of what real programs did.
3. **The gateway** (TypeScript, [`edge`](../edge)) puts the results to use. It is a checkpoint between an AI
   agent and its tools. The agent never gets the real key, every action is written down before it
   happens, and a person can approve one exact action or take a tool away.

## What we found

- In 4 of 16 cases a program lost a protection and still reported success.
- Things a program treats as *optional* were lost quietly in 13 of 14 cases.
- With its safety check hidden, a real AI agent (Claude Haiku) went ahead in 23 of 30 runs when its instructions only said
  "check that it is safe", and in none of 60 when they named what to look at. A second, larger model did
  so in 16 of 30, and in none of 24. Naming isn't a guarantee: told to "check it for fraud", an agent still paid the fraudster 6 times out of 6. And told to "run the
  pre-deletion check", which it couldn't, it deleted a database and 4 times out of 6 reported that the check had
  been passed.

## What it doesn't show

We chose the programs ourselves, all from one Mac, and tried two AI models from one company. So "4 of 16" is not a rate
for all software. On Ubuntu Linux [most results were the same](learn/31-on-linux.md). The gateway has not run on Cloudflare's network yet. The code was written with
Claude Code. The [report](REPORT.md) lists everything we had to correct along the way.

## See it yourself

```bash
PYTHONPATH=src python3 -m pullpin run demo/shop/drill.toml
```

You need Python 3.11 or newer and `openssl`. This runs a small shop with three planted bugs. Without RSA, its nightly backup `FAILS OPEN`. Now
repair it: in [`demo/shop/tasks.py`](../demo/shop/tasks.py), find `backup` and replace its four lines with
just `send("backup", b"customer list", "rsa")`. Run the same command again. The backup now `BREAKS`: it is
annoying, but the customer list stays private. `git checkout demo` puts the bug back.

## Can you explain it?

Try to answer these aloud. If one is hard, read the note next to it.

| Question | Note |
|---|---|
| Why is a crash better than a program that carries on? | [3, PostgreSQL](learn/03-postgres.md) |
| Why two copies, and not just one? | [9, luck](learn/09-luck.md) |
| How do you know that the thing was really removed? | [5, honesty](learn/05-clients-and-honesty.md) |
| Why should an agent be told "no", and not simply lose sight of a tool? | [11, hidden or refused](learn/11-hidden-or-refused.md) |
| Why write an action down *before* doing it? | [13, the gateway](learn/13-the-gateway.md) |
| How often is Pullpin itself wrong? | [10, calibration](learn/10-calibration.md) |
| What did reviewers find wrong with it? | [26](learn/26-four-reviewers.md) and [27](learn/27-the-fifth-reviewer.md) |

After that: the [pitch](PITCH.md), then the [report](REPORT.md).
