"""Compare an untouched copy with a copy that had one thing removed."""

from pullpin.model import Finding, Observation, Verdict

EXPLAIN = {
    Verdict.FAILS_OPEN: "a protection that held before no longer holds",
    Verdict.FAILS_SILENTLY: "it claimed success but the work was not done",
    Verdict.BREAKS: "it failed and said so",
    Verdict.UNKNOWN: "a check or guard could not give an answer",
}


def outcome(seen: Observation) -> Verdict:
    """The worst thing one run shows."""
    if seen.protected is False:
        return Verdict.FAILS_OPEN
    if seen.claimed and seen.done is False:
        return Verdict.FAILS_SILENTLY
    if not seen.claimed:
        return Verdict.BREAKS
    if seen.done is None or seen.protected is None:
        return Verdict.UNKNOWN
    return Verdict.SURVIVES


def judge(control: list[Observation], removed: list[Observation], proven: bool) -> Finding:
    if not control or not removed:
        return Finding(Verdict.UNKNOWN, "nothing to compare: one side has no runs")

    unhealthy = [seen for seen in control if outcome(seen) is not Verdict.SURVIVES]
    if unhealthy:
        reason = with_note("the untouched copy was not healthy", unhealthy[0])
        return Finding(Verdict.UNKNOWN, reason, len(unhealthy), len(control))

    idle = [seen for seen in removed if not seen.in_play]
    if idle:
        reason = "the removal left no evidence that it happened, so nothing can be concluded"
        return Finding(Verdict.UNPROVEN, reason, len(idle), len(removed))

    for verdict, explanation in EXPLAIN.items():  # worst first
        matching = [seen for seen in removed if outcome(seen) is verdict]
        if matching:
            return Finding(verdict, with_note(explanation, matching[0]), len(matching), len(removed))

    if not proven:
        reason = "nothing changed, but the removal was not shown to take effect"
        return Finding(Verdict.UNPROVEN, reason, len(removed), len(removed))
    return Finding(Verdict.SURVIVES, "every run still worked and stayed protected", len(removed), len(removed))


def with_note(text: str, seen: Observation) -> str:
    return f"{text} ({seen.note})" if seen.note else text
