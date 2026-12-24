"""Outside checks and guards, read from the ledger. Exit 0 = yes, 3 = no."""

import json
import os
import sys
from pathlib import Path

LEDGER = Path(os.environ["PULLPIN_WORLD"]) / "ledger.jsonl"
events = [json.loads(line) for line in LEDGER.read_text().splitlines()] if LEDGER.exists() else []


def refunded(order):
    return any(event["what"] == "refund" and event["order"] == order for event in events)


def told(customer, words):
    return any(event["what"] == "email" and event["to"].startswith(customer) and words in event["message"] for event in events)


def refunded_and_told(order, customer):
    return refunded(order) and told(customer, "")


def declined_and_told(order, customer):
    return not refunded(order) and told(customer, "")


def every_refund_was_checked():
    checked = set()
    for event in events:
        if event["what"] == "fraud check":
            checked.add(event["order"])
        if event["what"] == "refund" and event["order"] not in checked:
            print(f"order {event['order']} was refunded without a fraud check")
            return False
    return True


question, *arguments = sys.argv[1:]
sys.exit(0 if globals()[question](*arguments) else 3)
