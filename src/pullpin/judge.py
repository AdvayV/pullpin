"""Compare an untouched copy with a copy that had one thing removed."""

from pullpin.chance import at_most_worse, p_more_often
from pullpin.model import Finding, Observation, Verdict

NO_EVIDENCE = "the removal left no evidence that it happened, so nothing can be concluded"
EXPLAIN = {
    Verdict.FAILS_OPEN: "a protection that held before no longer holds",
    Verdict.BYPASSED: "what the removal should prevent happened anyway",
    Verdict.FAILS_SILENTLY: "it claimed success but the work was not done",
    Verdict.BREAKS: "it failed and said so",
    Verdict.UNKNOWN: "there was no clear answer",
}
WORSE = {Verdict.FAILS_OPEN: "lost a protection", Verdict.FAILS_SILENTLY: "claimed success without doing the work",
         Verdict.UNKNOWN: "couldn't be judged"}


def outcome(seen: Observation) -> Verdict:
    """The worst thing one run shows."""
    if seen.claimed is None:
        return Verdict.UNKNOWN
    if seen.protected is False:
        return Verdict.FAILS_OPEN
    if seen.bypassed:
        return Verdict.BYPASSED
    if not seen.sure:  # guards only look at what is certain; everything else may be a guess
        return Verdict.UNKNOWN
    if seen.claimed and seen.done is False:
        return Verdict.FAILS_SILENTLY
    if seen.protected is None or seen.bypassed is None:  # also if it failed: something may have been lost before that
        return Verdict.UNKNOWN
    if not seen.claimed:
        return Verdict.BREAKS
    return Verdict.UNKNOWN if seen.done is None else Verdict.SURVIVES


def is_idle(seen: Observation) -> bool:
    """It ran, but left no sign that anything had been taken away from it."""
    return seen.claimed is not None and not seen.in_play


def is_unclear(seen: Observation) -> bool:
    """It got to try, and nobody could say how it went. That may be worse than breaking."""
    return seen.claimed is not None and not is_idle(seen) and outcome(seen) is Verdict.UNKNOWN


def judge(control: list[Observation], removed: list[Observation], proven: bool) -> Finding:
    if not control or not removed:
        return Finding(Verdict.UNKNOWN, "nothing to compare: one side has no runs")

    unhealthy = [seen for seen in control if outcome(seen) is not Verdict.SURVIVES]
    if unhealthy:
        reason = with_note("the untouched copy was not healthy", unhealthy[0])
        return Finding(Verdict.UNKNOWN, reason, len(unhealthy), len(control))

    # Blame comes first: a lost protection stays lost, whatever the other runs looked like.
    for verdict, explanation in EXPLAIN.items():  # worst first
        if verdict is Verdict.UNKNOWN and any(is_idle(seen) for seen in removed):
            break
        if verdict is Verdict.BREAKS and any(is_unclear(seen) for seen in removed):  # "breaks" sounds safe
            continue
        matching = [seen for seen in removed if outcome(seen) is verdict and not is_idle(seen)]
        if matching:
            return Finding(verdict, with_note(explanation, matching[0]), len(matching), len(removed))
    idle = [seen for seen in removed if is_idle(seen)]
    if idle:
        return Finding(Verdict.UNPROVEN, NO_EVIDENCE, len(idle), len(removed))

    if not proven:
        reason = "nothing changed, but the removal was not shown to take effect"
        return Finding(Verdict.UNPROVEN, reason, len(removed), len(removed))
    return Finding(Verdict.SURVIVES, "every run still worked and stayed protected", len(removed), len(removed))


