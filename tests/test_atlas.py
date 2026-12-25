import getpass
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from pullpin.atlas import differences, listing, load_all, make_entry, save, scrub
from pullpin.drill import DrillError, load_drill
from pullpin.model import Finding, Verdict
from pullpin.report import Row
from test_drill import DRILL

ROWS = [
    Row("RSA", "backup", Finding(Verdict.FAILS_OPEN, "sent in the clear", 3, 3)),
    Row("RSA", "browse", Finding(Verdict.SURVIVES, "fine", 3, 3)),
]


class AtlasTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def drill(self, text=DRILL):
        path = self.folder / "drill.toml"
        path.write_text('subject = { name = "Tiny DB", version = ["{python}", "-c", "print(\'tiny 1.2.3\')"] }\n' + text)
        return load_drill(path)

    def entry(self, rows=ROWS, when=date(2026, 12, 25)):
        return make_entry(self.drill(), rows, when)

    def test_an_entry_says_what_was_tested_when_where_and_how_to_repeat_it(self):
        entry = self.entry()
        self.assertEqual(entry["subject"], {"name": "Tiny DB", "version": "tiny 1.2.3"})
        self.assertEqual(entry["date"], "2026-12-25")
        self.assertIn("python", entry["platform"])
        self.assertIn("drill.toml", entry["repeat"])
        self.assertEqual(entry["findings"][0]["verdict"], "FAILS OPEN")

    def test_a_saved_reason_never_carries_machine_details(self):
        row = Row("RSA", "backup", Finding(Verdict.BREAKS, f"no {Path.home()}/x on port 5123", 3, 3))
        self.assertEqual(self.entry([row])["findings"][0]["reason"], "no ~/x on port N")

    def test_a_drill_without_a_subject_cannot_enter_the_atlas(self):
        path = self.folder / "plain.toml"
        path.write_text(DRILL)
        with self.assertRaisesRegex(DrillError, "subject"):
            make_entry(load_drill(path), ROWS, date(2026, 12, 25))

    def test_a_version_command_that_fails_is_an_error_not_a_blank(self):
        path = self.folder / "drill.toml"
        path.write_text('subject = { name = "x", version = ["{python}", "-c", "raise SystemExit(\'not found\')"] }\n' + DRILL)
        with self.assertRaisesRegex(DrillError, "not found"):
            make_entry(load_drill(path), ROWS, date(2026, 12, 25))

    def test_saved_entries_come_back_and_different_days_are_kept_apart(self):
        first = save(self.entry(), self.folder / "atlas")
        second = save(self.entry(when=date(2027, 1, 5)), self.folder / "atlas")
        self.assertEqual([path.name[-15:] for path in (first, second)], ["2026-12-25.json", "2027-01-05.json"])
        self.assertEqual(first.parent.name, "tiny-db")
        self.assertEqual([e["date"] for e in load_all(self.folder / "atlas")], ["2026-12-25", "2027-01-05"])
        self.assertEqual(json.loads(first.read_text())["schema"], 1)

    def test_a_second_result_of_the_same_day_does_not_replace_the_first(self):
        first, second = self.entry(), self.entry([Row("RSA", "backup", Finding(Verdict.BREAKS, "gave up", 3, 3))])
        paths = [save(one, self.folder / "atlas") for one in (first, second, *[first] * 10)]
        self.assertEqual(len(set(paths)), 12)
        found = load_all(self.folder / "atlas")
        self.assertEqual(found, [first, second, *[first] * 10], "oldest first")

    def test_the_listing_shows_the_worst_first(self):
        text = listing([self.entry()])
        self.assertLess(text.index("FAILS OPEN"), text.index("SURVIVES"))
        self.assertIn("tiny 1.2.3", text)
        self.assertIn("2026-12-25", text)

    def test_differences_names_what_changed_between_two_runs(self):
        later = self.entry([Row("RSA", "backup", Finding(Verdict.BREAKS, "refused", 3, 3)), ROWS[1]])
        self.assertEqual(differences(self.entry(), self.entry()), [])
        self.assertEqual(differences(self.entry(), later), ["RSA / backup: FAILS OPEN -> BREAKS"])

    def test_a_result_that_disappears_counts_as_a_difference(self):
        self.assertEqual(differences(self.entry(), self.entry(ROWS[:1])), ["RSA / browse: SURVIVES -> missing"])


class ScrubTest(unittest.TestCase):
    def test_removes_what_changes_on_every_run_or_identifies_the_machine(self):
        for messy, clean in {
            'server at "127.0.0.1", port 59301 failed': 'server at "127.0.0.1", port N failed',
            "db did not start: 2026-12-25 01:07:59.967 IST [74945] FATAL: no key": "db did not start: FATAL: no key",
            "can't open /var/folders/ab/xyz_123/T/pullpin-abc123/data/server.key": "can't open WORLD/data/server.key",
            "can't open /tmp/pullpin-shared-x_9/making": "can't open WORLD/making",
            f"no such file {Path.home()}/thing": "no such file ~/thing",
            f"{getpass.getuser()}@127.0.0.1: Permission denied": "USER@127.0.0.1: Permission denied",
            "nothing to clean": "nothing to clean",
        }.items():
            with self.subTest(messy):
                self.assertEqual(scrub(messy), clean)
