"""Run every test file at the same time. Faster than one after another.

  python3 tools/check.py            everything
  python3 tools/check.py judge tap  only these files
"""

import os
import re
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GATEWAY = "edge"  # the TypeScript gateway in edge/, if its packages are installed
PATIENCE = 180  # seconds for one file, on a busy computer
ROOT = Path(__file__).parent.parent


def run(name: str) -> tuple[str, int, str]:
    if name == GATEWAY:
        result = subprocess.run("npx tsc --noEmit && npx vitest run", shell=True, cwd=ROOT / "edge", capture_output=True, text=True)
        passed = re.search(r"Tests .*?(\d+) passed", re.sub(r"\x1b\[\d+m", "", result.stdout))
        return name, result.returncode, f"{result.stdout}\nRan {passed.group(1) if passed else 0} tests\nOK"
    tests = subprocess.Popen([sys.executable, "-W", "error", "-m", "unittest", f"tests.{name}"], cwd=ROOT, start_new_session=True,
                             env=os.environ | {"PYTHONPATH": "src:tests"}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        _, said = tests.communicate(timeout=PATIENCE)
        return name, tests.returncode, said
    except subprocess.TimeoutExpired:
        os.killpg(tests.pid, signal.SIGKILL)
        return name, 1, f"still running after {PATIENCE} seconds, so it was stopped\n" + tests.communicate()[1]


def main(words: list[str]) -> int:
    names = sorted(path.stem for path in (ROOT / "tests").glob("test_*.py"))
    if (ROOT / "edge" / "node_modules").exists():
        names.append(GATEWAY)
    chosen = [name for name in names if not words or name.removeprefix("test_") in words]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, chosen))
    total = 0
    for name, code, output in results:
        summary = output.strip().splitlines()[-1] if output.strip() else "no output"
        count = next((int(line.split()[1]) for line in output.splitlines() if line.startswith("Ran ")), 0)
        total += count
        print(f"{'ok  ' if code == 0 else 'FAIL'} {name:<24} {count:>3} tests  {summary if summary != 'OK' else ''}".rstrip())
        if code:
            print(output)
    failed = sum(code != 0 for _, code, _ in results)
    print(f"\n{total} tests, {'all passed' if chosen and not failed else f'{failed} files failed'}")
    return 1 if failed or not chosen else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
