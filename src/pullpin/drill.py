"""Read a drill file and run every task with and without each removal."""

import os
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from pullpin.judge import judge
from pullpin.removals import UnsupportedRemoval, build_removal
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
    timeout: float
    env: dict[str, str]
    setup: list[str] | None  # runs once, before everything
    prepare: list[str] | None  # runs in every new world
    services: list[Service]
    tasks: list[Task]
    removals: list[dict]
    subject: dict | None = None  # the real program under test: its name and a command that prints its version


def load_drill(path: Path) -> Drill:
    path = Path(path).resolve()
    try:
        data = tomllib.loads(path.read_text())
        drill = Drill(
            name=data["name"],
            path=path,
            folder=path.parent,
            rounds=data.get("rounds", 3),
            timeout=data.get("timeout", 15),
            env=data.get("env", {}),
            setup=data.get("setup"),
            prepare=data.get("prepare"),
            services=[Service(s["name"], s["command"], s["ready"]) for s in data.get("service", [])],
            tasks=[Task(t["name"], t["run"], t["check"], t.get("guards", [])) for t in data["task"]],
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
            removals = [build_removal(spec, shared) for spec in drill.removals]
        except UnsupportedRemoval as problem:
            raise DrillError(str(problem)) from problem

        def rounds(task, removal=None):
            return [pool.submit(runner.observe, task, removal) for _ in range(drill.rounds)]

        control = {task.name: rounds(task) for task in drill.tasks}
        removed = {(r.name, task.name): rounds(task, r) for r in removals for task in drill.tasks}
        proven = {r.name: runner.takes_effect(r) for r in removals}
        try:
            return [
                Row(removal, task, judge(collect(control[task]), collect(runs), proven[removal]))
                for (removal, task), runs in removed.items()
            ]
        except UnsupportedRemoval as problem:
            raise DrillError(str(problem)) from problem


def collect(futures: list) -> list:
    return [future.result() for future in futures]
