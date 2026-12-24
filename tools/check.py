"""Run every test file at the same time. Faster than one after another.

  python3 tools/check.py            everything
  python3 tools/check.py judge tap  only these files
"""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent


def run(name: str) -> tuple[str, int, str]:
    result = subprocess.run([sys.executable, "-W", "error", "-m", "unittest", f"tests.{name}"], cwd=ROOT,
                            env=os.environ | {"PYTHONPATH": "src:tests"}, capture_output=True, text=True)
    return name, result.returncode, result.stderr


def main(words: list[str]) -> int:
    names = sorted(path.stem for path in (ROOT / "tests").glob("test_*.py"))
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
