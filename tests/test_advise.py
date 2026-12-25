import json
import tempfile
import unittest
from pathlib import Path

from pullpin.advise import Access, Route, advise, as_text, gateway_rules, load_access, smallest_cut
from pullpin.drill import DrillError
from pullpin.model import Finding, Verdict
from pullpin.report import Row

SURVIVES, BREAKS, OPEN, UNKNOWN = Verdict.SURVIVES, Verdict.BREAKS, Verdict.FAILS_OPEN, Verdict.UNKNOWN
DESK = Path(__file__).parent.parent / "demo" / "desk" / "access.toml"


def rows(**tools):
    """rows(export=[("daily", SURVIVES)]) means: without export, the daily task survives."""
    return [Row(tool, task, Finding(verdict, "", 3, 3)) for tool, seen in tools.items() for task, verdict in seen]


def access(tools, rare=(), purposes=None, routes=(), unguarded=()):
    return Access(server="desk", tools=tools, rare=dict(rare), purposes=purposes or {}, routes=list(routes), unguarded=list(unguarded))


ONE, ALL = {"reach": "one", "undo": "yes"}, {"reach": "all", "undo": "no"}


class AdviceTest(unittest.TestCase):
    def advice(self, found, **options):
        return {line.tool: line for line in advise(found, access(**options))}

    def test_suggests_removing_only_what_every_task_survives_without(self):
        lines = self.advice(rows(export=[("daily", SURVIVES), ("weekly", SURVIVES)], read=[("daily", BREAKS), ("weekly", SURVIVES)]),
                            tools={"export": ALL, "read": ONE})
        self.assertEqual((lines["export"].action, lines["read"].action), ("remove", "keep"))
        self.assertIn("daily", lines["read"].why)

    def test_never_suggests_removing_a_protection(self):
        line = self.advice(rows(check=[("daily", OPEN), ("weekly", SURVIVES)]), tools={"check": ONE})["check"]
        self.assertEqual(line.action, "keep")
        self.assertIn("protection", line.why)

    def test_rare_but_vital_access_is_kept_and_says_when_it_is_needed(self):
        found = rows(totals=[("daily", SURVIVES), ("close the books", BREAKS)])
        line = self.advice(found, tools={"totals": ALL}, rare={"close the books": "once a month"})["totals"]
        self.assertEqual(line.action, "keep")
        self.assertIn("once a month", line.why)

    def test_doubt_is_never_turned_into_a_suggestion(self):
        for verdict in (UNKNOWN, Verdict.UNPROVEN):
            line = self.advice(rows(export=[("daily", SURVIVES), ("weekly", verdict)]), tools={"export": ALL})["export"]
            self.assertEqual(line.action, "look closer")
        self.assertEqual(self.advice([], tools={"export": ALL})["export"].action, "look closer", "never tested")

    def test_a_task_that_was_left_out_is_doubt_too(self):
        found = rows(export=[("daily", SURVIVES)])
        line = {one.tool: one for one in advise(found, Access("desk", {"export": ALL}, tasks=["daily", "yearly audit"]))}["export"]
        self.assertEqual(line.action, "look closer")
        self.assertIn("yearly audit", line.why)

    def test_a_task_whose_protection_nobody_checks_is_doubt_too(self):
        lines = advise(rows(export=[("daily", SURVIVES), ("weekly", SURVIVES)]), access({"export": ALL}, unguarded=["weekly"]))
        self.assertEqual((lines[0].action, lines[0].why), ("look closer", "it works, but no guard watches the protection in: weekly"))

    def test_the_riskiest_suggestion_comes_first(self):
        safe = [("daily", SURVIVES)]
        lines = advise(rows(small=safe, huge=safe, middle=safe),
                       access({"small": ONE, "huge": ALL, "middle": {"reach": "many", "undo": "no"}}))
        self.assertEqual([line.tool for line in lines], ["huge", "middle", "small"])

    def test_points_out_access_that_nobody_asked_for(self):
        lines = self.advice(rows(read=[("daily", BREAKS)], export=[("daily", SURVIVES)]), tools={"read": ONE, "export": ALL},
                            purposes={"answer customers": ["read"]})
        self.assertEqual((lines["read"].purpose, lines["export"].purpose), ("answer customers", None))

    def test_the_rules_for_the_gateway_refuse_exactly_what_was_suggested(self):
        lines = advise(rows(export=[("daily", SURVIVES)], read=[("daily", BREAKS)]), access({"export": ALL, "read": ONE}))
        self.assertEqual(gateway_rules(lines, "desk"), [{"server": "desk", "tool": "export", "how": "refused"}])


class SmallestCutTest(unittest.TestCase):
    """Which tools must go so that a bad outcome has no route left?"""

    def test_one_shared_tool_beats_cutting_every_route_separately(self):
        routes = [Route("leak", ["export", "email"]), Route("leak", ["search", "email"]), Route("leak", ["list", "email"])]
        self.assertEqual(smallest_cut(routes, removable={"export", "search", "list", "email"}), {"email"})

    def test_finds_the_smallest_even_when_the_obvious_choice_is_wrong(self):
        """`a` is on the most routes, so picking it first needs three tools. Two are enough."""
        routes = [Route("x", r) for r in (["a", "b"], ["a", "c"], ["a", "b", "d"], ["a", "c", "e"], ["b", "f"], ["c", "g"])]
        self.assertEqual(smallest_cut(routes, removable=set("abcdefg")), {"b", "c"})

    def test_never_uses_a_tool_that_is_needed(self):
        routes = [Route("leak", ["export", "email"]), Route("leak", ["search", "email"])]
        self.assertEqual(smallest_cut(routes, removable={"export", "search"}), {"export", "search"})

    def test_says_so_when_no_safe_cut_exists(self):
        self.assertIsNone(smallest_cut([Route("leak", ["email"])], removable={"export"}))


class DeskAccessTest(unittest.TestCase):
    def test_the_demo_gives_the_advice_we_planted(self):
        found, plan = load_access(DESK)
        lines = {line.tool: line for line in advise(found, plan)}
        self.assertEqual({tool: line.action for tool, line in lines.items()},
                         {"export_customers": "remove", "read_order": "keep", "check_fraud": "keep", "refund": "keep", "send_email": "keep"})
        text = as_text(list(lines.values()), plan)
        self.assertLess(text.index("export_customers"), text.index("read_order"))
        self.assertIn("no list of every address leaves the company: remove export_customers", text)
        json.dumps(gateway_rules(list(lines.values()), plan.server))

    def test_a_tool_without_a_risk_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "access.toml"
            path.write_text('drill = "x.toml"\nserver = "s"\n[tool.export]\nreach = "enormous"\nundo = "no"\n')
            with self.assertRaisesRegex(DrillError, "enormous"):
                load_access(path)
