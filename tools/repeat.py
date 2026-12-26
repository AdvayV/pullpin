"""Repeat every recorded result on this computer, and say what is different here.

  python3 tools/repeat.py            everything in the Atlas, except what needs an AI model
  python3 tools/repeat.py postgres   only drills whose file name contains one of these words

A difference isn't a mistake by itself: another version, or another way of building a program, may behave differently.
"""

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
from pullpin.atlas import load_all, make_entry  # noqa: E402
from pullpin.drill import DrillError, load_drill, run_drill  # noqa: E402


def repeat(entry: dict, root: Path) -> dict | str:
    """The same drill, now and here. A text if it couldn't run."""
    try:
        drill = load_drill(root / path_of(entry))
        return make_entry(drill, run_drill(drill, jobs=2), date.today())
    except (DrillError, OSError) as problem:
        return str(problem)


def is_same(old: dict, new: dict | None) -> bool:
    """Any program that doesn't work here ends in UNKNOWN, so that one also needs the same reason. (Port numbers always change.)"""
    if not new or new["verdict"] != old["verdict"]:
        return False
    return old["verdict"] != "UNKNOWN" or re.sub(r"\d+", "", old["reason"]) == re.sub(r"\d+", "", new["reason"])


def path_of(entry: dict) -> str:
    return entry["repeat"].split()[-1]


def main(words: list[str], root: Path = ROOT) -> int:
    newest = {path_of(entry): entry for entry in load_all(root / "atlas")}  # they come oldest first
    with_ai = [entry for path, entry in newest.items() if path.startswith("demo/")]
    chosen = [entry for path, entry in newest.items() if entry not in with_ai and (not words or any(word in path for word in words))]
    with ThreadPoolExecutor(4) as pool:
        again = list(pool.map(lambda entry: repeat(entry, root), chosen))
    same = total = 0
    for before, now in zip(chosen, again):
        found = {} if isinstance(now, str) else {(f["removal"], f["task"]): f for f in now["findings"]}
        for old in before["findings"]:
            total += 1
            new = found.get((old["removal"], old["task"]))
            if is_same(old, new):
                same += 1
                continue
            print(f"\n{path_of(before)}: without {old['removal']}: {old['task']}")
            print(f"  recorded  {old['verdict']:<15} {before['subject']['name']} {before['subject']['version']}: {old['reason']}")
            print(f"  here      {new['verdict']:<15} {before['subject']['name']} {now['subject']['version']}: {new['reason']}" if new else f"  here      couldn't run: {now}")
    print(f"\n{same} of {total} results are the same here.")
    if with_ai and not words:
        print(f"Not repeated: {sum(len(entry['findings']) for entry in with_ai)} results with an AI model.")
    return 0 if total and same == total else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
