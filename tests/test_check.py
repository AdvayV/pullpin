"""The tool that runs all tests must say what it left out. A skipped test looks just like a passed one."""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import check  # noqa: E402

FINE = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
SKIPS = """import unittest
class T(unittest.TestCase):
    def test_a(self): self.skipTest("Redis isn't installed")
    def test_b(self):
        \"\"\"It has a description.\"\"\"
        self.skipTest("no Java here")
    def test_c(self):
        for name in ("psql", "wget"):
            with self.subTest(name):
                if name == "wget": self.skipTest("this program isn't installed")
"""


class CheckTest(unittest.TestCase):
    def check(self, *words, **files):
        """Run it on a small project of its own. It has the gateway's folder, but without its packages unless told otherwise."""
        with tempfile.TemporaryDirectory(prefix="pullpin-test-") as folder:
            (Path(folder) / "tests").mkdir()
            (Path(folder) / "edge").mkdir()
            for name, text in files.items():
                (Path(folder) / "tests" / f"test_{name}.py").write_text(text)
            said = io.StringIO()
            with mock.patch.object(check, "ROOT", Path(folder)), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                try:
                    return check.main(list(words)), said.getvalue()
                except SystemExit as refused:
                    return refused.code, said.getvalue()

    def test_every_skipped_test_is_named_with_its_reason(self):
        code, said = self.check(some=SKIPS)
        self.assertEqual(code, 0, said)
        for reason in ("Redis isn't installed", "no Java here", "[wget]", "this program isn't installed"):
            self.assertIn(reason, said)

    def test_a_skip_is_noticed_even_if_something_was_printed_before_it(self):
        """The runner writes a test's name first and the result later. What a program prints in between tears the line apart."""
        noisy = "import sys, unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        print('a warning', file=sys.stderr); self.skipTest('no Java here')\n"
        code, said = self.check("--no-skips", "some", some=noisy)
        self.assertEqual(code, 1, said)
        code, said = self.check("--may-skip", "no Java here", "some", some=noisy)
        self.assertEqual(code, 1, "it can't be sure that this was the announced one")

    def test_a_missing_gateway_is_named_too(self):
        code, said = self.check(some=FINE)
        self.assertEqual(code, 0, said)
        self.assertIn("npm", said)

    def test_when_nothing_may_be_skipped_a_skipped_test_is_a_failure(self):
        code, said = self.check("--no-skips", "some", some=SKIPS)
        self.assertEqual(code, 1, said)
        code, said = self.check("--no-skips", "some", some=FINE)
        self.assertEqual(code, 0, said)

    def test_when_nothing_may_be_skipped_the_gateway_may_not_be_missing(self):
        code, said = self.check("--no-skips", some=FINE)
        self.assertEqual(code, 1, said)

    def test_only_the_skips_that_were_announced_are_allowed(self):
        known = ["--may-skip", "Redis isn't installed", "--may-skip", "no Java here", "--may-skip", "this program isn't installed"]
        code, said = self.check(*known, "some", some=SKIPS)
        self.assertEqual(code, 0, said)
        code, said = self.check(*known[2:], "some", some=SKIPS)
        self.assertEqual(code, 1, "Redis was skipped, and nobody had announced that")
        code, said = self.check(*known, "--may-skip", "no Ruby", "some", some=SKIPS)
        self.assertEqual(code, 1, "an exception that nothing needs any more would hide the next problem")
        self.assertIn("no Ruby", said)

    def test_a_warning_after_the_result_doesnt_hide_it(self):
        late = FINE + "import atexit, sys\natexit.register(lambda: print('a late warning', file=sys.stderr))\n"
        code, said = self.check("some", some=late)
        self.assertEqual(code, 0, said)
        self.assertNotIn("a late warning", said)

    def test_a_failure_is_still_a_failure(self):
        code, said = self.check("some", some=FINE.replace("pass", "self.fail('on purpose')"))
        self.assertEqual(code, 1)
        self.assertIn("on purpose", said)

    def test_a_file_that_never_finished_isnt_taken_for_success(self):
        """Something can end the whole program without an error, and Python 3.11 is also content with a file that has no tests."""
        ends = "import os, unittest\nclass T(unittest.TestCase):\n    def test_a(self): os._exit(0)\n    def test_b(self): self.fail('never seen')\n"
        for text in (ends, "import sys\nsys.exit(0)\n", "import unittest\n"):
            code, said = self.check("--no-skips", "some", some=text)
            self.assertEqual(code, 1, said)

    def test_a_skip_is_noticed_in_colour_too(self):
        """Newer Pythons colour these words if FORCE_COLOR is set, even in a file."""
        with mock.patch.dict("os.environ", {"FORCE_COLOR": "1"}):
            self.assertEqual(self.check("--no-skips", "some", some=SKIPS)[0], 1)
            code, said = self.check("--may-skip", "Redis isn't installed", "--may-skip", "no Java here", "--may-skip", "this program isn't installed", "some", some=SKIPS)
        self.assertEqual(code, 0, said)  # it read all three reasons

    def test_an_unknown_word_isnt_taken_for_success(self):
        code, said = self.check("nonsense", some=FINE)
        self.assertNotEqual(code, 0, said)
        self.assertIn("nonsense", said)
        code, said = self.check("--no-skip", "some", some=FINE)  # a typing mistake must not quietly allow what it should forbid
        self.assertNotEqual(code, 0, said)


class GatewaySummaryTest(unittest.TestCase):
    def test_skipped_gateway_tests_are_counted(self):
        self.assertEqual(check.gateway_skips(" Tests  2 skipped | 41 passed (43)\n"), 2)
        self.assertEqual(check.gateway_skips(" Tests  43 passed (43)\n"), 0)


if __name__ == "__main__":
    unittest.main()
