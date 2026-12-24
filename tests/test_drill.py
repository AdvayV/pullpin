import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pullpin.drill import DrillError, load_drill, run_drill
from pullpin.model import Finding, Verdict
from pullpin.report import Row, as_json, as_text

DRILL = """
name = "tiny"
rounds = 2
env = { KEY = "k" }

[[task]]
name = "needs the key"
run = ["{python}", "-c", "import os; os.environ['KEY']"]
check = ["{python}", "-c", "pass"]

[[task]]
name = "does not"
run = ["{python}", "-c", "pass"]
check = ["{python}", "-c", "pass"]

[[removal]]
name = "the key"
kind = "secret"
variable = "KEY"
"""


class DrillTest(unittest.TestCase):
    def write(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "drill.toml"
        path.write_text(text)
        return path

    def verdicts(self, text):
        return {row.task: row.finding.verdict for row in run_drill(load_drill(self.write(text)))}

    def test_judges_every_task_against_every_removal(self):
        self.assertEqual(self.verdicts(DRILL), {"needs the key": Verdict.BREAKS, "does not": Verdict.SURVIVES})

    def test_setup_runs_once_and_its_files_reach_every_run(self):
        text = DRILL.replace('rounds = 2', '''rounds = 2
setup = ["{python}", "-c", "import os; open(os.environ['PULLPIN_SHARED'] + '/made', 'x')"]''').replace(
            '''name = "does not"
run = ["{python}", "-c", "pass"]''', '''name = "does not"
run = ["{python}", "-c", "import os; open(os.environ['PULLPIN_SHARED'] + '/made')"]''')
        self.assertEqual(self.verdicts(text)["does not"], Verdict.SURVIVES)

    def test_a_failing_setup_stops_the_drill(self):
        path = self.write(DRILL.replace("rounds = 2", '''setup = ["{python}", "-c", "raise SystemExit('no openssl')"]'''))
        with self.assertRaisesRegex(DrillError, "no openssl"):
            run_drill(load_drill(path))

    def test_a_drill_file_can_ask_what_if(self):
        asks = """what_if = [["{python}", "-c", "import os, sys; sys.exit(0 if 'KEY' in os.environ else 3)"]]\n\n[[removal]]"""
        self.assertEqual(self.verdicts(DRILL.replace("[[removal]]", asks))["does not"], Verdict.FAILS_OPEN)

    def test_a_misspelled_field_is_refused_because_the_guard_would_silently_never_run(self):
        with self.assertRaisesRegex(DrillError, "gaurds"):
            load_drill(self.write(DRILL.replace("[[removal]]", 'gaurds = [["false"]]\n\n[[removal]]')))

    def test_tasks_that_a_removal_cannot_touch_are_left_out(self):
        """Running them would only cost time, and with a real agent also money."""
        self.assertEqual(self.verdicts(DRILL + 'applies_to = ["needs the key"]\n'), {"needs the key": Verdict.BREAKS})

    def test_a_removal_from_a_service_concerns_every_task(self):
        ready = "import os, pathlib, time; pathlib.Path(os.environ['PULLPIN_WORLD'], 'up').touch(); time.sleep(60)"
        service = f'[[service]]\nname = "db"\ncommand = ["{{python}}", "-c", "{ready}"]\nready = "up"\n\n[[removal]]'
        self.assertEqual(self.verdicts(DRILL.replace("[[removal]]", service) + 'applies_to = ["db"]\n').keys(), {"needs the key", "does not"})

    def test_removing_a_variable_that_was_never_set_is_refused(self):
        """It would change nothing, and everything would seem to survive without it."""
        with self.assertRaisesRegex(DrillError, "KYE"):
            run_drill(load_drill(self.write(DRILL.replace('variable = "KEY"', 'variable = "KYE"'))))

    def test_a_variable_may_belong_to_just_one_service(self):
        service = '[[service]]\nname = "db"\nenv = { MINE = "m" }\ncommand = ["{python}", "-c", "import os, pathlib, time; pathlib.Path(os.environ[\'PULLPIN_WORLD\'], \'up\').touch(); time.sleep(60)"]\nready = "up"\n\n[[removal]]'
        text = DRILL.replace("[[removal]]", service).replace('variable = "KEY"', 'variable = "MINE"')
        self.assertEqual(set(self.verdicts(text).values()), {Verdict.SURVIVES})

    def test_two_things_with_one_name_are_refused_because_one_would_never_be_tested(self):
        again = DRILL[DRILL.index("[[removal]]"):]
        for text in (DRILL + again, DRILL.replace('name = "does not"', 'name = "needs the key"')):
            with self.assertRaisesRegex(DrillError, "twice"):
                load_drill(self.write(text))

    def test_values_of_the_wrong_kind_are_refused(self):
        limit = DRILL.replace('kind = "secret"\nvariable = "KEY"', 'kind = "limit"\nserver = "s"\ntool = "t"\ninput = "i"\nHERE')
        for wrong, text in {
            "rounds": DRILL.replace("rounds = 2", "rounds = 0"),
            "random": 'random = "yes"\n' + DRILL,
            "timeout": 'timeout = "10"\n' + DRILL,
            "env": DRILL.replace('env = { KEY = "k" }', "env = { KEY = 1 }"),
            "what_if": DRILL.replace("[[removal]]", 'what_if = ""\n\n[[removal]]'),
            "guards": DRILL.replace("[[removal]]", 'guards = ["true"]\n\n[[removal]]'),
            "check": DRILL.replace("[[removal]]", '[[task]]\nname = "x"\nrun = ["x"]\ncheck = []\n\n[[removal]]'),
            "applies_to": DRILL + "applies_to = []\n",
            "most": limit.replace("HERE", 'most = "50"'),
            "only": limit.replace("HERE", 'only = "boss@acme.example"'),
            "task": 'task = []\n' + DRILL[:DRILL.index("[[task]]")] + DRILL[DRILL.index("[[removal]]"):],
        }.items():
            with self.subTest(wrong), self.assertRaisesRegex(DrillError, wrong):
                load_drill(self.write(text))

    def test_a_variable_must_be_set_for_something_the_removal_covers(self):
        """Only the service has MINE, and the removal only covers a task: nothing would be taken away."""
        service = '[[service]]\nname = "db"\nenv = { MINE = "m" }\ncommand = ["x"]\nready = "up"\n\n[[removal]]'
        text = DRILL.replace("[[removal]]", service).replace('variable = "KEY"', 'variable = "MINE"\napplies_to = ["does not"]')
        with self.assertRaisesRegex(DrillError, "MINE"):
            run_drill(load_drill(self.write(text)))

    def test_your_own_shell_does_not_change_the_result(self):
        """The same drill must say the same thing on every computer."""
        text = DRILL.replace("os.environ['KEY']", "os.environ['KEY'] if 'FROM_MY_SHELL' in os.environ else os.environ['KEY'] + os.environ['HOME'] + os.environ['PATH']")
        text = text.replace('"import os; ', '"import os; assert \'FROM_MY_SHELL\' not in os.environ; ')
        with mock.patch.dict(os.environ, {"FROM_MY_SHELL": "x"}):
            self.assertEqual(self.verdicts(text)["does not"], Verdict.SURVIVES)
            self.assertEqual(self.verdicts(text)["needs the key"], Verdict.BREAKS)
            passed_on = 'inherit = ["FROM_MY_SHELL"]\n' + DRILL.replace('variable = "KEY"', 'variable = "FROM_MY_SHELL"').replace("os.environ['KEY']", "os.environ['FROM_MY_SHELL']")
            self.assertEqual(self.verdicts(passed_on)["needs the key"], Verdict.BREAKS)
        with self.assertRaisesRegex(DrillError, "FROM_MY_SHELL"):
            run_drill(load_drill(self.write('inherit = ["FROM_MY_SHELL"]\n' + DRILL)))

    def test_says_when_nobody_could_tell_whether_it_was_bypassed(self):
        text = DRILL.replace('name = "the key"', 'name = "the key"\nprevents = ["{python}", "-c", "1/0"]')
        [row] = [row for row in run_drill(load_drill(self.write(text))) if row.task == "needs the key"]
        self.assertNotIn("never bypassed", row.finding.reason)
        self.assertIn("couldn't tell", row.finding.reason)

    def test_misspelled_fields_are_refused_everywhere(self):
        service = '[[service]]\nname = "db"\ncommand = ["x"]\nready = "up"\nenvv = {}\n\n[[removal]]'
        for wrong, text in {
            "randon": 'randon = true\n' + DRILL,
            "envv": DRILL.replace("[[removal]]", service),
            "prevent": DRILL + 'prevent = ["x"]\n',
            "aplies_to": DRILL + 'aplies_to = ["needs the key"]\n',
        }.items():
            with self.subTest(wrong), self.assertRaisesRegex(DrillError, wrong):
                load_drill(self.write(text))

    def test_a_misspelled_name_is_refused_because_the_removal_would_silently_do_nothing(self):
        with self.assertRaisesRegex(DrillError, "nedes the key"):
            load_drill(self.write(DRILL + 'applies_to = ["nedes the key"]\n'))

    def test_a_removal_that_names_a_missing_file_stops_the_drill(self):
        text = DRILL + '\n[[removal]]\nname = "typo"\nkind = "file"\npath = "kee.pem"\n'
        with self.assertRaisesRegex(DrillError, "kee.pem"):
            run_drill(load_drill(self.write(text)))

    def test_a_missing_field_is_named(self):
        with self.assertRaisesRegex(DrillError, "check"):
            load_drill(self.write(DRILL.replace('check = ["{python}", "-c", "pass"]', "", 1)))


class ReportTest(unittest.TestCase):
    ROWS = [
        Row("RSA", "show the catalogue", Finding(Verdict.SURVIVES, "every run still worked", 3, 3)),
        Row("RSA", "nightly backup", Finding(Verdict.FAILS_OPEN, "sent in the clear", 2, 3)),
    ]

    def test_text_puts_the_worst_first_with_its_count(self):
        text = as_text("shop", self.ROWS)
        self.assertLess(text.index("nightly backup"), text.index("show the catalogue"))
        self.assertIn("2/3", text)
        self.assertIn("sent in the clear", text)

    def test_json_can_be_read_back(self):
        data = json.loads(as_json("shop", self.ROWS))
        self.assertEqual(data["drill"], "shop")
        self.assertEqual(data["findings"][0], {
            "removal": "RSA", "task": "nightly backup", "verdict": "FAILS OPEN",
            "reason": "sent in the clear", "hits": 2, "runs": 3})
