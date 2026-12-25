"""The Atlas: dated, repeatable records of what real software did.

One JSON file per run, so old results are never lost. A second run on the same day gets a number.
"""

import getpass
import json
import platform
import re
from datetime import date
from pathlib import Path

from pullpin.drill import Drill, DrillError
from pullpin.model import Verdict
from pullpin.report import Row, as_json
from pullpin.runner import Runner

SCHEMA = 1
WORST_FIRST = [verdict.value for verdict in Verdict]

# Details that change on every run, or that say something about the machine.
NOISE = [
    (re.compile(r"\S*/pullpin-[^/\s\"']+"), "WORLD"),
    (re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(\.\d+)? \w+ \[\d+\]\s*"), ""),
    (re.compile(r"\bport \d+"), "port N"),
    (re.compile(re.escape(str(Path.home()))), "~"),
    (re.compile(rf"\b{re.escape(getpass.getuser())}\b"), "USER"),
]


def scrub(text: str) -> str:
    for pattern, replacement in NOISE:
        text = pattern.sub(replacement, text)
    return text


def make_entry(drill: Drill, rows: list[Row], when: date) -> dict:
    if not drill.subject:
        raise DrillError("this drill has no subject, so it can't be recorded: add its name and version command")
    runner = Runner(drill.folder, drill.folder, [], drill.timeout)
    code, version = runner.execute(drill.subject["version"], runner.env)
    if code != 0 or not version:
        raise DrillError(f"can't tell which version of {drill.subject['name']} this is: {version}")
    findings = json.loads(as_json(drill.name, rows))["findings"]
    for finding in findings:
        finding["reason"] = scrub(finding["reason"])
    return {
        "schema": SCHEMA,
        "subject": {"name": drill.subject["name"], "version": version},
        "date": when.isoformat(),
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}, python {platform.python_version()}",
        "drill": drill.name,
        "repeat": f"python3 -m pullpin run {where(drill)}",
        "findings": findings,
    }


def where(drill: Drill) -> str:
    """The drill's path inside the project, without the folders above it."""
    for parent in drill.path.parents:
        if (parent / "pyproject.toml").exists():
            return str(drill.path.relative_to(parent))
    return drill.path.name


def save(entry: dict, folder: Path) -> Path:
    first = path = folder / slug(entry["subject"]["name"]) / f"{slug(entry['drill'])}-{slug(entry['subject']['version'])}-{entry['date']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    number = 1
    while path.exists():
        number += 1
        path = first.with_name(f"{first.stem}-{number}.json")
    path.write_text(json.dumps(entry, indent=2) + "\n")
    return path


def load_all(folder: Path) -> list[dict]:
    if not Path(folder).is_dir():
        raise DrillError(f"there is no folder {folder}. Run this from the project's own folder, or say where with --atlas")
    entries = []
    for path in sorted(Path(folder).glob("*/*.json"), key=lambda path: (len(path.name), path.name)):  # of one day, -2 comes before -10
        try:
            entry = json.loads(path.read_text())
            entry["subject"]["name"], entry["drill"], entry["date"], entry["findings"]
        except (OSError, ValueError, TypeError, KeyError) as problem:
            raise DrillError(f"{path} is not a recorded result") from problem
        entries.append(entry)
    return sorted(entries, key=lambda entry: (entry["subject"]["name"], entry["drill"], entry["date"]))


def latest_like(entry: dict, entries: list[dict]) -> dict | None:
    same = [e for e in entries if (e["subject"], e["drill"]) == (entry["subject"], entry["drill"])]
    return same[-1] if same else None


def verdicts(entry: dict) -> dict[str, str]:
    return {f"{f['removal']} / {f['task']}": f["verdict"] for f in entry["findings"]}


def differences(before: dict, after: dict) -> list[str]:
    old, new = verdicts(before), verdicts(after)
    return [
        f"{what}: {old.get(what, 'missing')} -> {new.get(what, 'missing')}"
        for what in dict.fromkeys([*old, *new]) if old.get(what) != new.get(what)
    ]


def listing(entries: list[dict]) -> str:
    lines = [
        (WORST_FIRST.index(finding["verdict"]), f"{finding['verdict']:<15} {entry['subject']['name']} "
         f"({entry['subject']['version']}), without {finding['removal']}: {finding['task']}  [{entry['date']}]")
        for entry in entries for finding in entry["findings"]
    ]
    return "\n".join(line for _, line in sorted(lines))


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-")
