# Getting ready for the real network

**The problem.** The gateway has only run in Cloudflare's simulator, never on its network. A simulator is
friendly: nothing is slow, nobody else is connected, and nothing stands between the two programs. On
the real network, Cloudflare looks at every request before our program does.

**What we found before going online.** Reading Cloudflare's documentation turned up two mistakes that the
simulator could never show:

| What | Why it matters |
|---|---|
| Our two programs didn't properly say who they are | Every web request can carry a name, the `User-Agent`. The gateway sent none, and our Python connector sent Python's standard one, which [Cloudflare turns away](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/). Both now give a name |
| Calls to a server in the same Cloudflare account | They fail, or go around that server's protections, unless [one setting](https://developers.cloudflare.com/workers/configuration/compatibility-flags/) is on. It is on now |

**The test.** `node online/try.mjs` in `edge/` starts two programs: the gateway, and a set of pretend
tools that only write down what reaches them. Then it makes 17 checks over a real connection. For
example: 20 requests at the same moment can't use one approval twice, and everything the tools saw is
in the gateway's records.

**What goes up must come down.** The same test can run on Cloudflare. A forgotten test program is
exactly the kind of leftover this project is about, so:

1. Each try uses new names and new keys, and touches nothing else in the account.
2. It first asks Cloudflare about a name that can't exist. If the answer isn't "no such program", the
   script couldn't tell later whether something is gone, so it uploads nothing.
3. Both programs are removed afterwards, also after an error, Ctrl-C or a closed window.
4. The script doesn't believe the removal command. It asks whether each program is gone, and otherwise
   says `STILL ONLINE`, or `MAY STILL BE ONLINE` if it couldn't find out.

**What a reviewer found in the first version.** A Sonnet subagent that hadn't seen the project before
said "not safe to run yet". It was right:

| It said | What was wrong |
|---|---|
| Ctrl-C at a bad moment leaves both programs online, without a word | We had only tried Ctrl-C while the checks were running, not during an upload or a removal |
| 14 kinds of damage to the gateway go unnoticed | For example, nothing tried to open the approval list without a key. Each one now has a check |
| One error can hide another | If an upload failed and the clean-up did too, only the second one was shown |
| An upload tool that hangs blocks everything, even Ctrl-C | Our time limit asked it politely to stop, and then waited for it. This came up in the second round |

**A test that fails by chance.** After the repairs the test failed once although nothing was wrong. We
ran it 24 times: 5 failures. It depended on the random key. If that began with a digit, the gateway
removed it by another rule than the check expected. The gateway was right, and the key never got out. A test like that is
worse than it looks: when we planted mistakes, it might have "caught" some of them by accident. So we
repaired it, ran it 60 times without a failure, and planted all the mistakes again.

**Not done yet.** Nothing has run on Cloudflare's network. Until it has, say "built as a Cloudflare
Worker and tested in Cloudflare's simulator". One thing to watch there: the free plan allows a request
10 milliseconds of computing time, and reading a very long list of records may need more.

**Try it.** `cd edge && npm install && node online/try.mjs`, about five seconds. Then
`node online/try.mjs cloudflare`, which only tells you what would go online, and stops.
