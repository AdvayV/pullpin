import argparse
import json
import sys
from datetime import date
from pathlib import Path

from pullpin import advise, atlas, calibration
from pullpin.drill import DrillError, load_drill, run_drill
from pullpin.growth import growth
from pullpin.page import make_page
from pullpin.proof import check_chain, check_receipt
from pullpin.report import as_json, as_text


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pullpin", description="Remove one thing at a time and see what really breaks.")
    commands = parser.add_subparsers(required=True)
    run = commands.add_parser("run", help="run a drill file")
    run.add_argument("drill", type=Path)
    run.add_argument("--json", action="store_true", help="print JSON instead of text")
    run.set_defaults(do=run_command)

    record = commands.add_parser("record", help="run a drill on real software and keep the result")
    record.add_argument("drill", type=Path)
    record.set_defaults(do=record_command)

    show = commands.add_parser("atlas", help="list every recorded result, worst first")
    show.set_defaults(do=atlas_command)
    web = commands.add_parser("page", help="write the Atlas as one web page")
    web.add_argument("--out", type=Path, default=Path("docs/atlas.html"), help="where to write it (default: docs/atlas.html)")
    web.set_defaults(do=page_command)
    for command in (record, show, web):
        command.add_argument("--atlas", type=Path, default=Path("atlas"), help="folder of results (default: atlas)")

    calibrate = commands.add_parser("calibrate", help="measure how often Pullpin's own judgement is wrong")
    calibrate.set_defaults(do=lambda _: print(calibration.as_table()))

    advice = commands.add_parser("advise", help="say which of an agent's tools can go, and which must stay")
    advice.add_argument("access", type=Path)
    advice.add_argument("--rules", action="store_true", help="print the rules for the gateway instead")
    advice.set_defaults(do=advise_command)

    grown = commands.add_parser("growth", help="fail if a change to the gateway's settings gives anyone more access")
    grown.add_argument("old", type=Path)
    grown.add_argument("new", type=Path)
    grown.set_defaults(do=growth_command)

    verify = commands.add_parser("verify", help="check that the gateway's records were not changed")
    verify.add_argument("records", type=Path)
    verify.add_argument("--receipt", type=Path, help="a receipt from /receipt/AGENT, kept somewhere else")
    verify.add_argument("--key", type=Path, help="the gateway's public key, needed with --receipt")
    verify.set_defaults(do=verify_command)

    options = parser.parse_args(arguments)
    try:
        return options.do(options) or 0
    except DrillError as problem:
        print(f"pullpin: {problem}", file=sys.stderr)
        return 2


def run_command(options) -> None:
    drill = load_drill(options.drill)
    rows = run_drill(drill)
    print(as_json(drill.name, rows) if options.json else as_text(drill.name, rows))


def record_command(options) -> None:
    drill = load_drill(options.drill)
    rows = run_drill(drill)
    entry = atlas.make_entry(drill, rows, date.today())
    before = atlas.latest_like(entry, atlas.load_all(options.atlas))
    print(as_text(drill.name, rows))
    print(f"\nsaved {atlas.save(entry, options.atlas)}")
    if before:
        changes = atlas.differences(before, entry)
        print("changed since last time:\n  " + "\n  ".join(changes) if changes else "same verdicts as last time")


def verify_command(options) -> int:
    records = json.loads(options.records.read_text())
    if options.receipt:
        if not options.key:
            raise DrillError("--receipt needs --key")
        problems = check_receipt(records, json.loads(options.receipt.read_text()), options.key)
    else:
        problems = check_chain(records)
    print("\n".join(problems) or f"{len(records)} records, none changed" + ("" if options.receipt else " (without a receipt, a full rewrite would go unseen)"))
    return 1 if problems else 0


def growth_command(options) -> int:
    old, new = (json.loads(path.read_text()) for path in (options.old, options.new))
    found = growth(old.get("config", old), new.get("config", new))
    print("\n".join(["This change gives more access:", *(f"  {line}" for line in found)]) if found else "nobody gets more access")
    return 1 if found else 0


def advise_command(options) -> None:
    rows, access = advise.load_access(options.access)
    lines = advise.advise(rows, access)
    print(json.dumps(advise.gateway_rules(lines, access.server), indent=2) if options.rules else advise.as_text(lines, access))


def page_command(options) -> None:
    options.out.write_text(make_page(atlas.load_all(options.atlas)))
    print(f"wrote {options.out}")


def atlas_command(options) -> None:
    print(atlas.listing(atlas.load_all(options.atlas)) or "the Atlas is empty")
