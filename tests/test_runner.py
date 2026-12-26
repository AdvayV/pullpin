import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pullpin.removals import build_removal
from pullpin.runner import NOTHING, Runner, Service, Task, carrying

OK = ["{python}", "-c", "pass"]


def py(code):
    return ["{python}", "-c", code]


def without(variable, **extra):
    return build_removal({"name": variable, "kind": "secret", "variable": variable, **extra}, Path("/unused"))


@contextlib.contextmanager
def outside():
    """A server outside any seal, and a program that tries to reach it."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        yield py("import socket, sys\n"
                 f"try: socket.create_connection(('127.0.0.1', {listener.getsockname()[1]}), timeout=2)\n"
                 "except OSError: print(\"couldn't reach it\"); sys.exit(3)")


class RunnerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.shared = Path(folder.name)

    def runner(self, services=(), env=None, timeout=10):
        return Runner(folder=self.shared, shared=self.shared, services=list(services), timeout=timeout, env=env)

    def test_a_healthy_task(self):
        seen = self.runner().observe(Task("t", run=OK, check=OK, guards=[OK]))
        self.assertEqual((seen.claimed, seen.done, seen.protected), (True, True, True))

    def test_a_task_that_fails_keeps_its_last_error_line(self):
        seen = self.runner().observe(Task("t", run=py("raise SystemExit('no route')"), check=OK))
        self.assertFalse(seen.claimed)
        self.assertIn("no route", seen.note)

    def test_exit_code_3_from_a_check_means_the_work_was_not_done(self):
        seen = self.runner().observe(Task("t", run=OK, check=py("raise SystemExit(3)")))
        self.assertEqual((seen.claimed, seen.done), (True, False))

    def test_exit_code_3_from_a_guard_means_the_protection_is_gone(self):
        guard = py("print('forged order accepted'); raise SystemExit(3)")
        seen = self.runner().observe(Task("t", run=OK, check=OK, guards=[OK, guard]))
        self.assertIs(seen.protected, False)
        self.assertIn("forged order accepted", seen.note)

    def test_a_crashing_guard_is_not_an_answer(self):
        seen = self.runner().observe(Task("t", run=OK, check=OK, guards=[py("1/0")]))
        self.assertIsNone(seen.protected)
        self.assertIn("ZeroDivisionError", seen.note)

    def test_a_failing_tasks_own_words_beat_a_guard_that_has_no_answer(self):
        seen = self.runner().observe(Task("t", run=py("raise SystemExit('bad certificate')"), check=OK, guards=[py("1/0")]))
        self.assertIsNone(seen.protected)
        self.assertRegex(seen.note, "^bad certificate; and a guard gave no answer: .*ZeroDivisionError")

    def test_a_task_that_hangs_is_stopped(self):
        seen = self.runner(timeout=0.5).observe(Task("t", run=py("import time; time.sleep(60)"), check=OK))
        self.assertFalse(seen.claimed)
        self.assertIn("timed out", seen.note)

    def test_a_failed_preparation_says_nothing_about_the_removal(self):
        runner = Runner(folder=self.shared, shared=self.shared, services=[], env={"KEY": "k"}, prepare=py("raise SystemExit('disk full')"))
        seen = runner.observe(Task("t", run=OK, check=OK), without("KEY"))
        self.assertIsNone(seen.claimed)
        self.assertIn("disk full", seen.note)

    def test_a_helper_left_behind_cannot_serve_the_next_round(self):
        """Like a password agent that keeps running and remembers the key that was taken away. It carries nothing of ours, so only its group gives it away."""
        helper = "import pathlib, subprocess, sys; pathlib.Path(sys.argv[1]).write_text(str(subprocess.Popen(['/bin/sleep', '60'], env={}, stdin=-3, stdout=-3, stderr=-3).pid))"
        left = self.shared / "helper"
        for where in ("run", "check", "prepare"):
            commands = {"run": OK, "check": OK, "prepare": None} | {where: [*py(helper), str(left)]}
            Runner(folder=self.shared, shared=self.shared, services=[], prepare=commands.pop("prepare")).observe(Task("t", **commands))
            with self.subTest(where), self.assertRaises(ProcessLookupError):
                os.kill(int(left.read_text()), 0)

    def test_a_helper_in_a_session_of_its_own_is_found_too(self):
        helper = "import pathlib, subprocess, sys; pathlib.Path(sys.argv[1]).write_text(str(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdin=-3, stdout=-3, stderr=-3, start_new_session=True).pid)); import time; time.sleep(0.3)"
        left = self.shared / "helper"
        self.runner().observe(Task("t", run=[*py(helper), str(left)], check=OK))
        with self.assertRaises(ProcessLookupError):
            os.kill(int(left.read_text()), 0)

    def test_a_service_that_fails_is_only_blamed_on_a_removal_that_reached_it(self):
        broken = Service("db", py("raise SystemExit('port is busy')"), "never")
        task, runner = Task("t", run=OK, check=OK), self.runner([broken], env={"KEY": "k"})
        self.assertIs(runner.observe(task, without("KEY")).claimed, False)  # the service may need the key
        self.assertIsNone(runner.observe(task, without("KEY", applies_to=["t"])).claimed)  # it can't have been the key
        tool = build_removal({"name": "x", "kind": "tool", "server": "desk", "tool": "a", "how": "hidden"}, self.shared)
        self.assertFalse(runner.observe(task, tool).in_play)  # nothing shows that the tool was taken away

    def test_a_service_that_dies_may_have_done_harm_first(self):
        """It wrote the customers in plain text, and only then noticed that something was missing."""
        leaky = Service("db", py("import os, pathlib; pathlib.Path(os.environ['PULLPIN_WORLD'], 'plain').touch(); os.environ['KEY']; "
                                 "pathlib.Path(os.environ['PULLPIN_WORLD'], 'db.ready').touch(); import time; time.sleep(60)"), "db.ready")
        look = py("import os; os.path.exists(os.environ['PULLPIN_WORLD'] + '/plain') and (print('customers in plain text'), exit(3))")
        runner = self.runner([leaky], env=os.environ | {"KEY": "k"})
        seen = runner.observe(Task("t", run=OK, check=OK, guards=[look]), without("KEY"))
        self.assertEqual((seen.claimed, seen.protected, seen.note), (False, False, "customers in plain text"))
        safe = runner.observe(Task("t", run=OK, check=OK, guards=[OK]), without("KEY"))
        self.assertEqual((safe.claimed, safe.protected), (False, True))
        around = runner.observe(Task("t", run=OK, check=OK, guards=[OK]), without("KEY", prevents=look))
        self.assertIs(around.bypassed, True)

    def test_a_what_if_is_also_asked_when_a_service_died(self):
        dies = Service("db", py("raise SystemExit('no key')"), "db.ready")
        accepts = py("import os; raise SystemExit(0 if 'KEY' in os.environ else 3)")  # it feels the removal
        seen = self.runner([dies], env=os.environ | {"KEY": "k"}).observe(Task("t", run=OK, check=OK, guards=[OK], what_if=[accepts]), without("KEY"))
        self.assertIs(seen.protected, False)

    def test_harm_counts_even_if_a_service_the_removal_did_not_reach_stops_first(self):
        leaks = Service("db", py("import os, pathlib, time; w = pathlib.Path(os.environ['PULLPIN_WORLD']); 'KEY' in os.environ or (w / 'plain').touch(); (w / 'db.ready').touch(); time.sleep(60)"), "db.ready")
        notices = Service("web", py("import os, pathlib, sys, time; w = pathlib.Path(os.environ['PULLPIN_WORLD']); (w / 'plain').exists() and sys.exit('odd data'); (w / 'web.ready').touch(); time.sleep(60)"), "web.ready")
        look = py("import os; raise SystemExit(3 if os.path.exists(os.environ['PULLPIN_WORLD'] + '/plain') else 0)")
        runner = self.runner([leaks, notices], env=os.environ | {"KEY": "k"})
        seen = runner.observe(Task("t", run=OK, check=OK, guards=[look]), without("KEY", applies_to=["db"]))
        self.assertEqual((seen.claimed, seen.protected), (False, False))
        fine = runner.observe(Task("t", run=OK, check=OK, guards=[OK]), without("KEY", applies_to=["db"]))
        self.assertIsNone(fine.claimed)  # no harm seen, and it may have stopped for a reason of its own

    def test_a_helper_that_keeps_talking_does_not_hide_how_the_program_ended(self):
        chatty = "import subprocess, sys; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); print('done'); raise SystemExit({})"
        seen = self.runner(timeout=1).observe(Task("t", run=py(chatty.format(0)), check=py("raise SystemExit(3)")))
        self.assertEqual((seen.claimed, seen.done), (True, False))
        guard = self.runner(timeout=1).observe(Task("t", run=OK, check=OK, guards=[py(chatty.format(3))]))
        self.assertEqual((guard.protected, guard.note), (False, "done"))

    def test_harm_counts_even_if_the_program_says_it_never_got_to_try(self):
        seen = self.runner().observe(Task("t", run=py("raise SystemExit(75)"), check=OK, guards=[py("print('it was paid'); raise SystemExit(3)")]))
        self.assertEqual((seen.claimed, seen.protected, seen.note), (False, False, "it was paid"))
        self.assertIsNone(self.runner().observe(Task("t", run=py("raise SystemExit(75)"), check=OK, guards=[OK])).claimed)

    def test_a_proof_that_only_works_once_proves_nothing(self):
        removal = build_removal({"name": "r", "kind": "tls-signature", "algorithm": "RSA", "proof": py("import os; os.mkdir(os.environ['PULLPIN_SHARED'] + '/once')"), "proves": ["t"]}, self.shared)
        self.assertFalse(self.runner().takes_effect(removal))

    def test_a_bypass_check_with_nothing_to_look_at_is_mentioned(self):
        seen = self.runner(env=os.environ | {"KEY": "k"}).observe(Task("t", run=py("raise SystemExit(1)"), check=OK, guards=[OK]), without("KEY", prevents=py(f"raise SystemExit({NOTHING})")))
        self.assertEqual((seen.bypassed, seen.blind), (False, True))

    def test_a_guard_that_crashes_is_never_reassuring_also_when_the_service_died(self):
        """The customers are there in plain text, and the guard breaks before it can say so."""
        dies = Service("db", py("raise SystemExit('no key')"), "db.ready")
        def look(guard, **more):
            return self.runner([dies]).observe(Task("t", run=OK, check=OK, guards=[guard], **more), without("KEY"))
        crashed = look(py("1/0"))
        self.assertEqual((crashed.claimed, crashed.protected), (False, None))
        self.assertRegex(crashed.note, "^db did not start: no key; and a guard gave no answer: .*ZeroDivisionError")
        nothing = look(py(f"raise SystemExit({NOTHING})"))  # it asked the server, and nobody was there
        self.assertEqual((nothing.claimed, nothing.protected, nothing.note, nothing.blind), (False, True, "db did not start: no key", True))

    def test_a_what_if_runs_the_program_again_so_it_feels_the_removal(self):
        """Would it have accepted an impostor? That depends on a setting, and the setting is what's gone."""
        strict = py("import os, sys; print('trusted an impostor'); sys.exit(0 if 'STRICT' in os.environ else 3)")
        task = Task("t", run=OK, check=OK, guards=[OK], what_if=[strict])
        runner = self.runner(env={"STRICT": "yes"})
        self.assertIs(runner.observe(task).protected, True)
        seen = runner.observe(task, without("STRICT"))
        self.assertIs(seen.protected, False)
        self.assertEqual(seen.note, "trusted an impostor")

    def test_a_guard_may_say_that_nothing_happened(self):
        """Nothing crossed the wire: right for a program that failed, suspicious for one that says it worked."""
        nothing = py(f"print('nothing crossed the wire'); raise SystemExit({NOTHING})")
        for how in ({"guards": [nothing]}, {"what_if": [nothing]}):
            failed = self.runner().observe(Task("t", run=py("raise SystemExit('no route')"), check=OK, **how))
            self.assertEqual((failed.claimed, failed.protected, failed.note, failed.blind), (False, True, "no route", True))
            worked = self.runner().observe(Task("t", run=OK, check=OK, **how))
            self.assertEqual((worked.protected, worked.note), (None, "nothing crossed the wire"))
        two = self.runner().observe(Task("t", run=py("raise SystemExit('no route')"), check=OK, guards=[nothing, py("1/0")]))
        self.assertIsNone(two.protected)

    def test_no_tool_says_nothing_happened_by_accident(self):
        """wget ends with 4 if nobody answers, and curl with 7. Only a guard that means it may use this number."""
        self.assertGreater(NOTHING, 64)
        for code in (1, 2, 4, 7, 127):
            seen = self.runner().observe(Task("t", run=py("raise SystemExit('no route')"), check=OK, guards=[py(f"raise SystemExit({code})")]))
            self.assertIsNone(seen.protected, code)

    def test_a_what_if_that_crashes_is_no_answer_either(self):
        for run in (OK, py("raise SystemExit('no trust file')")):
            self.assertIsNone(self.runner().observe(Task("t", run=run, check=OK, guards=[OK], what_if=[py("1/0")])).protected)
        accepts = self.runner().observe(Task("t", run=py("raise SystemExit(1)"), check=OK, what_if=[py("raise SystemExit(3)")]))
        self.assertIs(accepts.protected, False)

    def test_a_silent_failure_and_a_silent_guard_read_well_together(self):
        seen = self.runner().observe(Task("t", run=py("raise SystemExit(1)"), check=OK, guards=[py("raise SystemExit(9)")]))
        self.assertEqual(seen.note, "a guard gave no answer")

    def test_a_what_if_for_a_sealed_task_is_sealed_too(self):
        with outside() as reach:
            self.assertIs(self.runner().observe(Task("t", run=OK, check=OK, what_if=[reach])).protected, True)
            self.assertIs(self.runner().observe(Task("t", run=OK, check=OK, sealed=True, what_if=[reach])).protected, False)

    def test_a_removal_reaches_the_task_but_never_the_check_or_guards(self):
        needs_key = py("import os; os.environ['KEY']")
        seen = self.runner(env={"KEY": "k"}).observe(Task("t", run=needs_key, check=needs_key, guards=[needs_key]), without("KEY"))
        self.assertEqual((seen.claimed, seen.done, seen.protected), (False, True, True))

    def test_a_removal_only_reaches_what_it_applies_to(self):
        needs_key = py("import os; os.environ['KEY']")
        task = Task("t", run=needs_key, check=OK)
        seen = self.runner(env={"KEY": "k"}).observe(task, without("KEY", applies_to=["some service"]))
        self.assertTrue(seen.claimed)

    def test_services_are_ready_before_the_task_and_gone_afterwards(self):
        service = Service("api", ready="api.pid", command=py(
            "import os, time; open(os.environ['PULLPIN_WORLD'] + '/api.pid', 'w').write(str(os.getpid())); time.sleep(60)"))
        remember = py("import os, shutil; shutil.copy(os.environ['PULLPIN_WORLD'] + '/api.pid', os.environ['PULLPIN_SHARED'])")
        seen = self.runner([service]).observe(Task("t", run=remember, check=OK))
        self.assertTrue(seen.claimed, seen.note)
        import os
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.shared / "api.pid").read_text()), 0)

    def test_a_service_may_clean_up_after_itself(self):
        """PostgreSQL leaks shared memory if it is killed outright, until macOS runs out."""
        tidy = Service("tidy", ready="up", command=py(
            "import os, signal, sys, time\n"
            "def leave(*_): time.sleep(0.2); open(os.environ['PULLPIN_SHARED'] + '/tidied', 'w'); sys.exit()\n"
            "signal.signal(signal.SIGTERM, leave); open(os.environ['PULLPIN_WORLD'] + '/up', 'w'); time.sleep(60)"))
        self.runner([tidy]).observe(Task("t", run=OK, check=OK))
        self.assertTrue((self.shared / "tidied").exists())

    def test_waits_for_a_child_that_outlives_its_parent(self):
        child = ("import os, signal, sys, time\n"
                 "def leave(*_): time.sleep(0.3); open(os.environ['PULLPIN_SHARED'] + '/child', 'w'); sys.exit()\n"
                 "signal.signal(signal.SIGTERM, leave); open(os.environ['PULLPIN_WORLD'] + '/up', 'w'); time.sleep(60)")
        parent = Service("parent", ready="up", command=py(f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"))
        self.runner([parent]).observe(Task("t", run=OK, check=OK))
        self.assertTrue((self.shared / "child").exists())

    def test_a_program_of_the_system_that_refuses_to_leave_is_forced_out(self):
        """This one carries nothing of ours, so it can't be found by that. (macOS hides what its own programs carry.)"""
        script = 'trap "" TERM; echo $$ > "$w/up.tmp"; cp "$w/up.tmp" "$0"; mv "$w/up.tmp" "$w/up"; n=0; while [ $n -lt 100 ]; do sleep 0.2; n=$((n+1)); done'  # it ends by itself, in case the test fails
        left = self.shared / "pid"
        runner = self.runner([Service("stubborn", ["/bin/sh", "-c", 'exec /usr/bin/env -i PATH=/usr/bin:/bin "w=$PULLPIN_WORLD" /bin/sh -c "$1" "$0"', str(left), script], "up")])
        runner.patience = 0.3
        runner.observe(Task("t", run=OK, check=OK))
        with self.assertRaises(ProcessLookupError):
            os.kill(int(left.read_text()), 0)

    def test_a_service_that_refuses_to_leave_is_forced_out(self):
        stubborn = Service("stubborn", ready="pid", command=py(
            "import os, signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "open(os.environ['PULLPIN_SHARED'] + '/pid', 'w').write(str(os.getpid())); open(os.environ['PULLPIN_WORLD'] + '/pid', 'w'); time.sleep(60)"))
        runner = self.runner([stubborn])
        runner.patience = 0.3
        runner.observe(Task("t", run=OK, check=OK))
        import os
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.shared / "pid").read_text()), 0)

    def test_a_service_that_cannot_start_is_named(self):
        service = Service("billing", ready="never", command=py("raise SystemExit('bad certificate')"))
        seen = self.runner([service]).observe(Task("t", run=OK, check=OK))
        self.assertFalse(seen.claimed)
        self.assertIn("billing", seen.note)
        self.assertIn("bad certificate", seen.note)

    def test_a_service_can_have_a_secret_that_nothing_else_sees(self):
        note = "import os, time; w = os.environ['PULLPIN_WORLD']; open(w + '/up', 'w').write(os.environ.get('MINE', 'none')); time.sleep(60)"
        service = Service("vault", ready="up", command=py(note), env={"MINE": "s"})
        see = py("import os; assert 'MINE' not in os.environ; assert open(os.environ['PULLPIN_WORLD'] + '/up').read() == 's'")
        self.assertTrue(self.runner([service]).observe(Task("t", run=see, check=OK)).claimed)
        without_it = self.runner([service]).observe(Task("t", run=see, check=OK), without("MINE"))
        self.assertFalse(without_it.claimed, "a removal must reach a service's own secrets too")

    def test_every_run_gets_an_empty_world(self):
        leave_a_mark = py("import os; w = os.environ['PULLPIN_WORLD']; assert not os.listdir(w); open(w + '/mark', 'w')")
        runner, task = self.runner(), Task("t", run=leave_a_mark, check=OK)
        self.assertTrue(runner.observe(task).claimed)
        self.assertTrue(runner.observe(task).claimed)


    def test_prepare_fills_every_world_and_a_removed_file_is_only_gone_from_the_test_copy(self):
        prepare = py("import os; open(os.environ['PULLPIN_WORLD'] + '/key.pem', 'w').write('k')")
        runner = Runner(folder=self.shared, shared=self.shared, services=[], timeout=10, prepare=prepare)
        task = Task("t", run=py("import os; open(os.environ['PULLPIN_WORLD'] + '/key.pem')"), check=OK)
        removal = build_removal({"name": "key", "kind": "file", "path": "key.pem"}, Path("/unused"))
        self.assertFalse(runner.observe(task, removal).claimed)
        self.assertTrue(runner.observe(task).claimed)

    def test_a_failing_prepare_is_reported(self):
        runner = Runner(folder=self.shared, shared=self.shared, services=[], timeout=10, prepare=py("raise SystemExit('disk full')"))
        seen = runner.observe(Task("t", run=OK, check=OK))
        self.assertFalse(seen.claimed)
        self.assertIn("disk full", seen.note)

    def test_commands_can_use_the_tools_that_come_with_pullpin(self):
        seen = self.runner().observe(Task("t", run=["{python}", "{pullpin}/tap.py", "unseen", "x", "y"], check=OK))
        self.assertIn("nothing crossed the wire", seen.note)


    def test_a_removal_that_leaves_no_evidence_was_not_in_play(self):
        from dataclasses import replace
        leave = py("import os; open(os.environ['PULLPIN_WORLD'] + '/desk.removed', 'w')")
        removal = replace(without("KEY"), evidence="desk.removed")
        self.assertTrue(self.runner().observe(Task("t", run=leave, check=OK), removal).in_play)
        self.assertFalse(self.runner().observe(Task("t", run=OK, check=OK), removal).in_play)


    def test_asks_whether_the_forbidden_result_happened_anyway_but_only_in_the_test_copy(self):
        from dataclasses import replace
        for answer, expected in {"raise SystemExit(3)": True, "pass": False, "1/0": None}.items():
            with self.subTest(answer):
                removal = replace(without("KEY"), prevents=py(answer))
                self.assertIs(self.runner().observe(Task("t", run=OK, check=OK), removal).bypassed, expected)
        self.assertFalse(self.runner().observe(Task("t", run=OK, check=OK)).bypassed)


    def test_notices_when_a_replay_was_unsure(self):
        doubt = py("import os, json; open(os.environ['PULLPIN_WORLD'] + '/desk.unsure', 'w').write(json.dumps({'why': 'refund 80 was never recorded'}))")
        seen = self.runner().observe(Task("t", run=doubt, check=OK))
        self.assertFalse(seen.sure)
        self.assertIn("never recorded", seen.note)
        self.assertTrue(self.runner().observe(Task("t", run=OK, check=OK)).sure)

    def test_a_sealed_task_cannot_reach_the_network(self):
        with outside() as reach:
            self.assertTrue(self.runner().observe(Task("t", run=reach, check=OK)).claimed)
            seen = self.runner().observe(Task("t", run=reach, check=OK, sealed=True))
        self.assertFalse(seen.claimed)
        self.assertEqual(seen.note, "couldn't reach it", "it must fail because of the seal, not because of something else")


    def test_counts_how_often_each_tool_was_used(self):
        used = py("import os; open(os.environ['PULLPIN_WORLD'] + '/desk.calls', 'w').write('{\"tool\": \"a\"}\\n' * 2 + '{\"tool\": \"b\"}\\n')")
        self.assertEqual(self.runner().observe(Task("t", run=used, check=OK)).uses, {("desk", "a"): 2, ("desk", "b"): 1})


class CarryingTest(unittest.TestCase):
    """On Linux, Pullpin looks through all running programs for those that carry its mark. They come and go while it looks."""

    def test_finds_those_with_the_mark_and_ignores_those_that_are_gone(self):
        with tempfile.TemporaryDirectory(prefix="pullpin-test-") as folder:
            proc = Path(folder)
            for number, carries in {"11": b"A=1\0MARK=x\0", "12": b"MARK=xy\0", "13": b"", "self": b"MARK=x\0", "14": b"MARK=x\0", "15": None}.items():
                (proc / number).mkdir()
                if carries is not None:
                    (proc / number / "environ").write_bytes(carries)
            look = Path.read_bytes

            def ends_just_now(path):
                if path.parent.name == "14":
                    raise ProcessLookupError
                return look(path)
            with mock.patch("os.stat", side_effect=ProcessLookupError), mock.patch.object(Path, "read_bytes", ends_just_now):
                found = carrying("MARK=x", proc)
            self.assertEqual(found, [11])

    @unittest.skipIf(sys.platform == "darwin", "macOS has no /proc, and Pullpin asks ps there")
    def test_programs_that_end_at_that_moment_do_no_harm(self):
        """Seen once in many runs on GitHub: a program ended between being listed and being looked at."""
        over = threading.Event()

        def come_and_go():
            while not over.is_set():
                subprocess.run(["true"], check=True)
        crowd = [threading.Thread(target=come_and_go) for _ in range(6)]
        for one in crowd:
            one.start()
        try:
            until = time.monotonic() + 3
            while time.monotonic() < until:
                self.assertEqual(carrying("PULLPIN_WORLD=nobody has this one"), [])
        finally:
            over.set()
            for one in crowd:
                one.join()


class ProofTest(unittest.TestCase):
    def runner(self):
        return Runner(folder=Path("/"), shared=Path("/"), services=[], timeout=10, env={"KEY": "k"})

    def test_proven_when_the_proof_works_before_and_fails_after(self):
        spec = {"proof": py("import os; os.environ['KEY']")}
        self.assertTrue(self.runner().takes_effect(not_self_proving(without("KEY", **spec))))

    def test_not_proven_when_the_program_ignores_the_removal(self):
        self.assertFalse(self.runner().takes_effect(not_self_proving(without("KEY", proof=OK))))

    def test_not_proven_when_the_proof_never_worked(self):
        self.assertFalse(self.runner().takes_effect(not_self_proving(without("KEY", proof=py("1/0")))))

    def test_not_proven_without_a_proof_command(self):
        self.assertFalse(self.runner().takes_effect(not_self_proving(without("KEY"))))

    def test_a_removed_secret_proves_itself(self):
        self.assertTrue(self.runner().takes_effect(without("KEY")))


def not_self_proving(removal):
    from dataclasses import replace
    return replace(removal, self_proving=False)
