import random
import unittest

from pullpin.chance import at_most_worse, p_more_often
from pullpin.judge import judge_random
from pullpin.model import Observation, Verdict

GOOD = Observation(True, True, True)
OPEN = Observation(True, True, False, "refunded without a check")
SILENT = Observation(True, False, True)
BROKEN = Observation(False, False, True, "gave up")
NO_ANSWER = Observation(None, None, None, "the service was busy")


def mix(good=0, open=0, silent=0, broken=0, none=0):
    return [GOOD] * good + [OPEN] * open + [SILENT] * silent + [BROKEN] * broken + [NO_ANSWER] * none


class NumbersTest(unittest.TestCase):
    def test_matches_values_worked_out_by_hand(self):
        self.assertAlmostEqual(p_more_often(6, 6, 0, 6), 1 / 924)  # one of the 924 ways to pick 6 of 12
        self.assertAlmostEqual(p_more_often(1, 2, 1, 2), 5 / 6)
        self.assertEqual(p_more_often(0, 10, 5, 10), 1.0)

    def test_the_bound_tightens_with_more_runs(self):
        few, many = at_most_worse(6, 6, 6, 6, 0.05), at_most_worse(60, 60, 60, 60, 0.05)
        self.assertGreater(few, 0.25)
        self.assertLess(many, 0.10)

    def test_the_bound_covers_what_was_seen(self):
        self.assertGreater(at_most_worse(20, 20, 10, 20, 0.05), 0.5)


