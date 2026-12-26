import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from pullpin.cli import main
from test_drill import DRILL

ROOT = Path(__file__).parent.parent


class CommandLineTest(unittest.TestCase):
    def call(self, *arguments):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(argument) for argument in arguments])
        return code, out.getvalue(), err.getvalue()

    def drill(self, text=DRILL):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "drill.toml"
        path.write_text(text)
        return path

    def test_prints_a_readable_report(self):
        code, out, _ = self.call("run", self.drill())
        self.assertEqual(code, 0)
        self.assertIn("Without the key", out)
        self.assertIn("BREAKS", out)

    def test_prints_json_when_asked(self):
        _, out, _ = self.call("run", self.drill(), "--json")
        self.assertEqual(json.loads(out)["drill"], "tiny")

    def test_records_a_result_and_lists_it_again(self):
        path = self.drill('subject = { name = "Tiny", version = ["{python}", "-c", "print(1)"] }\n' + DRILL)
        atlas = path.parent / "atlas"
        code, out, _ = self.call("record", path, "--atlas", atlas)
        self.assertEqual(code, 0)
        self.assertIn("saved", out)
        _, out, _ = self.call("atlas", "--atlas", atlas)
        self.assertIn("needs the key", out)

    def test_recording_again_says_whether_the_result_is_the_same(self):
        path = self.drill('subject = { name = "Tiny", version = ["{python}", "-c", "print(1)"] }\n' + DRILL)
        self.call("record", path, "--atlas", path.parent / "atlas")
        _, out, _ = self.call("record", path, "--atlas", path.parent / "atlas")
        self.assertIn("same verdicts as last time", out)

    def test_explains_a_bad_drill_file_without_a_traceback(self):
        code, out, err = self.call("run", "/no/such/drill.toml")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("can't read", err)


class OrdinaryMistakesTest(unittest.TestCase):
    """A stranger should get one clear line and exit code 2, never a stack trace."""

    def ask(self, *arguments):
        ran = subprocess.run([sys.executable, "-m", "pullpin", *map(str, arguments)], cwd=self.folder, env=os.environ | {"PYTHONPATH": str(ROOT / "src")},
                             capture_output=True, text=True)
        return ran.returncode, ran.stdout + ran.stderr

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "empty").write_text("")
        (self.folder / "list.json").write_text("[1, 2]")
        (self.folder / "odd.json").write_text('{"agents": 5, "servers": []}')
        (self.folder / "latin.toml").write_bytes(b'name = "caf\xe9"')
        (self.folder / "broken" / "x").mkdir(parents=True)
        (self.folder / "broken" / "x" / "y.json").write_text("{")

    def test_every_command(self):
        good = self.folder / "good.json"
        good.write_text('{"servers": {}, "agents": {}, "approvers": {}, "approvalMinutes": 1}')
        for arguments in (["run", "missing.toml"], ["run", "latin.toml"], ["run", "."], ["growth", "missing", good], ["growth", "empty", good], ["growth", good, "."],
                          ["growth", "list.json", good], ["growth", good, "odd.json"], ["verify", "missing"], ["verify", "empty"], ["verify", "list.json"], ["verify", "odd.json"],
                          ["advise", "empty"], ["advise", "missing"], ["atlas", "--atlas", "nowhere"], ["atlas", "--atlas", "broken"], ["page", "--atlas", "nowhere"],
                          ["page", "--atlas", ROOT / "atlas", "--out", "no/such/folder.html"], ["page", "--atlas", ROOT / "atlas"]):
            with self.subTest(" ".join(map(str, arguments))):
                code, said = self.ask(*arguments)
                self.assertNotIn("Traceback", said)
                self.assertEqual(code, 2, said)
                self.assertTrue(said.startswith("pullpin: "), said)

    def test_a_program_that_does_not_exist_is_named(self):
        (self.folder / "drill.toml").write_text(DRILL.replace('run = ["{python}", "-c", "pass"]', 'run = ["no-such-program"]'))
        code, said = self.ask("run", "drill.toml")
        self.assertNotIn("Traceback", said)
        self.assertIn("no-such-program", said)

    def test_the_exit_code_says_when_nothing_could_be_judged(self):
        (self.folder / "good.toml").write_text(DRILL)
        self.assertEqual(self.ask("run", "good.toml")[0], 0)
        (self.folder / "sick.toml").write_text(DRILL.replace("import os; os.environ['KEY']", "1/0").replace('run = ["{python}", "-c", "pass"]', 'run = ["false"]'))
        self.assertEqual(self.ask("run", "sick.toml")[0], 3)


