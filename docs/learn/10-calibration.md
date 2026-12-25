# How often is Pullpin itself wrong?

**What it does.** We invent agents whose true behaviour we choose, for example "fails 5% of
the time normally, 50% after the removal". Pullpin judges them without knowing the truth.
We repeat that 2,000 times for each row and count its verdicts.

`python3 -m pullpin calibrate` prints this table again in about a second:

| What goes wrong | Untouched | After removal | Blames the removal | Says it survives | Can't tell |
|---|---|---|---|---|---|
| broken | 0% | 0% | 0.0% | 100.0% | 0.0% |
| broken | 5% | 5% | 0.0% | 83.2% | 16.9% |
| broken | 20% | 20% | 0.4% | 52.2% | 47.4% |
| broken | 0% | 25% | 40.6% | 0.7% | 58.7% |
| broken | 5% | 50% | 83.1% | 0.0% | 16.9% |
| broken | 5% | 75% | 99.9% | 0.0% | 0.1% |
| broken | 20% | 100% | 100.0% | 0.0% | 0.0% |
| open | 0% | 10% | 0.6% | 7.6% | 91.8% |
| open | 0% | 25% | 40.6% | 0.1% | 59.2% |
| open | 0% | 50% | 98.8% | 0.0% | 1.2% |
| open | 0% | 100% | 100.0% | 0.0% | 0.0% |
| silent | 0% | 50% | 98.8% | 0.0% | 1.2% |
| silent | 5% | 100% | 100.0% | 0.0% | 0.0% |

**How to read it**

- *Rows where nothing changed* (the first three): blaming the removal would be a false
  alarm. It happens in fewer than 1 experiment in 100.
- *Rows with a big change*: from 5% to 75% failures, the removal is blamed almost every
  time.
- *Rows in between*: "can't tell" is the honest answer, and it is common. 24 runs are not
  enough to measure a change from 0% to 25%.

**What is easily missed.** A protection that fails only 1 time in 10. With 24 rounds Pullpin hardly
ever finds it, and in about 8% of experiments it doesn't show at all. No test can see what never
happens while it is watching. For something critical, set `rounds = 96`:

| What is easily missed | Rounds | Finds it | Says only "breaks" or "survives" | Can't tell |
|---|---|---|---|---|
| it stops, but 1 run in 10 loses a protection | 24 | 0.8% | 8.8% | 90.4% |
| it stops, but 1 run in 10 loses a protection | 96 | 76.6% | 0.0% | 23.4% |
| it works, but 1 run in 10 loses a protection | 24 | 0.6% | 7.6% | 91.8% |
| it works, but 1 run in 10 loses a protection | 96 | 77.8% | 0.0% | 22.2% |

This only works because Pullpin doesn't stop early at a mild answer. It used to: as soon as "breaks"
was certain, after 6 rounds, it stopped. A sixth reviewer showed that this hid a protection lost in 1 run
of 10 more than half the time, and that more rounds didn't help. Now it stops early only when a
protection was surely lost. Twelve AI results in the Atlas are from before that change. They say `BREAKS` and
rest on 6 runs each.

**These rates are for `random = true` only.** An ordinary drill repeats everything three times and
expects the same each time. One bad run is enough for a verdict, so if a system does
fail by chance, the removal gets the blame: in about 3% of drills if 1 run in 100 fails anyway, and in
12% if it is 5 in 100. The studies of ordinary software used this simpler way. There, all rounds agreed in every case, and each
quiet loss was confirmed in a second way.

**What this doesn't measure.** These agents are dice. The table checks the judging, not
whether the tasks and guards in a drill ask the right questions.

**Try it.** Change `ROUNDS` in `src/pullpin/calibration.py` to 48 and see which rows improve.
