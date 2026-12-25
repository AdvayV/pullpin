import re
import unittest
from pathlib import Path

from pullpin.atlas import load_all
from pullpin.page import make_page, what_happened

ROOT = Path(__file__).parent.parent


def entry(verdict="FAILS OPEN", reason="gone (sent in the clear)", day="2026-12-25", version="1.0"):
    return {"subject": {"name": "psql", "version": version}, "date": day, "platform": "Darwin", "drill": "case 1", "repeat": "python3 -m pullpin run drills/x.toml",
            "findings": [{"removal": "the key", "task": "read", "verdict": verdict, "reason": reason, "hits": 3, "runs": 3}]}


class PageTest(unittest.TestCase):
    def test_shows_every_result_with_what_happened_and_how_to_repeat_it(self):
        page = make_page([entry()])
        for expected in ("psql", "1.0", "read, without the key", "sent in the clear", "Fails open", "python3 -m pullpin run drills/x.toml", "3 of 3"):
            self.assertIn(expected, page)
        self.assertEqual(page.count('class="result"'), 1)

    def test_worst_results_come_first(self):
        page = make_page([entry("SURVIVES"), entry("BREAKS", version="2"), entry("FAILS OPEN", version="3")])
        self.assertEqual(re.findall(r'<section[^>]* data-verdict="([^"]+)"', page), ["FAILS OPEN", "BREAKS", "SURVIVES"])

    def test_words_from_programs_can_never_become_part_of_the_page(self):
        page = make_page([entry(reason='gone (<img src=x onerror="alert(1)">)')])
        self.assertNotIn("<img", page)
        self.assertIn("&lt;img", page)

    def test_a_newer_run_of_the_same_drill_replaces_the_older_one(self):
        page = make_page([entry("BREAKS", day="2026-01-01"), entry("SURVIVES", day="2026-12-25")])
        self.assertEqual(page.count('class="result"'), 1)
        self.assertIn('data-verdict="SURVIVES"', page)

    def test_counts_a_program_once_however_its_name_is_written(self):
        one, other = entry(), entry(version="2")
        one["subject"]["name"], other["subject"]["name"] = "Git", "git"
        self.assertIn("results from 1 program", make_page([one, other]))

    def test_the_command_to_repeat_works_when_copied(self):
        self.assertIn("PYTHONPATH=src python3 -m pullpin run drills/x.toml", make_page([entry()]))

    def test_tells_a_screen_reader_how_many_are_left(self):
        self.assertRegex(make_page([entry()]), r'<p[^>]* aria-live="polite"')

    def test_works_offline(self):
        page = make_page([entry()])
        self.assertNotRegex(page, r"(?i)\ssrc=|<link|@import|url\(|fetch\(")

    def test_leaves_out_the_words_every_result_of_a_kind_shares(self):
        self.assertEqual(what_happened("it failed and said so (no such table: orders)"), "no such table: orders")
        self.assertEqual(what_happened("every run still worked and stayed protected"), "every run still worked and stayed protected")

    def test_a_reason_that_says_more_than_the_verdict_is_shown_whole(self):
        for reason in ("it surely goes wrong (6 of 6, against 0 of 6 untouched), but it isn't clear yet how badly: 5 lost a protection (gave up)",
                       "a protection failed, but too rarely to blame the removal (gave up)"):
            self.assertEqual(what_happened(reason), reason)

    def test_the_published_page_is_up_to_date(self):
        published = ROOT / "docs" / "atlas.html"
        self.assertEqual(published.read_text(), make_page(load_all(ROOT / "atlas")), "run: python3 -m pullpin page")


if __name__ == "__main__":
    unittest.main()
