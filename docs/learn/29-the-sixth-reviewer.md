# The sixth reviewer

Five Sonnet subagents had reviewed the whole project, and others single parts. The sixth reviewer was a larger model, Claude Opus. It
got a clean copy, a list of areas, and no word about the earlier reviews. Its verdict: *ready after small
fixes*. Then it listed eight, and the first ones weren't small. We repeated each before changing anything.

**An approval for 10 that paid 900**

Text on the web travels as bytes, and a short label says how to read them: `charset=utf-8`. The
gateway read every message as UTF-8, judged it, and passed it on. It also passed on the agent's label. So the
agent could write a harmless note, `+ACIALAAi...`, and add the label `charset=utf-7`. In that old way of
writing, the note ends early and a second amount begins. The person approved a refund of 10. A server that
obeyed the label read 900.

The lesson is the same as with [the front door](25-our-own-front-door.md): the gateway promised that it
and the server read the same text, and one small thing from the agent went along unjudged. Now the gateway
writes the label itself.

**"Breaks" was too easy to say**

"Breaks" means that the program stopped and said so, and we call that safe. Pullpin also said it when:

| | What could have happened | Now |
|---|---|---|
| A guard crashed | A protection was lost, and nobody saw it | "Unknown" |
| A server died while starting | It had already written customers in plain text | The guards look anyway |
| "Breaks" was certain after 6 runs | 1 run in 10 lost a protection, a little later | It goes on to the last round |

**A repair that wasn't enough.** Our first version was kind to one case: if a server had died, a guard
that crashed didn't count, "because it had nobody to ask". Opus checked again and broke it: its server had
written customers in plain text before it died, and its guard crashed on them. So a crash never counts as
good news now. A guard that really found nothing has to say so, with an exit code of its own (76).

Then we ran every drill on real software again: 106 results. Ten of them changed to "unknown", all for
that reason: five programs had failed before anything crossed the wire, and five servers had refused
to start, so nobody could be asked. Their guards now say it, and all 106 verdicts are the same as published. (We ran them once more after the last round below, with the same result.)

**The other findings**

| It said | Now |
|---|---|
| "For something critical, raise the rounds" doesn't help | It does: with 96 rounds a protection that fails 1 time in 10 is found in 78% of simulations, and never called safe |
| The error rate only covers AI agents | [Said so](10-calibration.md) wherever we quote it |
| "At most 50" allows -900, and `Amount` next to `amount` | Both refused |
| Invisible characters can mislead the person who approves | Written out, such as `\u202e`, with a warning |
| An upload that breaks off may still arrive after we say "removed" | The script looks several times more, and then says that you should look again later |
| If a drill's own preparation copies a secret, "survives" means nothing | [A warning](../WRITE_A_DRILL.md) |

**A last round, three at once.** Opus attacked the repairs of the engine, a Sonnet subagent those of the
gateway, and another counted every number in the documents again from the raw data. The numbers held. No
action got past an approval or a limit. They found the repair that wasn't enough, five smaller things in the
gateway, and sentences that promised more than we had shown.

**And then six at once.** Six Opus subagents each got one question: the engine, the gateway, the first run on
Cloudflare, the drills, the AI study, and "would you hire this person?". What they found, all repaired:

| Subject | It said |
|---|---|
| Engine | Four more ways to a verdict milder than the truth, for example a helper that kept talking after the program had ended, so that a silent failure looked like a time-out |
| Gateway | An approval could be kept alive by asking again and again, and a stop left older approvals valid |
| Cloudflare | The upload tool notices that an AI agent runs it, and then registers a public name for the account *without asking* |
| Drills | Go refused our changed package only because it had never heard of it. It refused the genuine one too |
| AI study | "It was the naming" wasn't shown: the wordings differed in two more ways. [So we tested them](../STUDY3.md) |
| Hiring | Ready to explain. "All predictions were public first" wasn't quite true for two changed cases |

**What it attacked without success:** 30 requests at once against one approval, a budget and a delay; the
statistics, which it calculated again by itself; and every number about the AI agents, from the raw replies.

**The rule we took from it.** A mild answer needs as much evidence as a harsh one. "It broke, so it is safe"
is a claim too, and someone has to have looked.

**Try it.** In `demo/shop/drill.toml`, let the backup's guard crash: replace its command with
`["{python}", "-c", "1/0"]`, and run the drill. No verdict about the backup is left.