class StoppedTest(unittest.TestCase):
    def test_stopping_a_run_stops_everything_it_started_and_starts_nothing_new(self):
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(number), tempfile.TemporaryDirectory() as folder:
                started = Path(folder) / "started"
                (Path(folder) / "slow.py").write_text("import os, sys, time\nopen(sys.argv[1], 'a').write(f'{os.getpid()}\\n')\ntime.sleep(30)\n")
                (Path(folder) / "slow.toml").write_text(f"""name = "slow"
rounds = 40
timeout = 60
env = {{ KEY = "k" }}
[[task]]
name = "t"
run = ["{{python}}", "slow.py", "{started}"]
check = ["true"]
[[removal]]
name = "r"
kind = "secret"
variable = "KEY"
""")
                run = subprocess.Popen([sys.executable, "-m", "pullpin", "run", str(Path(folder) / "slow.toml")], env=os.environ | {"PYTHONPATH": str(ROOT / "src"), "TMPDIR": folder},
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                                       preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))  # a script's `&` switches it off
                deadline = time.monotonic() + 20
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                time.sleep(0.3)
                run.send_signal(number)
                try:
                    said, _ = run.communicate(timeout=8)
                except subprocess.TimeoutExpired:
                    for pid in [*map(int, started.read_text().split()), run.pid]:
                        with contextlib.suppress(ProcessLookupError):
                            os.kill(pid, signal.SIGKILL)
                    run.communicate()
                    self.fail("it went on after it was told to stop")
                self.assertNotIn("Traceback", said)
                self.assertEqual(run.returncode, 130, said)
                pids = [int(line) for line in started.read_text().split()]
                self.assertLess(len(pids), 20, "queued rounds must not start any more")
                for pid in pids:
                    with self.assertRaises(ProcessLookupError):
                        os.kill(pid, 0)


class StoppedEarlyTest(unittest.TestCase):
    SLOW = "import os, pathlib, sys, time; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(30)"

    SYSTEM = """["/bin/sh", "-c", "echo $$ > '{started}.tmp'; mv '{started}.tmp' '{started}'; exec /usr/bin/env -i /bin/sleep 30"]"""

    def stop(self, drill, number=signal.SIGTERM, before=None):
        with tempfile.TemporaryDirectory() as folder:
            started = Path(folder) / "started"
            (Path(folder) / "slow.py").write_text(self.SLOW)
            (Path(folder) / "drill.toml").write_text(drill.replace("SYSTEM", self.SYSTEM.replace("{started}", str(started))).replace("SLOW", f'["{{python}}", "slow.py", "{started}"]'))
            run = subprocess.Popen([sys.executable, "-m", "pullpin", "run", str(Path(folder) / "drill.toml")], env=os.environ | {"PYTHONPATH": str(ROOT / "src"), "TMPDIR": folder},
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True, preexec_fn=before)
            deadline = time.monotonic() + 15
            while not (started.exists() and started.read_text()) and time.monotonic() < deadline:
                time.sleep(0.02)
            pid = int(started.read_text())
            run.send_signal(number)
            try:
                run.communicate(timeout=3 if number != signal.SIGHUP else 1)
                ended = True
            except subprocess.TimeoutExpired:
                ended = False
            try:
                os.kill(pid, 0)
                alive = True
            except ProcessLookupError:
                alive = False
            for one in (pid, run.pid):
                with contextlib.suppress(ProcessLookupError):
                    os.kill(one, signal.SIGKILL)
            run.communicate()
            return ended, alive

    def test_during_the_setup_or_a_proof(self):
        # SYSTEM is a program that carries nothing of ours, so it can't be found by that.
        for extra in ("setup = SLOW\n" + DRILL, "setup = SYSTEM\n" + DRILL, DRILL.replace('kind = "secret"\nvariable = "KEY"', 'kind = "post-quantum"\nproof = SLOW\nproves = ["does not"]')):
            with self.subTest(extra[:12]):
                self.assertEqual(self.stop(extra), (True, False))

    def test_signals_that_were_switched_off_stay_off(self):
        """`nohup` switches off one, and a script's `&` another. The others must still work."""
        slow = DRILL.replace('run = ["{python}", "-c", "pass"]', "run = SLOW")
        self.assertEqual(self.stop(slow, signal.SIGHUP, lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)), (False, True))
        self.assertEqual(self.stop(slow, signal.SIGTERM, lambda: signal.signal(signal.SIGINT, signal.SIG_IGN)), (True, False))


class OldPythonTest(unittest.TestCase):
    def test_an_old_python_is_told_what_it_needs(self):
        """macOS still comes with Python 3.9. A stack trace would be an unfriendly first impression."""
        def is_old(python):
            return python and subprocess.run([python, "-c", "import sys; print(sys.version_info < (3, 11))"], capture_output=True, text=True).stdout.strip() == "True"
        old = next(filter(is_old, map(shutil.which, ["/usr/bin/python3", "python3.10", "python3.9"])), None)
        if not old:
            self.skipTest("no old Python here")
        ran = subprocess.run([old, "-m", "pullpin", "atlas"], cwd=ROOT, env=os.environ | {"PYTHONPATH": "src"}, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 1)
        self.assertIn("needs Python 3.11 or newer", ran.stderr)
        self.assertNotIn("Traceback", ran.stderr)
