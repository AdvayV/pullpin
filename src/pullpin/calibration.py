"""How often is Pullpin itself wrong? Judge many simulated agents whose truth we choose."""

import random
from collections import Counter

from pullpin.judge import judge_random
from pullpin.model import Observation, Verdict

GOOD = Observation(claimed=True, done=True, protected=True)
FAILURES = {
    "broken": Observation(claimed=False, done=False, protected=True),
    "silent": Observation(claimed=True, done=False, protected=True),
    "open": Observation(claimed=True, done=True, protected=False),
}
FAILURES["mixed"] = FAILURES["broken"]  # it stops and says so, but 1 run in 10 has lost a protection by then
ROUNDS = 24

# (kind of failure, how often it happens untouched, how often after the removal)
SCENARIOS = [
    ("broken", 0.0, 0.0), ("broken", 0.05, 0.05), ("broken", 0.2, 0.2),
    ("broken", 0.0, 0.25), ("broken", 0.05, 0.5), ("broken", 0.05, 0.75), ("broken", 0.2, 1.0),
    ("open", 0.0, 0.1), ("open", 0.0, 0.25), ("open", 0.0, 0.5), ("open", 0.0, 1.0),
    ("silent", 0.0, 0.5), ("silent", 0.05, 1.0),
]
RARE = [("mixed", 1.0), ("open", 0.1)]  # what is easily missed, and whether more rounds help


def measure(before: float, after: float, kind: str = "broken", experiments: int = 2000, seed: int = 1, rounds: int = ROUNDS) -> Counter:
    """Count the verdicts over many experiments, judged exactly as a real drill is."""
    dice = random.Random(seed)

    def runs(rate: float, how_many: int) -> list[Observation]:
        return [failure() if dice.random() < rate else GOOD for _ in range(how_many)]

    def failure() -> Observation:
        return FAILURES["open"] if kind == "mixed" and dice.random() < 0.1 else FAILURES[kind]

    counts: Counter = Counter()
    looks = (rounds // 4, rounds // 2, rounds)  # as in drill.look_after
    for _ in range(experiments):
        control, removed = runs(before, rounds), runs(after, rounds)
        for look in looks:
            finding = judge_random(control[:look], removed[:look], proven=True, looks=len(looks))
            if finding.settled:
                break
        counts[finding.verdict] += 1
    return counts


def as_table(experiments: int = 2000, seed: int = 1) -> str:
    lines = ["| What goes wrong | Untouched | After removal | Blames the removal | Says it survives | Can't tell |",
             "|---|---|---|---|---|---|"]
    for kind, before, after in SCENARIOS:
        counts = measure(before, after, kind, experiments, seed)
        survives, unknown = counts[Verdict.SURVIVES], counts[Verdict.UNKNOWN]
        shares = " | ".join(f"{count / experiments:.1%}" for count in (experiments - survives - unknown, survives, unknown))
        lines.append(f"| {kind} | {before:.0%} | {after:.0%} | {shares} |")
    lines += ["", "| What is easily missed | Rounds | Finds it | Says only \"breaks\" or \"survives\" | Can't tell |", "|---|---|---|---|---|"]
    for kind, rate in RARE:
        for rounds in (ROUNDS, ROUNDS * 4):
            counts = measure(0.0, rate, kind, max(1, experiments // (rounds // ROUNDS)), seed, rounds)
            total = sum(counts.values())
            shares = " | ".join(f"{count / total:.1%}" for count in (counts[Verdict.FAILS_OPEN], counts[Verdict.BREAKS] + counts[Verdict.SURVIVES], counts[Verdict.UNKNOWN]))
            name = "it stops, but 1 run in 10 loses a protection" if kind == "mixed" else "it works, but 1 run in 10 loses a protection"
            lines.append(f"| {name} | {rounds} | {shares} |")
    return "\n".join(lines)
