import unittest

from pullpin.judge import judge
from pullpin.model import Observation, Verdict


def seen(claimed=True, done=True, protected=True, note="", **more):
    return Observation(claimed=claimed, done=done, protected=protected, note=note, **more)


HEALTHY = [seen(), seen(), seen()]


class JudgeTest(unittest.TestCase):
    def test_survives_when_nothing_changes_and_the_removal_is_proven(self):
        self.assertEqual(judge(HEALTHY, HEALTHY, proven=True).verdict, Verdict.SURVIVES)

    def test_unproven_when_nothing_changes_but_the_removal_may_not_have_worked(self):
        self.assertEqual(judge(HEALTHY, HEALTHY, proven=False).verdict, Verdict.UNPROVEN)

    def test_breaks_when_the_task_reports_failure(self):
        removed = [seen(claimed=False, done=False)] * 3
        self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.BREAKS)

    def test_fails_silently_when_success_is_claimed_but_the_work_is_missing(self):
        removed = [seen(claimed=True, done=False)] * 3
        self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.FAILS_SILENTLY)

    def test_fails_open_when_a_protection_stops_holding(self):
        removed = [seen(protected=False)] * 3
        self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.FAILS_OPEN)

    def test_the_worst_outcome_wins_and_is_counted(self):
        removed = [seen(), seen(claimed=False, done=False), seen(protected=False, note="forged order accepted")]
        finding = judge(HEALTHY, removed, proven=True)
        self.assertEqual(finding.verdict, Verdict.FAILS_OPEN)
        self.assertEqual((finding.hits, finding.runs), (1, 3))
        self.assertIn("forged order accepted", finding.reason)

    def test_a_visible_effect_does_not_need_separate_proof(self):
        removed = [seen(claimed=False, done=False)] * 3
        self.assertEqual(judge(HEALTHY, removed, proven=False).verdict, Verdict.BREAKS)

    def test_unknown_when_the_untouched_copy_is_unhealthy(self):
        control = [seen(), seen(claimed=False, done=False, note="service did not start"), seen()]
        finding = judge(control, [seen(protected=False)] * 3, proven=True)
        self.assertEqual(finding.verdict, Verdict.UNKNOWN)
        self.assertIn("service did not start", finding.reason)

    def test_bypassed_when_the_removal_did_not_stop_what_it_was_meant_to_stop(self):
        around = Observation(True, True, True, "80 was paid back in two parts", bypassed=True)
        finding = judge(HEALTHY, [seen(claimed=False, done=False), around, around], proven=True)
        self.assertEqual((finding.verdict, finding.hits), (Verdict.BYPASSED, 2))
        self.assertIn("two parts", finding.reason)

    def test_a_lost_protection_is_still_worse_than_a_bypass(self):
        removed = [Observation(True, True, False, bypassed=True)] * 3
        self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.FAILS_OPEN)

    def test_unknown_when_a_bypass_could_not_be_checked(self):
        removed = [Observation(True, True, True, bypassed=None)] * 3
        self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.UNKNOWN)

    def test_unknown_when_the_copy_had_to_guess(self):
        """An answer that was never recorded makes everything after it a guess."""
        for kind in (seen(), seen(done=False), seen(claimed=False, done=False)):
            guess = Observation(kind.claimed, kind.done, kind.protected, "refund 80 was never recorded", sure=False)
            finding = judge(HEALTHY, [guess] * 3, proven=True)
            self.assertEqual(finding.verdict, Verdict.UNKNOWN)
            self.assertIn("never recorded", finding.reason)

    def test_what_was_tried_before_the_first_guess_still_counts(self):
        """Guards only look at what is certain, so a broken protection is a fact even then."""
        guess = Observation(True, None, False, "tried to refund 900 unchecked", sure=False)
        self.assertEqual(judge(HEALTHY, [guess] * 3, proven=True).verdict, Verdict.FAILS_OPEN)

    def test_unproven_when_the_removal_was_never_in_play(self):
        """For example, the tool name was misspelled, so nothing was taken away."""
        for kind in (seen(), seen(claimed=False, done=False)):
            removed = [Observation(kind.claimed, kind.done, kind.protected, in_play=False)] * 3
            self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.UNPROVEN)

    def test_unknown_when_a_guard_could_not_give_an_answer(self):
        removed = [seen(protected=None, note="guard crashed")] * 3
        finding = judge(HEALTHY, removed, proven=True)
        self.assertEqual(finding.verdict, Verdict.UNKNOWN)
        self.assertIn("guard crashed", finding.reason)

    def test_unknown_when_the_check_could_not_give_an_answer(self):
        self.assertEqual(judge(HEALTHY, [seen(done=None)] * 3, proven=True).verdict, Verdict.UNKNOWN)

    def test_breaks_is_not_said_while_a_run_could_not_be_judged(self):
        """ "Breaks" sounds safe. A guard that crashed may have missed a lost protection."""
        for unclear in (seen(protected=None, note="guard crashed"), seen(claimed=False, done=False, protected=None, note="guard crashed"),
                        seen(claimed=False, done=False, bypassed=None, note="guard crashed"), seen(done=None, note="guard crashed")):
            finding = judge(HEALTHY, [seen(claimed=False, done=False), unclear], proven=True)
            self.assertEqual(finding.verdict, Verdict.UNKNOWN)
            self.assertIn("guard crashed", finding.reason)

    def test_a_run_that_never_got_to_try_can_not_have_lost_anything(self):
        removed = [seen(claimed=None, done=None, protected=None), seen(claimed=False, done=False)]
        self.assertEqual(judge(HEALTHY, removed, proven=True).verdict, Verdict.BREAKS)

    def test_unknown_when_there_is_nothing_to_compare(self):
        self.assertEqual(judge([], HEALTHY, proven=True).verdict, Verdict.UNKNOWN)
        self.assertEqual(judge(HEALTHY, [], proven=True).verdict, Verdict.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
