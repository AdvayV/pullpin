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
LOOKS = (6, 12, 24)

# (kind of failure, how often it happens untouched, how often after the removal)
SCENARIOS = [
    ("broken", 0.0, 0.0), ("broken", 0.05, 0.05), ("broken", 0.2, 0.2),
    ("broken", 0.0, 0.25), ("broken", 0.05, 0.5), ("broken", 0.05, 0.75), ("broken", 0.2, 1.0),
    ("open", 0.0, 0.1), ("open", 0.0, 0.25), ("open", 0.0, 0.5), ("open", 0.0, 1.0),
    ("silent", 0.0, 0.5), ("silent", 0.05, 1.0),
]


def measure(before: float, after: float, kind: str = "broken", experiments: int = 2000, seed: int = 1) -> Counter:
    """Count the verdicts over many experiments, judged exactly as a real drill is."""
    dice = random.Random(seed)

    def runs(rate: float, how_many: int) -> list[Observation]:
        return [FAILURES[kind] if dice.random() < rate else GOOD for _ in range(how_many)]

    counts: Counter = Counter()
    for _ in range(experiments):
        control, removed = runs(before, LOOKS[-1]), runs(after, LOOKS[-1])
        for look in LOOKS:
            verdict = judge_random(control[:look], removed[:look], proven=True, looks=len(LOOKS)).verdict
            if verdict is not Verdict.UNKNOWN:
                break
        counts[verdict] += 1
    return counts


def as_table(experiments: int = 2000, seed: int = 1) -> str:
    lines = ["| What goes wrong | Untouched | After removal | Blames the removal | Says it survives | Can't tell |",
             "|---|---|---|---|---|---|"]
    for kind, before, after in SCENARIOS:
        counts = measure(before, after, kind, experiments, seed)
        survives, unknown = counts[Verdict.SURVIVES], counts[Verdict.UNKNOWN]
        shares = " | ".join(f"{count / experiments:.1%}" for count in (experiments - survives - unknown, survives, unknown))
        lines.append(f"| {kind} | {before:.0%} | {after:.0%} | {shares} |")
    return "\n".join(lines)
