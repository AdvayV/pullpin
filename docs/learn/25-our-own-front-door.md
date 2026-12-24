# Our own front door was open

After three studies of what goes quietly wrong in other software, we read our own code again
with the same questions. This is what we found on 25 December 2026. All of it is fixed.

**The worst one.** The gateway knows its agents by the fingerprint of their key. It compared
the fingerprint of the key it was given with the one in its settings. If an agent's entry had
*no* fingerprint, for example because of a typing mistake, and a stranger sent *no* key, it
compared nothing with nothing. They were equal, and the stranger was in.

That is exactly [study case 19](../STUDY.md), the small Node server we had used as a bad
example. We wrote the example and made the same mistake a few files away.

**The others**

| What was wrong | What could happen |
|---|---|
| The gateway ignored misspelled settings | `"aproval"` instead of `"approval"`: no approval needed, and no warning |
| A rule for `refund` didn't cover `Refund` | A way around the rule, if the tool server treats both the same |
| Before a refund, the gateway looks up the order again. If that failed twice with the same error, it saw "no change" | An approved action went ahead without a real check |
| `pullpin growth` didn't report a server that now uses another key | More access than the reviewer saw |
| Pullpin accepted the removal of a variable that was never set | Nothing changes, so the verdict is "survives": a false "all clear" |

There were also two plain bugs: an action with a delay needed approving twice, and checking a
receipt for zero records crashed.

**What they have in common.** Almost all are the pattern from the
[second study](../STUDY2.md): something was *optional* that should have been *demanded*. The
fix is the same each time. Settings, drill files and rules are now refused if anything in
them is unknown or missing.

**Why the tests didn't find it.** They checked what happens with correct settings and wrong
keys. Nobody had asked: what if the setting itself is missing? That question is what this
whole project is about.

**What to take from it.** Point your method at your own work first. And say what you found:
a security tool that never reports a mistake of its own hasn't looked.

**Try it.** In `edge/src/config.ts`, take out `hash !== null &&`, then run
`(cd edge && npx vitest run config)`.
