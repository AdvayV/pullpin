import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from pullpin.cli import main
from pullpin.growth import growth

BASE = {
    "servers": {"desk": {"url": "https://desk/mcp", "secret": "K"}, "orders": {"url": "https://orders", "secret": "K", "allow": ["GET /orders/"]}},
    "agents": {"support": {
        "standIn": "h", "servers": ["desk"], "budget": 10, "prices": {"refund": 4},
        "rules": [{"server": "desk", "tool": "export", "how": "refused"}, {"server": "desk", "tool": "refund", "how": "limited", "input": "amount", "most": 50}],
        "approval": [{"server": "desk", "tool": "refund"}], "delay": [{"server": "desk", "tool": "email", "seconds": 60}]}},
    "approvers": {"asha": "h"}, "approvalMinutes": 10}


class GrowthTest(unittest.TestCase):
    def after(self, change):
        new = copy.deepcopy(BASE)
        change(new, new["agents"]["support"])
        return growth(BASE, new)

    def test_every_way_to_widen_access_is_noticed(self):
        ways = {
            "orders": lambda c, a: a["servers"].append("orders"),
            "another key": lambda c, a: c["servers"]["desk"].update(secret="ADMIN_KEY"),
            "unknown setting, redirect": lambda c, a: c["servers"]["desk"].update(redirect="follow"),
            "unknown setting, debug": lambda c, a: c.update(debug=True),
            "export": lambda c, a: a["rules"].pop(0),
            "at least -100": lambda c, a: a["rules"][1].update(least=-100),
            "at most 500": lambda c, a: a["rules"][1].update(most=500),
            "refund no longer needs approval": lambda c, a: a["approval"].clear(),
            "email no longer waits": lambda c, a: a["delay"].clear(),
            "budget": lambda c, a: a.update(budget=11),
            "costs": lambda c, a: a["prices"].update(refund=1),
            "new agent": lambda c, a: c["agents"].update(intern={"standIn": "x", "servers": ["desk"]}),
            "orders is now a tool server": lambda c, a: c["servers"]["orders"].pop("allow"),
            "without a list of what is allowed": lambda c, a: c["servers"]["orders"].update(allow=None),
            "allow is not a list": lambda c, a: c["servers"]["orders"].update(allow=""),
            "refund was limited": lambda c, a: a["rules"][1].update(tool="refund\u0085"),
            "DELETE": lambda c, a: c["servers"]["orders"]["allow"].append("DELETE /orders/"),
            "elsewhere": lambda c, a: c["servers"]["desk"].update(url="https://elsewhere"),
            "mallory": lambda c, a: c["approvers"].update(mallory="h"),
            "approvalMinutes": lambda c, a: c.update(approvalMinutes=600),
            "only": lambda c, a: a["rules"].__setitem__(1, {"server": "desk", "tool": "refund", "how": "limited", "input": "to", "only": ["x"]}),
        }
        for expected, change in ways.items():
            with self.subTest(expected):
                found = self.after(change)
                self.assertEqual(len(found), 1, found)
                self.assertIn(expected, found[0])

    def test_taking_access_away_is_never_reported(self):
        for change in (lambda c, a: a["rules"][1].update(most=10), lambda c, a: a["rules"][1].update(least=5), lambda c, a: a["rules"].append({"server": "desk", "tool": "email", "how": "refused"}),
                       lambda c, a: a.update(budget=1), lambda c, a: c["agents"].clear(), lambda c, a: a["delay"][0].update(seconds=600),
                       lambda c, a: a["rules"].__setitem__(1, {"server": "desk", "tool": "refund", "how": "refused"})):
            self.assertEqual(self.after(change), [])

    def test_a_setting_it_does_not_know_is_reported_too(self):
        self.assertIn("superpowers", self.after(lambda c, a: a.update(superpowers=True))[0])

    def test_the_command_fails_a_build_only_when_access_grows(self):
        with tempfile.TemporaryDirectory() as folder:
            old, new = Path(folder) / "old.json", Path(folder) / "new.json"
            old.write_text(json.dumps({"config": BASE}))
            for budget, code in ((10, 0), (99, 1)):
                wider = copy.deepcopy(BASE)
                wider["agents"]["support"]["budget"] = budget
                new.write_text(json.dumps(wider))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(["growth", str(old), str(new)]), code)
