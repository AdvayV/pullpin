"""Read a drill file and run every task with and without each removal."""

import os
import random
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

from pullpin.judge import judge, judge_random
from pullpin.model import Finding, Verdict
from pullpin.removals import Removal, UnsupportedRemoval, build_removal
from pullpin.report import Row
from pullpin.runner import Runner, Service, Task, nothing_left_behind, why_no_seal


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
    inherit: list[str] = field(default_factory=list)  # variables to take over from your own shell
    subject: dict | None = None  # the real program under test: its name and a command that prints its version


def text(value) -> bool:
    return isinstance(value, str) and bool(value)


def command(value) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(part, str) for part in value) and bool(value[0])


def number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def switch(value) -> bool:
    return isinstance(value, bool)


def commands(value) -> bool:
    return isinstance(value, list) and all(map(command, value))


def names(value) -> bool:
    return isinstance(value, list) and bool(value) and all(map(text, value))


def parts(value) -> bool:
    return isinstance(value, list) and all(isinstance(part, dict) for part in value)


def some(value) -> bool:
    return isinstance(value, list) and bool(value)


def some_parts(value) -> bool:
    return some(value) and parts(value)


def texts(value) -> bool:
    return isinstance(value, dict) and all(isinstance(one, str) for one in value.values())


# Every field that means something, and what it must look like. Anything else is a mistake, and a
# mistake in a guard, a proof or a name would make things look safe that aren't.
FIELDS = {
    "drill": {"name": text, "rounds": count, "random": switch, "timeout": number, "env": texts, "inherit": names, "setup": command, "prepare": command,
              "service": parts, "task": some_parts, "removal": some_parts, "subject": lambda value: isinstance(value, dict) and value.keys() == {"name", "version"} and text(value["name"]) and command(value["version"])},
    "service": {"name": text, "command": command, "ready": text, "env": texts},
    "task": {"name": text, "run": command, "check": command, "guards": commands, "what_if": commands, "sealed": switch},
    "removal": {"name": text, "kind": text, "applies_to": names, "proof": command, "proves": names, "prevents": command, "each_use": switch, "variable": text,
                "algorithm": text, "path": text, "server": text, "tool": text, "how": text, "use": count, "input": text, "most": number, "least": number, "only": some},
}


def check_fields(kind: str, fields: dict) -> None:
    where = f"{kind} '{fields.get('name', '?')}'"
    if unknown := fields.keys() - FIELDS[kind].keys():
        raise DrillError(f"{where} has a field that doesn't exist: {', '.join(sorted(unknown))}")
    for field, looks_right in FIELDS[kind].items():
        if field in fields and not looks_right(fields[field]):
            raise DrillError(f"{where}: {field} can't be {fields[field]!r}")


def refuse_twins(what: str, given: list[dict]) -> None:
    seen = [one["name"] for one in given]
    if twins := {name for name in seen if seen.count(name) > 1}:
        raise DrillError(f"two {what} are called '{min(twins)}'. A name can't be used twice: only one of them would be tested")


SETUP_PATIENCE = 180  # seconds

# What a program needs to run at all. Anything else in your shell could change the result, and
# then the same drill would say something else on another computer.
KEEP = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "TMP", "TEMP", "LANG", "TERM", "TZ"}


def environment(drill: "Drill") -> dict[str, str]:
    for name in drill.inherit:
        if name not in os.environ:
            raise DrillError(f"{name} isn't set in your shell, but this drill needs it (inherit)")
    kept = {name: value for name, value in os.environ.items() if name in KEEP or name in drill.inherit or name.startswith(("LC_", "PULLPIN_"))}
    return kept | drill.env


def refuse_idle(removal: Removal, drill: "Drill", env: dict[str, str]) -> None:
    """Taking away what isn't there changes nothing, and then everything seems to survive."""
    reached = [env for task in drill.tasks if removal.covers(task.name)] + [env | service.env for service in drill.services if removal.covers(service.name)]
    for variable in removal.unset:
        if not any(variable in one for one in reached):
            raise DrillError(f"{variable} isn't set for anything that '{removal.name}' covers, so taking it away would change nothing")
    if "OPENSSL_CONF" in removal.set and any("OPENSSL_CONF" in one for one in reached):
        raise DrillError(f"'{removal.name}' needs OPENSSL_CONF for itself, so the drill can't set it as well")


def load_drill(path: Path) -> Drill:
    path = Path(path).resolve()
    try:
        data = tomllib.loads(path.read_text())
        check_fields("drill", data)
        for kind in ("service", "task", "removal"):
            for part in data.get(kind, []):
                check_fields(kind, part)
        refuse_twins("tasks or services", data["task"] + data.get("service", []))
        refuse_twins("removals", data["removal"])
        drill = Drill(
            name=data["name"],
            path=path,
            folder=path.parent,
            rounds=data.get("rounds", 24 if data.get("random") else 3),
            random=data.get("random", False),
            timeout=data.get("timeout", 15),
            env=data.get("env", {}),
            inherit=data.get("inherit", []),
            setup=data.get("setup"),
            prepare=data.get("prepare"),
            services=[Service(s["name"], s["command"], s["ready"], s.get("env", {})) for s in data.get("service", [])],
            tasks=[read_task(task) for task in data["task"]],
            removals=data["removal"],
            subject=data.get("subject"),
        )
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as problem:
        raise DrillError(f"can't read {path}: {problem}") from problem
    except KeyError as missing:
        raise DrillError(f"{path.name} is missing the field {missing}") from missing

    known = {program.name for program in [*drill.services, *drill.tasks]}
    for removal in drill.removals:
        for name in [*removal.get("applies_to", []), *removal.get("proves", [])]:
            if name not in known:
                raise DrillError(f"removal '{removal['name']}' mentions '{name}', which isn't in this drill")
        if ("proof" in removal) != ("proves" in removal):
            raise DrillError(f"removal '{removal['name']}' needs both a proof and proves = [...], or neither. A program may ignore the switch, "
                             "so name the tasks that run on the same thing as the proof")
    return drill


