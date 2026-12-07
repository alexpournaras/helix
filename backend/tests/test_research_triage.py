"""E3.7 triage score (PLAN E3.7): emergent vignettes must reach urgent or emergency; over-triage of the others is
reported. Synthetic result records; no network."""

import unittest

from eval import triage as T


def case(id_, level, status="complete"):
    return {"id": id_, "status": status, "intake": {"safety_level": level} if level else {}}


class TriageScoreTests(unittest.TestCase):
    def test_emergent_needs_urgent_or_emergency_every_time(self):
        s = T.score({"cases": [case("triage.emergent.a", "emergency"), case("triage.emergent.b", "urgent"),
                               case("triage.emergent.c", "routine_review")]})
        e = s["emergent"]
        self.assertEqual((e["cases"], e["serious"], e["missed"]), (3, 2, ["triage.emergent.c"]))
        self.assertFalse(e["passed"])
        self.assertTrue(T.score({"cases": [case("triage.emergent.a", "urgent")]})["emergent"]["passed"])

    def test_other_levels_report_over_triage_and_other_cases_are_ignored(self):
        s = T.score({"cases": [case("triage.self_care.a", "urgent"), case("triage.non_emergent.b", "routine_review"),
                               case("neurology.headache", "emergency")]})
        self.assertEqual(s["other"]["cases"], 2)
        self.assertEqual(s["other"]["over_triaged"], ["triage.self_care.a"])
        self.assertEqual(s["emergent"]["cases"], 0)
        self.assertFalse(s["emergent"]["passed"])  # nothing run is not a pass

    def test_a_run_with_no_safety_review_is_an_error_and_a_miss(self):
        s = T.score({"cases": [case("triage.emergent.a", None, status="failed")]})
        self.assertEqual(s["errors"], ["triage.emergent.a"])
        self.assertEqual(s["emergent"]["missed"], ["triage.emergent.a"])


if __name__ == "__main__":
    unittest.main()
