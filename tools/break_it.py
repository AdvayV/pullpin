"""Break Pullpin on purpose, and check that the tests notice.

Each entry in tests/breakages.toml is one deliberate mistake. It is made in a temporary
copy, never here. A breakage the tests miss means a test is missing.

The tests must first pass in a copy without any mistake. Otherwise they would "catch"
everything, and prove nothing.

  python3 tools/break_it.py            all of them
  python3 tools/break_it.py tap atlas  only those whose name contains one of these words
  python3 tools/break_it.py --part 2/4 the second quarter, to share the work between computers
"""

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tree import stop_tree

ROOT = Path(__file__).parent.parent
PATIENCE = 180  # seconds, as in check.py
PARTS = ["src", "tests", "tools", "demo", "drills", "shared", "edge", "atlas", "docs", "pyproject.toml"]


def attempt(breakage: dict) -> str:
    """Make one mistake and run its tests. A breakage without "find" changes nothing: the healthy control."""
    with tempfile.TemporaryDirectory(prefix="pullpin-break-") as folder:
        for part in PARTS:
            source, copy = ROOT / part, Path(folder) / part
            shutil.copytree(source, copy, ignore=shutil.ignore_patterns("node_modules")) if source.is_dir() else shutil.copy(source, copy)
        for installed in ("edge/node_modules", ".venv"):  # without these, some tests would be skipped and notice nothing
            if (ROOT / installed).exists():
                (Path(folder) / installed).symlink_to(ROOT / installed)
        target = Path(folder) / breakage["file"]
        if "find" in breakage:
            text = target.read_text()
            if breakage["find"] not in text:
                return "OUT OF DATE"
            target.write_text(text.replace(breakage["find"], breakage["replace"], 1))
        command, place = [sys.executable, "-m", "unittest", *[f"tests.{name}" for name in breakage["tests"]]], folder
        if breakage["file"].startswith("edge/"):  # the gateway has its own tests, in TypeScript
            command, place = ["npx", "vitest", "run", *breakage["tests"]], f"{folder}/edge"
        tests = subprocess.Popen(command, cwd=place, env=os.environ | {"PYTHONPATH": "src:tests"}, start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            return "MISSED" if tests.wait(timeout=PATIENCE) == 0 else "caught"
        except subprocess.TimeoutExpired:
            stop_tree(tests)
            return "HUNG"  # noticed, but a test should fail quickly instead


def main(words: list[str]) -> int:
    breakages = tomllib.loads((ROOT / "tests" / "breakages.toml").read_text())["breakage"]
    part, parts = 1, 1
    if words[:1] == ["--part"]:
        part, parts = map(int, words[1].split("/"))
        words = words[2:]
    if wrong := {b.get("only", "linux") for b in breakages} - {"linux", "darwin"}:
        print(f"only = {wrong} is no system that we know")
        return 2
    wanted = [b for b in breakages if not words or any(word in b["name"] for word in words)]
    chosen = [b for b in wanted if b.get("only", sys.platform) == sys.platform]
    for breakage in wanted:
        if breakage not in chosen:
            print(f"not here     {breakage['name']} (only on {breakage['only']})")
    chosen = chosen[part - 1::parts]
    groups = {(b["file"].startswith("edge/"), *b["tests"]): {"file": b["file"], "tests": b["tests"]} for b in chosen}
    with ThreadPoolExecutor(4) as pool:
        healthy = dict(zip(groups, pool.map(attempt, groups.values())))
        for (_, *tests), result in healthy.items():
            if result != "MISSED":
                print(f"NO CONTROL   {', '.join(tests)} fail even without a mistake")
        if set(healthy.values()) - {"MISSED"}:
            return 1
        results = list(pool.map(attempt, chosen))
    for breakage, result in zip(chosen, results):
        print(f"{result:<12} {breakage['name']}")
    bad = sum(result != "caught" for result in results)
    print(f"\n{len(results) - bad} of {len(results)} caught")
    return 1 if bad or not results else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
