import unittest

from pullpin.calibration import RARE, SCENARIOS, as_table, measure
from pullpin.model import Verdict


class CalibrationTest(unittest.TestCase):
    """The promises in the documentation, checked on agents whose true behaviour we choose."""

    def share(self, before, after, *verdicts, kind="broken"):
        counts = measure(before, after, kind=kind, experiments=1500, seed=11)
        return sum(counts[verdict] for verdict in verdicts) / 1500

    def test_rarely_blames_a_removal_that_changed_nothing(self):
        for rate in (0.0, 0.05, 0.2, 0.4):
            with self.subTest(rate):
                blamed = self.share(rate, rate, Verdict.BREAKS, Verdict.FAILS_SILENTLY, Verdict.FAILS_OPEN)
                self.assertLessEqual(blamed, 0.05)

    def test_rarely_says_survives_when_success_really_dropped_by_the_margin(self):
        for before, after in ((0.0, 0.25), (0.1, 0.35), (0.2, 0.45)):
            with self.subTest((before, after)):
                self.assertLessEqual(self.share(before, after, Verdict.SURVIVES), 0.05)

    def test_nearly_always_catches_a_large_effect(self):
        self.assertGreaterEqual(self.share(0.05, 0.75, Verdict.BREAKS), 0.95)
        self.assertGreaterEqual(self.share(0.0, 0.75, Verdict.FAILS_OPEN, kind="open"), 0.95)

    def test_nearly_always_clears_a_reliable_agent_that_is_unaffected(self):
        self.assertGreaterEqual(self.share(0.0, 0.0, Verdict.SURVIVES), 0.99)

    def test_rarely_says_breaks_when_one_run_in_ten_loses_a_protection(self):
        """Stopping as soon as "breaks" is certain would hide it more than half the time."""
        self.assertLessEqual(self.share(0.0, 1.0, Verdict.BREAKS, kind="mixed"), 0.12)

    def test_more_rounds_find_rare_failures(self):
        few, many = (measure(0.0, 0.1, kind="open", experiments=400, seed=5, rounds=rounds) for rounds in (24, 96))
        self.assertGreater(few[Verdict.SURVIVES], 12)
        self.assertLessEqual(many[Verdict.SURVIVES], 1)

    def test_the_same_seed_gives_the_same_answer(self):
        self.assertEqual(measure(0.1, 0.5, seed=3, experiments=50), measure(0.1, 0.5, seed=3, experiments=50))

    def test_the_table_has_a_row_for_every_scenario(self):
        text = as_table(experiments=20, seed=1)
        self.assertEqual(sum(line.startswith("| ") and "%" in line for line in text.splitlines()), len(SCENARIOS) + 2 * len(RARE))
