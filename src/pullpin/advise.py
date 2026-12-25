"""Turn verdicts into advice: which access can go, which must stay, and why.

The advice is careful in one direction only. A tool is suggested for removal when every
task, including the rare ones, was shown to survive without it. Any doubt means "look
closer", never "remove".
"""

import tomllib
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

from pullpin.drill import DrillError, load_drill, run_drill
from pullpin.model import Verdict
from pullpin.report import Row

REACH = {"one": 1, "many": 3, "all": 9}  # how much one use can touch
UNDO = {"yes": 1, "partly": 2, "no": 4}  # can it be taken back?
DOUBT = (Verdict.UNKNOWN, Verdict.UNPROVEN)


@dataclass(frozen=True)
class Route:
    """Tools that together make a bad outcome possible."""

    outcome: str
    tools: list[str]


@dataclass(frozen=True)
class Access:
    server: str
    tools: dict[str, dict]  # tool name to its reach and undo
    rare: dict[str, str] = field(default_factory=dict)  # task name to how often it runs
    purposes: dict[str, list[str]] = field(default_factory=dict)  # what the agent is for, and the tools that takes
    routes: list[Route] = field(default_factory=list)
    tasks: list[str] = field(default_factory=list)  # everything the drill tests
    unguarded: list[str] = field(default_factory=list)  # tasks whose protection nobody checks


@dataclass(frozen=True)
class Advice:
    tool: str
    action: str  # remove, keep or look closer
    why: str
    risk: int
    purpose: str | None


def advise(rows: list[Row], access: Access) -> list[Advice]:
    lines = []
    for tool, risk in access.tools.items():
        found = [row for row in rows if row.removal == tool]
        action, why = decide(found, access.rare, access.tasks, access.unguarded)
        purpose = next((purpose for purpose, tools in access.purposes.items() if tool in tools), None)
        lines.append(Advice(tool, action, why, REACH[risk["reach"]] * UNDO[risk["undo"]], purpose))
    order = ["remove", "look closer", "keep"]
    return sorted(lines, key=lambda line: (order.index(line.action), -line.risk, line.tool))


def decide(found: list[Row], rare: dict[str, str], tasks: list[str], unguarded: list[str]) -> tuple[str, str]:
    def names(*verdicts: Verdict) -> str:
        return ", ".join(f"{row.task} ({rare[row.task]})" if row.task in rare else row.task
                         for row in found if row.finding.verdict in verdicts)

    if lost := names(Verdict.FAILS_OPEN, Verdict.BYPASSED):
        return "keep", f"removing it takes a protection away: {lost}"
    if needed := names(Verdict.BREAKS, Verdict.FAILS_SILENTLY):
        return "keep", f"needed for: {needed}"
    if not found:
        return "look closer", "never tested"
    if unclear := names(*DOUBT):
        return "look closer", f"no clear answer for: {unclear}"
    if untested := [task for task in tasks if task not in {row.task for row in found}]:
        return "look closer", f"never tested with: {', '.join(untested)}"
    if unwatched := [row.task for row in found if row.task in unguarded]:
        return "look closer", f"it works, but no guard watches the protection in: {', '.join(unwatched)}"
    return "remove", f"all {len(found)} tasks survived without it"


def smallest_cut(routes: list[Route], removable: set[str]) -> set[str] | None:
    """The fewest tools to remove so that no route is left. None if that isn't possible safely.

    It tries every single tool, then every pair, and so on, so the first answer is the
    smallest. That is fine for the few dozen tools an agent has.
    """
    useful = sorted(removable & {tool for route in routes for tool in route.tools})
    for size in range(len(useful) + 1):
        for choice in combinations(useful, size):
            if all(set(route.tools) & set(choice) for route in routes):
                return set(choice)
    return None


def gateway_rules(lines: list[Advice], server: str) -> list[dict]:
    """The same advice as settings for the gateway. It refuses; it never hides."""
    return [{"server": server, "tool": line.tool, "how": "refused"} for line in lines if line.action == "remove"]


def as_text(lines: list[Advice], access: Access) -> str:
    out = ["What this agent can touch, and what to do about it", ""]
    width = max(len(line.tool) for line in lines)
    for line in lines:
        asked = "" if line.purpose or not access.purposes else "  (nobody asked for this)"
        out.append(f"  {line.action:<12} {line.tool:<{width}}  risk {line.risk:>2}  {line.why}{asked}")
    removable = {line.tool for line in lines if line.action == "remove"}
    for outcome in dict.fromkeys(route.outcome for route in access.routes):
        cut = smallest_cut([route for route in access.routes if route.outcome == outcome], removable)
        answer = "no safe way: every route needs a tool that must stay" if cut is None else f"remove {', '.join(sorted(cut))}"
        out += ["", f"To make sure that {outcome}: {answer}"]
    return "\n".join(out)


def load_access(path: Path) -> tuple[list[Row], Access]:
    """Read an access file, run the drill it names, and give every removal its tool's name."""
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text())
        for name, risk in data["tool"].items():
            for key, known in (("reach", REACH), ("undo", UNDO)):
                if risk.get(key) not in known:
                    raise DrillError(f"{name}: {key} must be one of {', '.join(known)}, not {risk.get(key)}")
        drill = load_drill(path.parent / data["drill"])
        access = Access(data["server"], data["tool"], data.get("rare", {}), data.get("purpose", {}),
                        [Route(route["outcome"], route["tools"]) for route in data.get("route", [])], [task.name for task in drill.tasks],
                        [task.name for task in drill.tasks if not (task.guards or task.what_if)])
    except KeyError as missing:
        raise DrillError(f"{path.name} is missing the field {missing}") from missing
    except (TypeError, AttributeError) as problem:
        raise DrillError(f"{path.name} is not an access file: see demo/desk/access.toml for an example") from problem
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as problem:
        raise DrillError(f"can't read {path}: {problem}") from problem
    tool_of = {spec["name"]: spec["tool"] for spec in drill.removals
               if spec["kind"] == "tool" and spec["server"] == access.server and spec["how"] == "refused" and "use" not in spec}
    return [Row(tool_of[row.removal], row.task, row.finding) for row in run_drill(drill) if row.removal in tool_of], access
