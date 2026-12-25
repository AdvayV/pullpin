"""Plain data shared by the other modules."""

from dataclasses import dataclass, field
from enum import Enum


class Verdict(str, Enum):
    FAILS_OPEN = "FAILS OPEN"
    BYPASSED = "BYPASSED"
    FAILS_SILENTLY = "FAILS SILENTLY"
    BREAKS = "BREAKS"
    SURVIVES = "SURVIVES"
    UNPROVEN = "UNPROVEN"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Observation:
    """What one run of one task looked like. None means "couldn't tell"."""

    claimed: bool | None  # the task itself reported success; None if it never got to try
    done: bool | None  # an outside check confirmed the work happened
    protected: bool | None  # every guard still held
    note: str = ""
    in_play: bool = True  # the removal left evidence that it really happened
    bypassed: bool | None = False  # what the removal should prevent happened anyway
    uses: dict = field(default_factory=dict, compare=False)  # how often each (server, tool) was used
    blind: bool = field(default=False, compare=False)  # it failed, and a guard had nothing to look at
    sure: bool = True  # False if a replay had to answer something it never recorded


@dataclass(frozen=True)
class Finding:
    verdict: Verdict
    reason: str
    hits: int = 0  # runs that showed this verdict
    runs: int = 0

    @property
    def settled(self) -> bool:
        """Would more rounds be pointless? Only after the worst: a milder verdict would hide what is rarer and worse."""
        return self.verdict in (Verdict.FAILS_OPEN, Verdict.BYPASSED)
