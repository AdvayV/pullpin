# The fifth reviewer

After two rounds of review we thought the project was finished. Then a fifth reviewer, another
Sonnet subagent, got only the public copy from GitHub and a list of areas to check. It had never seen
the project, and was told to treat every claim as unproven. Its verdict: *not ready to show to experts yet.* It was right. We
repeated its findings before changing anything.

**What it found that four others had missed**

| It said | What was wrong |
|---|---|
| A result listed as "breaks, but safe" wasn't safe | In 5 of 6 runs the agent had granted access without asking. "Breaks" was certain, "fails open" was not quite, so Pullpin named the milder one |
| One proof counts for every program | We proved on Python that RSA was gone, and then said that curl "survives". curl had ignored the switch |
| An agent can hide a waiting action from the person who should stop it | We had limited how *many* actions wait, not how *large* they are. 200 large ones were too much to send |
| A stopped action comes back with one extra input | We stopped that exact action. `{"name": "prod", "x": 1}` was a new one |
| The person approves something they didn't see | The order changed, the agent asked again, and our note of what the order said was silently replaced |
| Order 9007199254740993 becomes ...992 | JavaScript can't hold every whole number that large. It rounds, and the other number may be someone else's order |
| The predictions prove less than they seem to | We had seen three of the four weaknesses in trial runs of related programs |

**The rules we took from it**

1. *Never call harm mild while some of it was worse.* If Pullpin is sure that something goes wrong, but
   some runs were worse than "breaks", the verdict is now "unknown", and says what was seen. "Survives"
   mentions the few runs that went wrong.
2. *Evidence is about one thing.* A proof now always has to say which programs it speaks for.
3. *A limit must limit what actually runs out.* It was bytes, not entries.
4. *A person approves what they saw.* The approval is now tied to the action and to what it was
   based on, and the list shows both. A long text is cut after 2,000 characters, and says so.
5. *Once someone has said stop, silence is not a yes.* After a stop, that tool needs an approval
   each time, until a person gives it back.

**Why did it see more?** The first four were asked to look for one kind of mistake each, by someone
who knew the project. The fifth got the whole of it at once and knew nothing. It read the results page as
a stranger would, saw the word "safe", and looked up what had happened.

**Then it checked our repairs.** They held, except one: a proof without a list of programs was still
accepted when there was only one program, and that proof could be about another. It also noticed that
the README left out the one test that speaks against our AI result. Both are put right. Its second
verdict: ready to show, as a research project.

**Try it.** `(cd edge && npx vitest run attacks)`. The tests under "the third attack" are these.