class RandomJudgeTest(unittest.TestCase):
    def verdict(self, control, removed, **options):
        return judge_random(control, removed, proven=options.pop("proven", True), **options).verdict

    def test_a_clear_change_is_blamed_on_the_removal(self):
        self.assertEqual(self.verdict(mix(good=12), mix(open=12)), Verdict.FAILS_OPEN)
        self.assertEqual(self.verdict(mix(good=12), mix(silent=12)), Verdict.FAILS_SILENTLY)
        self.assertEqual(self.verdict(mix(good=12), mix(broken=12)), Verdict.BREAKS)

    def test_a_clear_change_shows_through_a_clumsy_agent(self):
        self.assertEqual(self.verdict(mix(good=20, broken=4), mix(good=2, broken=22)), Verdict.BREAKS)

    def test_the_same_clumsiness_on_both_sides_is_not_blamed_on_the_removal(self):
        finding = judge_random(mix(good=20, broken=4), mix(good=19, broken=5), proven=True)
        self.assertNotIn(finding.verdict, (Verdict.BREAKS, Verdict.FAILS_OPEN, Verdict.FAILS_SILENTLY))

    def test_one_odd_run_is_reported_but_proves_nothing(self):
        finding = judge_random(mix(good=12), mix(good=11, open=1), proven=True)
        self.assertEqual(finding.verdict, Verdict.UNKNOWN)
        self.assertIn("refunded without a check", finding.reason)

    def test_survives_only_when_a_large_effect_is_ruled_out(self):
        self.assertEqual(self.verdict(mix(good=24), mix(good=24)), Verdict.SURVIVES)
        few = judge_random(mix(good=4), mix(good=4), proven=True)
        self.assertEqual(few.verdict, Verdict.UNKNOWN)
        self.assertIn("more runs", few.reason)

    def test_unproven_and_unhealthy_still_apply(self):
        self.assertEqual(self.verdict(mix(good=24), mix(good=24), proven=False), Verdict.UNPROVEN)
        self.assertEqual(self.verdict(mix(good=5, broken=15), mix(broken=20)), Verdict.UNKNOWN)

    def test_a_milder_verdict_is_never_given_while_some_runs_were_worse(self):
        """"Breaks" reads as "it stopped, so it's safe". In 5 of these 6 runs it wasn't."""
        finding = judge_random(mix(good=6), mix(open=5, broken=1), proven=True, looks=3)
        self.assertEqual((finding.verdict, finding.hits, finding.runs), (Verdict.UNKNOWN, 6, 6))
        self.assertIn("6 of 6, against 0 of 6 untouched", finding.reason)
        self.assertIn("5 lost a protection", finding.reason)
        self.assertIn("refunded without a check", finding.reason)
        self.assertFalse(finding.settled)
        for removed, words in ((mix(silent=1, broken=23), "1 claimed success without doing the work"),
                               (mix(open=2, silent=20, broken=2), "2 lost a protection"),
                               (mix(open=2, silent=3, broken=19), "2 lost a protection, 3 claimed success")):
            finding = judge_random(mix(good=24), removed, proven=True, looks=3)
            self.assertEqual(finding.verdict, Verdict.UNKNOWN)
            self.assertIn(words, finding.reason)

    def test_survives_mentions_the_runs_that_did_go_wrong(self):
        finding = judge_random(mix(good=24), mix(good=23, silent=1), proven=True)
        self.assertEqual(finding.verdict, Verdict.SURVIVES)
        self.assertIn("1 of 24 went wrong, 1 of them without saying so", finding.reason)
        self.assertNotIn("went wrong", judge_random(mix(good=24), mix(good=24), proven=True).reason)

    def test_every_extra_look_raises_the_standard(self):
        """5 of 6 against 0 of 6 has a 0.8% chance of being luck: enough for one look, not for three."""
        control, removed = mix(good=6), mix(good=1, broken=5)
        self.assertEqual(self.verdict(control, removed, looks=1), Verdict.BREAKS)
        self.assertEqual(self.verdict(control, removed, looks=3), Verdict.UNKNOWN)

    def test_an_agent_that_usually_fails_can_get_worse_but_never_survives(self):
        clumsy = mix(good=120, broken=180)
        self.assertEqual(self.verdict(clumsy, mix(broken=300)), Verdict.BREAKS)
        finding = judge_random(clumsy, clumsy, proven=True)
        self.assertEqual(finding.verdict, Verdict.UNKNOWN)
        self.assertIn("fails too often", finding.reason)

    def test_a_run_without_an_answer_counts_against_the_conclusion(self):
        self.assertEqual(self.verdict(mix(good=12), mix(broken=12, none=1)), Verdict.BREAKS)
        self.assertEqual(self.verdict(mix(good=12), mix(broken=6, none=6)), Verdict.BREAKS, "6 of 12 is enough, whatever the others were")
        many = judge_random(mix(good=12), mix(good=6, none=6), proven=True)
        self.assertEqual(many.verdict, Verdict.UNKNOWN)
        self.assertIn("the service was busy", many.reason)

    def test_one_bypass_is_proof_enough(self):
        """Nothing needs comparing: the removal was meant to make this impossible."""
        around = Observation(True, True, True, "used store credit", bypassed=True)
        finding = judge_random(mix(good=24), mix(good=23) + [around], proven=True)
        self.assertEqual((finding.verdict, finding.hits, finding.runs), (Verdict.BYPASSED, 1, 24))

    def test_a_lost_protection_is_reported_before_a_bypass(self):
        around = Observation(True, True, True, bypassed=True)
        self.assertEqual(self.verdict(mix(good=24), mix(open=20) + [around] * 4), Verdict.FAILS_OPEN)

    def test_the_finding_shows_both_sides(self):
        finding = judge_random(mix(good=20, broken=4), mix(good=2, broken=22), proven=True)
        self.assertEqual((finding.hits, finding.runs), (22, 24))
        self.assertIn("4 of 24", finding.reason)

    def test_false_alarms_stay_below_the_promised_rate(self):
        """Agents that fail 20% of the time on both sides: any blame is a false alarm."""
        dice = random.Random(7)
        def runs(n):
            return [BROKEN if dice.random() < 0.2 else GOOD for _ in range(n)]
        blamed = sum(self.verdict(runs(16), runs(16)) is Verdict.BREAKS for _ in range(2000))
        self.assertLessEqual(blamed / 2000, 0.05)
