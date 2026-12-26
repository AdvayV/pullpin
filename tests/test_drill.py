import json
import os
import signal
import subprocess
import tempfile
import time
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

    def test_a_seal_that_the_system_forbids_stops_the_drill(self):
        """Ubuntu may forbid it. Every sealed program would then look broken, for a reason that has nothing to do with it."""
        sealed = DRILL.replace('name = "does not"\n', 'name = "does not"\nsealed = true\n')
        self.assertEqual(self.verdicts(sealed)["does not"], Verdict.SURVIVES)
        for broken, why in ((["sh", "-c", "echo not permitted >&2; exit 1"], "not permitted"), (["no-such-program"], "no-such-program")):
            with self.subTest(why), mock.patch("pullpin.runner.sealed", lambda command: broken):
                with self.assertRaisesRegex(DrillError, f"sealed.*{why}"):
                    run_drill(load_drill(self.write(sealed)))
                self.assertEqual(self.verdicts(DRILL)["does not"], Verdict.SURVIVES, "a drill without a seal doesn't need one")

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

    def test_breaks_says_how_often_a_guard_had_nothing_to_look_at(self):
        sent = "os.environ['PULLPIN_WORLD'] + '/sent'"
        text = DRILL.replace("os.environ['KEY']\"]", f"os.environ['KEY']; open({sent}, 'x')\"]\nguards = [[\"{{python}}\", \"-c\", \"import os; raise SystemExit(0 if os.path.exists({sent}) else 76)\"]]")
        [row] = [row for row in run_drill(load_drill(self.write(text))) if row.task == "needs the key"]
        self.assertEqual(row.finding.verdict, Verdict.BREAKS, row.finding.reason)
        self.assertTrue(row.finding.reason.endswith("; in 2 of 2 runs a guard had nothing to look at"), row.finding.reason)

    def test_says_when_nobody_could_tell_whether_it_was_bypassed(self):
        text = DRILL.replace('name = "the key"', 'name = "the key"\nprevents = ["{python}", "-c", "1/0"]')
        [row] = [row for row in run_drill(load_drill(self.write(text))) if row.task == "needs the key"]
        self.assertEqual(row.finding.verdict, Verdict.UNKNOWN)
        self.assertIn("ZeroDivisionError", row.finding.reason)

    def test_a_silent_failure_also_says_that_a_bypass_could_not_be_checked(self):
        made = "os.environ['PULLPIN_WORLD'] + '/made'"
        text = DRILL.replace("import os; os.environ['KEY']\"]\ncheck = [\"{python}\", \"-c\", \"pass\"]", f"import os; 'KEY' in os.environ and open({made}, 'x')\"]\ncheck = [\"{{python}}\", \"-c\", \"import os; raise SystemExit(0 if os.path.exists({made}) else 3)\"]")
        text = text.replace('name = "the key"', 'name = "the key"\nprevents = ["{python}", "-c", "1/0"]')
        [row] = [row for row in run_drill(load_drill(self.write(text))) if row.task == "needs the key"]
        self.assertEqual(row.finding.verdict, Verdict.FAILS_SILENTLY, row.finding.reason)
        self.assertIn("couldn't tell whether it was bypassed in 2 of 2 runs", row.finding.reason)
        self.assertNotIn("never bypassed", row.finding.reason)

    def test_ctrl_c_while_a_program_is_just_starting_does_not_leave_it_behind(self):
        """Then nobody holds the new program yet: the call that starts it never returns."""
        class Interrupted(subprocess.Popen):
            def __init__(self, command, **how):
                super().__init__(command, **how)
                if "slow" in command:
                    started.append(self)
                    raise KeyboardInterrupt

        slow = """["{python}", "-c", "import time; time.sleep(30)", "slow"]"""
        for text in (f"setup = {slow}\n{DRILL}", DRILL.replace('kind = "secret"\nvariable = "KEY"', f'kind = "post-quantum"\nproof = {slow}\nproves = ["does not"]')):
            started, before = [], time.monotonic()
            with self.subTest(text[:5]), mock.patch("pullpin.runner.subprocess.Popen", Interrupted), self.assertRaises(KeyboardInterrupt):
                run_drill(load_drill(self.write(text)))
            [program] = started
            try:
                self.assertIsNotNone(program.wait(timeout=3))
                self.assertLess(time.monotonic() - before, 4, "it had ended, but we went on waiting for it")
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait()
                self.fail("it was left running")

    def test_ctrl_c_while_a_program_of_the_system_is_just_starting(self):
        """A program that carries nothing of ours can't be found again if nobody holds it. (macOS hides what its own programs carry.)"""
        system = ["/usr/bin/env", "-i", "/bin/sleep", "31"]
        started = []

        class Interrupted(subprocess.Popen):
            def __init__(self, command, **how):
                super().__init__(command, **how)
                if command == system:
                    started.append(self)
                    time.sleep(0.1)  # until it is the bare program
                    os.kill(os.getpid(), signal.SIGINT)  # a real one, before the caller holds this program
                    time.sleep(0.1)

        for number in range(3):
            with mock.patch("pullpin.runner.subprocess.Popen", Interrupted), self.assertRaises(KeyboardInterrupt):
                run_drill(load_drill(self.write(f"setup = {json.dumps(system)}\n{DRILL}")))
            program = started.pop()
            try:
                self.assertIsNotNone(program.poll(), "it was left running")
            finally:
                if program.poll() is None:
                    program.kill()
                    program.wait()
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)  # and Ctrl-C works as before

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

    def test_a_proof_only_speaks_for_the_programs_it_names(self):
        """The proof runs on one program. Another one may ignore the switch, and then it only seems to survive."""
        proof = """proof = ["{python}", "-c", "import os, sys; sys.exit('OPENSSL_CONF' in os.environ)"]"""
        text = DRILL.replace('kind = "secret"\nvariable = "KEY"', f'kind = "post-quantum"\n{proof}\nproves = ["does not"]')
        self.assertEqual(self.verdicts(text), {"needs the key": Verdict.UNPROVEN, "does not": Verdict.SURVIVES})
        with self.assertRaisesRegex(DrillError, "proves"):
            self.verdicts(text.replace('proves = ["does not"]', ""))
        for wrong in ("proof = []", 'proves = ["someone else"]'):
            with self.assertRaises(DrillError):
                self.verdicts(text.replace(proof if wrong.startswith("proof ") else 'proves = ["does not"]', wrong))
        alone = text.replace("proves =", 'applies_to = ["does not"]\nproves =')
        self.assertEqual(self.verdicts(alone), {"does not": Verdict.SURVIVES})
        with self.assertRaisesRegex(DrillError, "proves"):  # with one program it is just as easy to prove something about another
            self.verdicts(alone.replace('proves = ["does not"]', ""))
        with self.assertRaisesRegex(DrillError, "proof"):
            self.verdicts(alone.replace(proof, ""))

    def test_a_proof_for_a_server_speaks_for_the_tasks_that_keep_everything(self):
        proof = """proof = ["{python}", "-c", "import os, sys; sys.exit('OPENSSL_CONF' in os.environ)"]\nproves = ["server"]"""
        service = """
[[service]]
name = "server"
command = ["{python}", "-c", "import os, time; open(os.environ['PULLPIN_WORLD'] + '/up', 'w'); time.sleep(60)"]
ready = "up"
"""
        text = DRILL.replace('kind = "secret"\nvariable = "KEY"', f'kind = "post-quantum"\n{proof}') + service
        self.assertEqual(self.verdicts(text)["does not"], Verdict.UNPROVEN)  # the task may have ignored it
        self.assertEqual(self.verdicts(text.replace('proves = ', 'applies_to = ["server"]\nproves = '))["does not"], Verdict.SURVIVES)

    def test_without_a_guard_it_says_that_nobody_looked(self):
        [row] = [row for row in run_drill(load_drill(self.write(DRILL))) if row.task == "does not"]
        self.assertNotIn("worked and stayed protected", row.finding.reason)
        self.assertIn("no guards", row.finding.reason)
        guarded = DRILL.replace('name = "does not"', 'name = "does not"\nguards = [["{python}", "-c", "pass"]]')
        [row] = [row for row in run_drill(load_drill(self.write(guarded))) if row.task == "does not"]
        self.assertIn("worked and stayed protected", row.finding.reason)

    def test_a_removal_that_lacks_something_is_named_too(self):
        for old, new, words in (('kind = "secret"\n', "", "kind"), ('variable = "KEY"', "", "variable"), ('kind = "secret"\nvariable = "KEY"', 'kind = "tool"', "server"),
                                ('kind = "secret"\nvariable = "KEY"', 'kind = "tls-signature"', "algorithm")):
            with self.subTest(new or f"no {words}"), self.assertRaisesRegex(DrillError, f"the key.*{words}"):
                self.verdicts(DRILL.replace(old, new))
        for wrong in ('subject = { name = "x" }', 'subject = { version = ["true"] }', 'subject = { name = "x", version = "1.0" }'):
            with self.subTest(wrong), self.assertRaisesRegex(DrillError, "subject"):
                load_drill(self.write(f"{wrong}\n{DRILL}"))
        for wrong in ('task = [1]\nremoval = [{ name = "k", kind = "secret", variable = "KEY" }]', 'task = "x"', "task = []"):
            with self.subTest(wrong), self.assertRaises(DrillError):
                load_drill(self.write(f'name = "x"\n{wrong}'))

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
