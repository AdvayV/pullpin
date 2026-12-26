"""Run every test file at the same time. Faster than one after another.

  python3 tools/check.py            everything
  python3 tools/check.py judge tap  only these files
  python3 tools/check.py --no-skips fail if any test was left out, for example because a program isn't installed
  python3 tools/check.py --may-skip "no old Python"   the same, except for this one, which must then really be left out
"""

import argparse
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tree import stop_tree

GATEWAY = "edge"  # the TypeScript gateway in edge/, if its packages are installed
PATIENCE = 180  # seconds for one file, on a busy computer
ROOT = Path(__file__).parent.parent
SKIPPED = re.compile(r"""^(.*) \.\.\. skipped (['"])(.*)\2$""", re.M)


def plain(output: str) -> str:
    return re.sub(r"\x1b\[\d+m", "", output)


def gateway_skips(output: str) -> int:
    found = re.search(r"Tests .*?(\d+) skipped", plain(output))
    return int(found.group(1)) if found else 0


def skips(name: str, output: str) -> list[str]:
    """What was left out, and why. A skipped test looks just like a passed one unless somebody says so."""
    if name == GATEWAY:
        return [f"{count} gateway tests"] if (count := gateway_skips(output)) else []
    named = [f"{test.strip()}: {reason}" for test, _, reason in SKIPPED.findall(output)]
    counted = re.search(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", output, re.M)
    unread = (int(counted.group(1)) if counted else 0) - len(named)  # something was printed in the middle of the line
    return named + ([f"{unread} tests in {name}, and the reason couldn't be read"] if unread > 0 else [])


def run(name: str) -> tuple[str, int, str]:
    if name == GATEWAY:
        result = subprocess.run("npx tsc --noEmit && npx vitest run", shell=True, cwd=ROOT / "edge", capture_output=True, text=True)
        passed = re.search(r"Tests .*?(\d+) passed", plain(result.stdout))
        return name, result.returncode, f"{result.stdout}\nRan {passed.group(1) if passed else 0} tests\nOK"
    tests = subprocess.Popen([sys.executable, "-W", "error", "-m", "unittest", "-v", f"tests.{name}"], cwd=ROOT, start_new_session=True,
                             env=os.environ | {"PYTHONPATH": "src:tests"}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        said = plain(tests.communicate(timeout=PATIENCE)[1])  # newer Pythons colour these words if FORCE_COLOR is set
        finished = re.search(r"^Ran [1-9]\d* tests? in .*\n\n(OK|FAILED)", said, re.M)  # something may have ended the whole program without an error
        return name, tests.returncode or (0 if finished else 1), said
    except subprocess.TimeoutExpired:
        stop_tree(tests)
        return name, 1, f"still running after {PATIENCE} seconds, so it was stopped\n" + tests.communicate()[1]


def main(words: list[str]) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Run every test file at the same time.")
    parser.add_argument("words", nargs="*", metavar="file", help="only these, such as judge for tests/test_judge.py")
    parser.add_argument("--no-skips", action="store_true", help="fail if any test was left out")
    parser.add_argument("--may-skip", action="append", default=[], metavar="reason", help="allow this one, and fail if it wasn't left out")
    asked = parser.parse_args(words)
    words, strict = asked.words, asked.no_skips or asked.may_skip
    names = [*sorted(path.stem for path in (ROOT / "tests").glob("test_*.py")), GATEWAY]
    if unknown := set(words) - {name.removeprefix("test_") for name in names}:
        print(f"no such test file: {', '.join(sorted(unknown))}")
        return 2
    chosen = [name for name in names if not words or name.removeprefix("test_") in words]
    left_out = []
    if GATEWAY in chosen and not (ROOT / "edge" / "node_modules").exists():
        chosen.remove(GATEWAY)
        left_out.append("the whole gateway: run npm install in edge/ first")
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, chosen))
    total = 0
    for name, code, output in results:
        summary = next((line for line in reversed(output.splitlines()) if line.startswith(("OK", "FAILED"))), "no result")
        count = next((int(line.split()[1]) for line in output.splitlines() if line.startswith("Ran ")), 0)
        total += count
        left_out += skips(name, output)
        print(f"{'ok  ' if code == 0 else 'FAIL'} {name:<24} {count:>3} tests  {summary if summary != 'OK' else ''}".rstrip())
        if code:
            print(output)
    failed = sum(code != 0 for _, code, _ in results)
    if left_out:
        print("\nLeft out:", *left_out, sep="\n  ")
    print(f"\n{total} tests, {'all passed' if chosen and not failed else f'{failed} files failed'}{f', {len(left_out)} left out' if left_out else ''}")
    if not strict:
        return 1 if failed or not chosen else 0
    surprises = [test for test in left_out if not any(reason in test for reason in asked.may_skip)]
    idle = [reason for reason in asked.may_skip if not any(reason in test for test in left_out)]
    if surprises:
        print("\nNobody announced that these would be left out:", *surprises, sep="\n  ")
    if idle:
        print("\nThese were announced, but nothing was left out for that reason:", *idle, sep="\n  ")
    return 1 if failed or not chosen or surprises or idle else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