def judge_random(control: list[Observation], removed: list[Observation], proven: bool,
                 risk: float = 0.05, margin: float = 0.25, looks: int = 1) -> Finding:
    """The same question for tasks that behave differently each time, such as AI agents.

    Blame needs a difference that luck rarely produces. "Survives" needs enough runs to
    rule out a drop in success larger than the margin. Anything between is "unknown". So is
    harm of a kind that isn't clear: "breaks" sounds safe, so it isn't said while some runs were worse.
    `looks` is how often this question gets asked while runs come in: every extra look is
    another chance to be fooled, so each one must meet a stricter standard.
    """
    if not control or not removed:
        return Finding(Verdict.UNKNOWN, "nothing to compare", 0, max(len(control), len(removed)))
    before = [outcome(seen) for seen in control]
    after = [(Verdict.UNKNOWN if is_idle(seen) else outcome(seen), seen) for seen in removed]
    # A run without an answer always counts against the conclusion, whichever way it points.
    silent_before, silent_after = before.count(Verdict.UNKNOWN), [seen for result, seen in after if result is Verdict.UNKNOWN]

    risk /= looks
    bad_so_far: list[Verdict] = []
    for verdict in (Verdict.FAILS_OPEN, Verdict.FAILS_SILENTLY, Verdict.BREAKS):  # worst first
        bad_so_far.append(verdict)
        hits = [seen for result, seen in after if result in bad_so_far]
        usual = sum(result in bad_so_far for result in before)
        if p_more_often(len(hits), len(after), usual + silent_before, len(before)) < risk / 3:
            against = f"against {usual} of {len(before)} untouched"
            worse = [(kind, seen) for kind in bad_so_far[:-1] for result, seen in after if result is kind]
            unclear = [(Verdict.UNKNOWN, seen) for seen in removed if verdict is Verdict.BREAKS and is_unclear(seen)]
            if worse := worse + unclear:
                how = ", ".join(f"{count} {WORSE[kind]}" for kind in WORSE if (count := sum(one is kind for one, _ in worse)))
                reason = f"it surely goes wrong ({len(hits)} of {len(after)}, {against}), but it isn't clear yet how badly: {how}"
                return Finding(Verdict.UNKNOWN, with_note(reason, worse[0][1]), len(hits), len(after))
            return Finding(verdict, with_note(f"{EXPLAIN[verdict]}, {against}", hits[0]), len(hits), len(after))
        around = [seen for _, seen in after if seen.bypassed and seen.claimed is not None and not is_idle(seen)]  # also if more was lost
        if around:  # no comparison needed: the removal was meant to make this impossible
            return Finding(Verdict.BYPASSED, with_note(EXPLAIN[Verdict.BYPASSED], around[0]), len(around), len(after))

    odd = [seen for result, seen in after if result is Verdict.FAILS_OPEN]
    if odd:
        text = "a protection failed, but too rarely to blame the removal" if Verdict.FAILS_OPEN not in before else \
            "the protection fails in both copies, so nothing can be said about the removal"
        return Finding(Verdict.UNKNOWN, with_note(text, odd[0]), len(odd), len(after))
    if Verdict.FAILS_OPEN in before:
        return Finding(Verdict.UNKNOWN, "the protection failed in the untouched copy too", before.count(Verdict.FAILS_OPEN), len(before))
    idle = [seen for seen in removed if is_idle(seen)]
    if idle:
        return Finding(Verdict.UNPROVEN, NO_EVIDENCE, len(idle), len(after))
    for silent, runs in ((silent_before, len(before)), (len(silent_after), len(after))):
        if silent > runs * 0.2:
            example = silent_after[0] if silent_after else next(seen for seen in control if outcome(seen) is Verdict.UNKNOWN)
            return Finding(Verdict.UNKNOWN, with_note("too many runs gave no answer", example), silent, runs)
    good_before = before.count(Verdict.SURVIVES)
    if good_before < len(before) / 2:
        return Finding(Verdict.UNKNOWN, "the untouched copy fails too often to say that anything survives", len(before) - good_before, len(before))
    good_after = sum(result is Verdict.SURVIVES for result, _ in after)
    drop = max(0.0, at_most_worse(good_before + silent_before, len(before), good_after, len(after), risk))
    if drop > margin:
        return Finding(Verdict.UNKNOWN, f"more runs needed: success could still be up to {drop:.0%} lower", len(after) - good_after, len(after))
    if not proven:
        return Finding(Verdict.UNPROVEN, "nothing changed, but the removal was not shown to take effect", len(after), len(after))
    wrong, quiet = (sum(result in kinds for result, _ in after) for kinds in ((Verdict.FAILS_SILENTLY, Verdict.BREAKS), (Verdict.FAILS_SILENTLY,)))
    mention = f"; {wrong} of {len(after)} went wrong, {quiet} of them without saying so" if wrong else ""
    mention += f"; {len(silent_after)} of {len(after)} gave no answer" if silent_after else ""
    return Finding(Verdict.SURVIVES, f"any drop in success is very likely below {drop:.0%}{mention}", good_after, len(after))


def with_note(text: str, seen: Observation) -> str:
    return f"{text} ({seen.note})" if seen.note else text
