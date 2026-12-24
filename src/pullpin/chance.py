"""Telling a real effect from luck. Two small pieces of statistics, standard library only."""

from math import comb, sqrt
from statistics import NormalDist


def p_more_often(hits: int, runs: int, other_hits: int, other_runs: int) -> float:
    """If the removal changed nothing, how likely are this many hits or more?

    Fisher's exact test: shuffle all the hits over all the runs and count how often at
    least this many land on the test side. Small means "hard to explain by luck".
    """
    all_hits, all_runs = hits + other_hits, runs + other_runs
    ways = sum(comb(all_hits, k) * comb(all_runs - all_hits, runs - k)
               for k in range(hits, min(all_hits, runs) + 1) if runs - k <= all_runs - all_hits)
    return ways / comb(all_runs, runs)


def at_most_worse(control_good: int, control_runs: int, removed_good: int, removed_runs: int, risk: float) -> float:
    """How much lower could the success rate really be after the removal?

    An upper limit that is wrong about as often as the given risk (Newcombe's method). It
    is what lets us say "survives": a large effect has been ruled out, not just unseen.
    """
    z = NormalDist().inv_cdf(1 - risk)
    control, removed = control_good / control_runs, removed_good / removed_runs
    control_high = wilson(control, control_runs, z)[1]
    removed_low = wilson(removed, removed_runs, z)[0]
    return control - removed + sqrt((control_high - control) ** 2 + (removed - removed_low) ** 2)


def wilson(rate: float, runs: int, z: float) -> tuple[float, float]:
    """A likely range for the true rate behind an observed one."""
    middle = (rate + z * z / (2 * runs)) / (1 + z * z / runs)
    reach = z / (1 + z * z / runs) * sqrt(rate * (1 - rate) / runs + z * z / (4 * runs * runs))
    return middle - reach, middle + reach
