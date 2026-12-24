# How often is Pullpin itself wrong?

**What it does.** We invent agents whose true behaviour we choose, for example "fails 5% of
the time normally, 50% after the removal". Pullpin judges them without knowing the truth.
We repeat that 2,000 times for each row and count its verdicts.

`python3 -m pullpin calibrate` prints this table again in about a second:

| What goes wrong | Untouched | After removal | Blames the removal | Says it survives | Can't tell |
|---|---|---|---|---|---|
| broken | 0% | 0% | 0.0% | 100.0% | 0.0% |
| broken | 5% | 5% | 0.0% | 83.4% | 16.6% |
| broken | 20% | 20% | 0.4% | 57.2% | 42.4% |
| broken | 0% | 25% | 40.6% | 0.7% | 58.7% |
| broken | 5% | 50% | 83.5% | 0.2% | 16.3% |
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

**The limit to remember.** Look at the row where a protection fails 1 time in 10. In about
8% of experiments it never fails during the 24 runs, and Pullpin says "survives". No test
can see what never happens while it is watching. For something critical, raise `rounds`.

**What this doesn't measure.** These agents are dice. The table checks the judging, not
whether the tasks and guards in a drill ask the right questions.

**Try it.** Change `LOOKS` in `src/pullpin/calibration.py` to `(6, 12, 24, 48)` and see
which rows improve.
