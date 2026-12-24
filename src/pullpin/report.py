"""Show findings to people (text) and to other programs (JSON)."""

import json
from dataclasses import dataclass

from pullpin.model import Finding, Verdict

WORST_FIRST = list(Verdict)


@dataclass(frozen=True)
class Row:
    removal: str
    task: str
    finding: Finding


def ranked(rows: list[Row]) -> list[Row]:
    return sorted(rows, key=lambda row: WORST_FIRST.index(row.finding.verdict))


def as_text(drill: str, rows: list[Row]) -> str:
    lines = [f"Drill: {drill}"]
    width = max((len(row.task) for row in rows), default=0)
    for removal in dict.fromkeys(row.removal for row in rows):
        lines += ["", f"Without {removal}"]
        for row in ranked([row for row in rows if row.removal == removal]):
            found = row.finding
            lines.append(f"  {found.verdict.value:<15} {row.task:<{width}}  {found.hits}/{found.runs}  {found.reason}")
    return "\n".join(lines)


def as_json(drill: str, rows: list[Row]) -> str:
    findings = [
        {
            "removal": row.removal, "task": row.task, "verdict": row.finding.verdict.value,
            "reason": row.finding.reason, "hits": row.finding.hits, "runs": row.finding.runs,
        }
        for row in ranked(rows)
    ]
    return json.dumps({"drill": drill, "findings": findings}, indent=2)
