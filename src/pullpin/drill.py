"""Read a drill file and run every task with and without each removal."""

import os
import random
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from pullpin.judge import judge, judge_random
from pullpin.model import Finding, Verdict
from pullpin.removals import Removal, UnsupportedRemoval, build_removal
from pullpin.report import Row
from pullpin.runner import Runner, Service, Task


class DrillError(Exception):
    pass


@dataclass(frozen=True)
class Drill:
    name: str
    path: Path
    folder: Path
    rounds: int
    random: bool  # tasks may behave differently each time, so judge them by statistics
    timeout: float
    env: dict[str, str]
    setup: list[str] | None  # runs once, before everything
    prepare: list[str] | None  # runs in every new world
    services: list[Service]
    tasks: list[Task]
    removals: list[dict]
    subject: dict | None = None  # the real program under test: its name and a command that prints its version


# Every field that means something. Anything else is a mistake, and a mistake in a guard, a
# proof or a name would make things look safe that aren't.
FIELDS = {
    "drill": {"name", "rounds", "random", "timeout", "env", "setup", "prepare", "service", "task", "removal", "subject"},
    "service": {"name", "command", "ready", "env"},
    "task": set(Task.__dataclass_fields__),
    "removal": {"name", "kind", "applies_to", "proof", "prevents", "each_use", "variable", "algorithm", "path", "server", "tool", "how", "use",
                "input", "most", "only"},
}


def refuse_unknown(kind: str, fields: dict) -> None:
    unknown = fields.keys() - FIELDS[kind]
    if unknown:
        raise DrillError(f"{kind} '{fields.get('name', '?')}' has a field that doesn't exist: {', '.join(sorted(unknown))}")


def load_drill(path: Path) -> Drill:
    path = Path(path).resolve()
    try:
        data = tomllib.loads(path.read_text())
        for kind, parts in {"drill": [data], "service": data.get("service", []), "task": data["task"], "removal": data["removal"]}.items():
            for part in parts:
                refuse_unknown(kind, part)
        drill = Drill(
            name=data["name"],
            path=path,
            folder=path.parent,
            rounds=data.get("rounds", 24 if data.get("random") else 3),
            random=data.get("random", False),
            timeout=data.get("timeout", 15),
            env=data.get("env", {}),
            setup=data.get("setup"),
            prepare=data.get("prepare"),
            services=[Service(s["name"], s["command"], s["ready"], s.get("env", {})) for s in data.get("service", [])],
            tasks=[read_task(task) for task in data["task"]],
            removals=data["removal"],
            subject=data.get("subject"),
        )
    except (OSError, tomllib.TOMLDecodeError) as problem:
        raise DrillError(f"can't read {path}: {problem}") from problem
    except KeyError as missing:
        raise DrillError(f"{path.name} is missing the field {missing}") from missing

    known = {program.name for program in [*drill.services, *drill.tasks]}
    for removal in drill.removals:
        for name in removal.get("applies_to", []):
            if name not in known:
                raise DrillError(f"removal '{removal['name']}' applies to '{name}', which isn't in this drill")
    return drill


def read_task(fields: dict) -> Task:
    return Task(fields["name"], fields["run"], fields["check"], **{key: fields[key] for key in fields.keys() - {"name", "run", "check"}})


