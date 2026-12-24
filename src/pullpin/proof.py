"""Can the gateway's records be trusted, and do they agree with the real systems?"""

import json
import subprocess
import tempfile
from collections import Counter
from hashlib import sha256
from pathlib import Path


def check_chain(records: list[dict]) -> list[str]:
    """Every record contains the fingerprint of the one before, so an edit breaks the chain."""
    problems, previous = [], ""
    for position, record in enumerate(records, 1):
        contents = {key: value for key, value in record.items() if key != "hash"}
        text = json.dumps(contents, separators=(",", ":"), ensure_ascii=False)
        if record["number"] != position:
            problems.append(f"record {position} is missing or out of place")
        elif record["previous"] != previous:
            problems.append(f"record {position} doesn't follow from the one before")
        elif sha256(text.encode()).hexdigest() != record["hash"]:
            problems.append(f"record {position} was changed")
        previous = record["hash"]
    return problems


def check_receipt(records: list[dict], receipt: dict, public_key: Path) -> list[str]:
    """A chain can be rebuilt from scratch by whoever keeps it. A receipt given to someone
    else can't: it fixes how many records there were and what the last one was."""
    with tempfile.TemporaryDirectory() as folder:
        text, signature = Path(folder) / "text", Path(folder) / "signature"
        text.write_bytes(receipt["text"].encode())
        signature.write_bytes(bytes.fromhex(receipt["signature"]))
        checked = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", public_key, "-rawin", "-in", text, "-sigfile", signature],
                                 capture_output=True)
    if checked.returncode:
        return ["the receipt's signature is wrong"]
    said = json.loads(receipt["text"])
    if len(records) < said["count"]:
        return [f"there were {said['count']} records, and now there are only {len(records)}"]
    if (records[said["count"] - 1]["hash"] if said["count"] else "") != said["last"]:
        return ["the past was rewritten after this receipt was given"]
    return check_chain(records)


def compare(records: list[dict], ledger: list[dict], match: dict[str, dict]) -> list[str]:
    """Compare what the gateway recorded with what the real system did.

    `match` says how to recognise an action in the ledger, for example:
    {"refund": {"what": "refund", "inputs": ["order", "amount"]}}
    """
    asked, answered, recorded = Counter(), Counter(), Counter()
    for record in records:
        data = record["data"]
        if data.get("tool") in match and record["kind"] in ("asked", "answered"):
            how = match[data["tool"]]
            one = action(how["what"], data["arguments"], how["inputs"])
            (asked if record["kind"] == "asked" else answered)[one] += 1
            recorded[one] += record["kind"] == "answered" and data["outcome"] == "done"
    kinds = {how["what"]: how["inputs"] for how in match.values()}
    happened = Counter(action(event["what"], event, kinds[event["what"]]) for event in ledger if event["what"] in kinds)
    return [f"{one} was asked, but its answer was never recorded" for one in (asked - answered).elements()] + \
           [f"{one} was recorded, but never happened" for one in (recorded - happened).elements()] + \
           [f"{one} happened, but nobody recorded it" for one in (happened - recorded).elements()]


def action(what: str, details: dict, inputs: list[str]) -> str:
    return f"{what} ({', '.join(f'{name} {json.dumps(details.get(name))}' for name in inputs)})"


def stale_rules(rules: list[dict], tools: list[dict]) -> list[tuple[dict, str]]:
    """Rules that can go because they do nothing. A rule that merely never fired is not one:
    a lock nobody has tried is still a lock."""
    offered = {tool["name"]: tool.get("inputSchema", {}).get("properties", {}) for tool in tools}
    found, refused = [], set()
    for rule in rules:
        if rule["tool"] not in offered:
            found.append((rule, f"{rule['tool']} no longer exists"))
        elif rule["tool"] in refused:
            found.append((rule, f"{rule['tool']} is already refused completely"))
        elif rule["how"] == "limited" and rule["input"] not in offered[rule["tool"]]:
            found.append((rule, f"{rule['tool']} has no input called {rule['input']}, so every use is refused or the rule is out of date"))
        elif rule["how"] == "refused":
            refused.add(rule["tool"])
    return found
