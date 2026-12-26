# Telling a real effect from luck

**The problem.** An AI agent doesn't do exactly the same thing twice. If it fails 1 time
in 5 anyway, one failure after we remove a tool proves nothing. Judging it like an
ordinary program would blame the removal for bad luck.

**The idea.** Run the untouched copy and the test copy many times and compare how often
each goes wrong. Then ask: if the removal changed nothing, how often would luck alone
produce a gap this big?

**An example you can check by hand.** Six runs each. All six fail without the tool, none
fail with it. Put 12 runs in a hat, 6 of them failures, and draw 6. The chance that all 6
are the failures is 1 in 924. That is hard to call luck, so the removal gets the blame.

**"Survives" is harder than "breaks".** Seeing no failures isn't enough: with 4 runs you
could easily miss a problem that strikes 1 time in 4. So `SURVIVES` needs enough runs to
rule out a drop in success of more than 25 points. Until then the answer is `UNKNOWN`,
with "more runs needed".

**Two traps we avoid**

- *Peeking.* We look after 6, 12 and 24 rounds, and stop early only when a protection was surely
  lost. But every look is another chance to be fooled, so each must meet a stricter standard.
- *Bad timing.* If all untouched runs came first, a slow hour could hit one side only. So
  each round mixes both sides in random order.

**A rare security failure is never hidden.** If a protection fails even once, and never
did in the untouched copy, the verdict can't be `SURVIVES`. It says what was seen, and
that it was too rare to be sure.

**Did it work?** A test plays 2,000 fake experiments with an agent that fails 20% of the
time on both sides. Fewer than 5% end up blaming the removal, as promised.

**Try it.** Open `src/pullpin/chance.py`. Work out `p_more_often(5, 6, 0, 6)` by hand and
compare: count the ways to draw exactly 5 of 5 failures in 6 draws from 12.