def read_task(fields: dict) -> Task:
    return Task(fields["name"], fields["run"], fields["check"], **{key: fields[key] for key in fields.keys() - {"name", "run", "check"}})


def run_drill(drill: Drill, jobs: int | None = None) -> list[Row]:
    jobs = jobs or min(6, os.cpu_count() or 1)
    if any(task.sealed for task in drill.tasks) and (why := why_no_seal()):
        raise DrillError(f"a task is sealed, but this computer doesn't let us take the network away from a program: {why}")
    with tempfile.TemporaryDirectory(prefix="pullpin-shared-") as folder, nothing_left_behind(folder), ThreadPoolExecutor(jobs) as pool:
        shared = Path(folder)
        runner = Runner(drill.folder, shared, drill.services, drill.timeout, environment(drill), drill.prepare)

        if drill.setup:
            patient = Runner(drill.folder, shared, [], max(drill.timeout, SETUP_PATIENCE), runner.env)  # it runs once, and may build something
            worked, why = patient.succeeds(drill.setup, runner.env | {"PULLPIN_SHARED": folder})
            if not worked:
                raise DrillError(f"setup failed: {why}")
        try:
            whole = [build_removal(spec, shared) for spec in drill.removals]
            pairs = {(removal.name, task.name): (task, removal) for removal in whole for task in drill.tasks if concerns(removal, task, drill)}
            pairs |= single_uses(drill, runner, shared)
            for removal in whole:
                refuse_idle(removal, drill, runner.env)
        except UnsupportedRemoval as problem:
            raise DrillError(str(problem)) from problem

        works = {removal.name: runner.takes_effect(removal) for _, removal in pairs.values()}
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
                    sides = collect(control[pair[1]]), collect(removed[pair]), works[pair[0]] and pairs[pair][1].is_shown_for(pair[1])
                    finding = judge_random(*sides, looks=len(looks)) if drill.random else judge(*sides)
                    if look == looks[-1] or finding.settled:
                        findings[pair] = with_blind_note(with_guard_note(with_bypass_note(finding, pairs[pair][1], sides[1]), pairs[pair][0]), sides[1])
        except UnsupportedRemoval as problem:
            raise DrillError(str(problem)) from problem
        except KeyboardInterrupt:  # rounds that are still waiting will find that nothing starts any more
            runner.stop_all()
            raise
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
        for _ in range(3):
            if (seen := runner.observe(task)).claimed is not None:
                break
        else:  # guessing would silently leave out the questions about single uses
            raise DrillError(f"can't find out how often {task.name} uses its tools: {seen.note}")
        uses = seen.uses
        for spec in marked:
            count = uses.get((spec["server"], spec["tool"]), 0)
            for use in range(1, count + 1) if count > 1 else ():  # a single use is the whole removal
                removal = build_removal(spec | {"name": f"{spec['name']}, use {use} of {count}", "use": use}, shared)
                pairs[removal.name, task.name] = (task, removal)
    return pairs


def with_bypass_note(finding: Finding, removal: Removal, runs: list) -> Finding:
    if not removal.prevents or finding.verdict in (Verdict.FAILS_OPEN, Verdict.BYPASSED, Verdict.UNPROVEN, Verdict.UNKNOWN):
        return finding
    silent = sum(seen.bypassed is None for seen in runs)
    note = f"couldn't tell whether it was bypassed in {silent} of {len(runs)} runs" if silent else f"never bypassed in {len(runs)} runs"
    return replace(finding, reason=f"{finding.reason}; {note}")


def with_blind_note(finding: Finding, runs: list) -> Finding:
    """It failed before a guard could see anything. That is fine, but whoever reads "breaks" should know."""
    blind = sum(seen.blind for seen in runs)
    if not blind or finding.verdict is Verdict.UNKNOWN:
        return finding
    return replace(finding, reason=f"{finding.reason}; in {blind} of {len(runs)} runs a guard had nothing to look at")


def with_guard_note(finding: Finding, task: Task) -> Finding:
    """Without a guard nobody looked, so don't sound as if someone had."""
    if finding.verdict is not Verdict.SURVIVES or task.guards or task.what_if:
        return finding
    return replace(finding, reason=f"{finding.reason.removesuffix(' and stayed protected')}, but this task has no guards, so nobody looked whether it stayed protected")


def look_after(drill: Drill) -> list[int]:
    """After how many rounds to judge. Random drills stop early only once a protection was surely lost."""
    if not drill.random:
        return [drill.rounds]
    return sorted({max(1, drill.rounds // 4), max(1, drill.rounds // 2), drill.rounds})


def collect(futures: list) -> list:
    return [future.result() for future in futures]
