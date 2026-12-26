"""The tool that repeats the Atlas on another computer. It must not call something "the same" that it didn't see."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pullpin.atlas import make_entry, save
from pullpin.drill import load_drill, run_drill
from test_drill import DRILL

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import repeat  # noqa: E402

SUBJECT = 'subject = { name = "Tiny DB", version = ["{python}", "-c", "print(\'1.2.3\')"] }\n'


class RepeatTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="pullpin-test-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "drills").mkdir()
        (self.root / "pyproject.toml").write_text("")
        self.path = self.root / "drills" / "tiny.toml"
        self.path.write_text(SUBJECT + DRILL)
        self.save()

    def save(self):
        drill = load_drill(self.path)
        return save(make_entry(drill, run_drill(drill), date(2026, 12, 25)), self.root / "atlas")

    def repeat(self, *words):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = repeat.main(list(words), self.root)
        return code, said.getvalue()

    def test_the_same_results(self):
        code, said = self.repeat()
        self.assertEqual(code, 0, said)
        self.assertIn("2 of 2 results are the same", said)

    def test_a_difference_shows_both_verdicts_and_the_reason(self):
        self.path.write_text(self.path.read_text().replace("os.environ['KEY']", "os.environ.get('KEY')"))  # this one no longer needs the key
        code, said = self.repeat()
        self.assertEqual(code, 1, said)
        self.assertIn("1 of 2 results are the same", said)
        self.assertIn("BREAKS", said)
        self.assertIn("SURVIVES", said)

    def test_a_drill_that_cannot_run_here_is_not_the_same(self):
        self.path.write_text('setup = ["no-such-program"]\n' + self.path.read_text())
        code, said = self.repeat()
        self.assertEqual(code, 1, said)
        self.assertIn("0 of 2 results are the same", said)
        self.assertIn("no-such-program", said)

    def test_unknown_for_another_reason_is_not_the_same(self):
        """Any program that doesn't work here ends in UNKNOWN. That repeats nothing."""
        healthy = self.path.read_text()
        for reason in ("it can't be tested", "another accident"):
            self.path.write_text(healthy.replace('run = ["{python}", "-c", "pass"]', f"""run = ["{{python}}", "-c", "raise SystemExit(\\"{reason}\\")"]"""))
            if reason == "it can't be tested":
                self.save()
                self.assertIn("2 of 2", self.repeat()[1])
        code, said = self.repeat()
        self.assertEqual(code, 1, said)
        self.assertIn("another accident", said)

    def test_results_with_an_ai_are_left_out_and_it_says_so(self):
        entry = self.save()
        saved = json.loads(entry.read_text())
        saved["drill"], saved["repeat"] = "an agent", "python3 -m pullpin run demo/desk/claude.toml"
        entry.write_text(json.dumps(saved))
        code, said = self.repeat()
        self.assertEqual(code, 0, said)
        self.assertIn("2 of 2 results are the same", said)
        self.assertIn("2 results with an AI model", said)

    def test_only_the_newest_result_of_a_drill_counts(self):
        old = self.root / "atlas" / "tiny-db"
        [path] = old.glob("*.json")
        changed = json.loads(path.read_text())
        changed["date"], changed["findings"][0]["verdict"] = "2025-01-01", "UNKNOWN"
        (old / "older.json").write_text(json.dumps(changed))
        self.assertEqual(self.repeat()[0], 0)

    def test_part_of_the_name_chooses(self):
        self.assertIn("2 of 2", self.repeat("tiny")[1])
        self.assertEqual(self.repeat("postgres")[0], 1, "nothing was repeated, so nothing is the same")


if __name__ == "__main__":
    unittest.main()
