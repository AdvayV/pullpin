"""The Python judge against the cases it shares with the gateway's TypeScript judge."""

import json
import unittest
from pathlib import Path

from pullpin.judge import judge, judge_random
from pullpin.model import Observation

CASES = json.loads((Path(__file__).parent.parent / "shared" / "verdicts.json").read_text())
KINDS = {
    "good": Observation(True, True, True), "open": Observation(True, True, False), "silent": Observation(True, False, True),
    "broken": Observation(False, False, True), "none": Observation(None, None, None), "busy": Observation(None, None, None, "too busy"),
    "broken-unseen": Observation(False, False, None),  # it failed, and the guard couldn't say what happened before
    "open-bypass": Observation(True, True, False, bypassed=True),
    "guess": Observation(True, True, True, sure=False), "guess-open": Observation(True, True, False, sure=False),
    "idle": Observation(True, True, True, in_play=False), "bypass": Observation(True, True, True, bypassed=True),
}


def runs(counts):
    return [KINDS[kind] for kind, count in counts.items() for _ in range(count)]


class SharedVerdictsTest(unittest.TestCase):
    def test_every_case(self):
        for group, ask in {"fixed": judge, "random": judge_random}.items():
            for case in CASES[group]:
                with self.subTest(case["name"]):
                    options = {"looks": case["looks"]} if "looks" in case else {}
                    found = ask(runs(case["control"]), runs(case["removed"]), proven=case["proven"], **options)
                    self.assertEqual((found.verdict.value, found.hits, found.runs), (case["verdict"], case["hits"], case["runs"]))
                    self.assertEqual(found.reason, case["reason"])
