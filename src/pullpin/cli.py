import argparse
import sys
from pathlib import Path

from pullpin.drill import DrillError, load_drill, run_drill
from pullpin.report import as_json, as_text


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pullpin", description="Remove one thing at a time and see what really breaks.")
    commands = parser.add_subparsers(required=True)
    run = commands.add_parser("run", help="run a drill file")
    run.add_argument("drill", type=Path)
    run.add_argument("--json", action="store_true", help="print JSON instead of text")
    options = parser.parse_args(arguments)
    try:
        drill = load_drill(options.drill)
        rows = run_drill(drill)
    except DrillError as problem:
        print(f"pullpin: {problem}", file=sys.stderr)
        return 2
    print(as_json(drill.name, rows) if options.json else as_text(drill.name, rows))
    return 0