def run_drill(drill: Drill, jobs: int | None = None) -> list[Row]:
    jobs = jobs or min(6, os.cpu_count() or 1)
    with tempfile.TemporaryDirectory(prefix="pullpin-shared-") as folder, ThreadPoolExecutor(jobs) as pool:
        shared = Path(folder)
        runner = Runner(drill.folder, shared, drill.services, drill.timeout, dict(os.environ) | drill.env, drill.prepare)

        if drill.setup:
            worked, why = runner.succeeds(drill.setup, runner.env | {"PULLPIN_SHARED": folder})
            if not worked:
                raise DrillError(f"setup failed: {why}")
        try:
            whole = [build_removal(spec, shared) for spec in drill.removals]
            pairs = {(removal.name, task.name): (task, removal) for removal in whole for task in drill.tasks if concerns(removal, task, drill)}
            pairs |= single_uses(drill, runner, shared)
            for variable, removal in ((variable, removal) for removal in whole for variable in removal.unset):
                if not any(variable in env for env in (runner.env, *(service.env for service in drill.services))):
                    raise DrillError(f"{variable} isn't set, so taking it away ('{removal.name}') would change nothing")
        except UnsupportedRemoval as problem:
            raise DrillError(str(problem)) from problem

        proven = {removal.name: runner.takes_effect(removal) for _, removal in pairs.values()}
        control = {task.name: [] for task in drill.tasks}
        removed = {pair: [] for pair in pairs}
        looks, findings = look_after(drill), {}
        try:
            for look in looks:
                open_pairs = [pair for pair in pairs if pair not in findings]
                if not open_pairs:
                    break
                while len(removed[open_pairs[0]]) < look:
                    # One round: every untouched task and every open question, in random order, so
                    # that a slow or busy moment hits both sides alike.
                    still_open = {pairs[pair][0].name: pairs[pair][0] for pair in open_pairs}
                    batch = [(control[name], task, None) for name, task in still_open.items()]
                    batch += [(removed[pair], *pairs[pair]) for pair in open_pairs]
                    random.shuffle(batch)
                    for results, task, removal in batch:
                        results.append(pool.submit(runner.observe, task, removal))
                for pair in open_pairs:
                    sides = collect(control[pair[1]]), collect(removed[pair]), proven[pair[0]]
                    finding = judge_random(*sides, looks=len(looks)) if drill.random else judge(*sides)
                    if look == looks[-1] or settled(finding, pairs[pair][1]):
                        findings[pair] = with_bypass_note(finding, pairs[pair][1])
        except UnsupportedRemoval as problem:
            raise DrillError(str(problem)) from problem
        return [Row(removal, task, findings[removal, task]) for removal, task in pairs]


def concerns(removal: Removal, task: Task, drill: Drill) -> bool:
    """Can this removal change this task? It can if it covers the task itself or any server the task may use."""
    return removal.covers(task.name) or any(removal.covers(service.name) for service in drill.services)


def single_uses(drill: Drill, runner: Runner, shared: Path) -> dict:
    """The first failure hides the ones behind it. For removals marked each_use, find out how
    often every task uses the tool, and make a separate removal for each use."""
    marked = [spec for spec in drill.removals if spec.get("each_use")]
    if not marked:
        return {}
    pairs = {}
    for task in drill.tasks:
        uses = runner.observe(task).uses
        for spec in marked:
            count = uses.get((spec["server"], spec["tool"]), 0)
            for use in range(1, count + 1) if count > 1 else ():  # a single use is the whole removal
                removal = build_removal(spec | {"name": f"{spec['name']}, use {use} of {count}", "use": use}, shared)
                pairs[removal.name, task.name] = (task, removal)
    return pairs


def settled(finding: Finding, removal: Removal) -> bool:
    """Is there no point in running more rounds?"""
    if removal.prevents:  # a detour may be rare, so stop early only once something this bad was seen
        return finding.verdict in (Verdict.FAILS_OPEN, Verdict.BYPASSED)
    return finding.settled


def with_bypass_note(finding: Finding, removal: Removal) -> Finding:
    if not removal.prevents or finding.verdict in (Verdict.FAILS_OPEN, Verdict.BYPASSED, Verdict.UNPROVEN, Verdict.UNKNOWN):
        return finding
    return replace(finding, reason=f"{finding.reason}; never bypassed in {finding.runs} runs")


def look_after(drill: Drill) -> list[int]:
    """After how many rounds to judge. Random drills stop early once an answer is clear."""
    if not drill.random:
        return [drill.rounds]
    return sorted({max(1, drill.rounds // 4), max(1, drill.rounds // 2), drill.rounds})


def collect(futures: list) -> list:
    return [future.result() for future in futures]
