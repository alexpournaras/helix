"""1F: ranking and the outcome check (PLAN B8.23), pure code. No model calls, no health text."""

import unittest

from app.research import scoring


def hyp(key, kind="common", fit="good", direction="supported", certainty="low", S=1.0, units=None):
    sup = units if units is not None else [{"study": sum(map(ord, key)), "independent": True}]
    return {"id": sum(map(ord, key)), "key": key, "kind": kind, "case_fit": fit, "direction": direction,
            "certainty": certainty, "ratings": {"S": S, "units": {"supports": sup, "contradicts": []}}}


class RankingTests(unittest.TestCase):
    def test_red_flags_first_then_fit_direction_certainty_and_S(self):
        hs = [hyp("a", fit="partial", direction="supported", certainty="high"),
              hyp("b", fit="good", direction="mixed", certainty="high"),
              hyp("c", fit="good", direction="supported", certainty="low", S=2.0),
              hyp("d", fit="good", direction="supported", certainty="moderate"),
              hyp("e", fit="good", direction="supported", certainty="moderate", S=3.0),
              hyp("rf", kind="red_flag", fit="poor", direction="insufficient", certainty=None),
              hyp("p", fit="poor", direction="supported", certainty="high")]
        self.assertEqual([h["key"] for h in scoring.rank(hs)], ["rf", "e", "d", "c", "b", "a", "p"])

    def test_direction_and_fit_orders(self):
        dirs = [hyp(d, direction=d, certainty=None if d == "insufficient" else "low")
                for d in ("contradicted", "insufficient", "mixed", "supported")]
        self.assertEqual([h["key"] for h in scoring.rank(dirs)], ["supported", "mixed", "insufficient", "contradicted"])
        fits = [hyp(f, fit=f) for f in ("poor", "unknown", "partial", "good")] + [hyp("not_rated", fit=None)]
        # No case fit counts as unknown (then the key breaks the tie).
        self.assertEqual([h["key"] for h in scoring.rank(fits)], ["good", "partial", "not_rated", "unknown", "poor"])

    def test_ties_are_broken_by_key_so_the_order_is_stable(self):
        hs = [hyp("zeta"), hyp("alpha"), hyp("mid")]
        self.assertEqual([h["key"] for h in scoring.rank(hs)], ["alpha", "mid", "zeta"])
        self.assertEqual(scoring.rank(list(reversed(hs))), scoring.rank(hs))

    def test_rank_key_is_a_sortable_string(self):
        hs = scoring.rank([hyp("x"), hyp("y", fit="poor")])
        keys = [scoring.rank_key(h) for h in hs]
        self.assertEqual(keys, sorted(keys))


class OutcomeTests(unittest.TestCase):
    def units(self, *studies):
        return [{"study": s, "independent": True} for s in studies]

    def test_findings_when_some_hypothesis_has_evidence_and_three_units(self):
        hs = [hyp("a", units=self.units(1, 2)), hyp("b", direction="insufficient", certainty=None, units=self.units(3))]
        self.assertEqual(scoring.outcome_check(hs), "findings")

    def test_insufficient_when_every_non_red_flag_hypothesis_is_insufficient(self):
        hs = [hyp("a", direction="insufficient", certainty=None, units=self.units(1, 2)),
              hyp("b", direction="insufficient", certainty=None, units=self.units(3, 4)),
              hyp("rf", kind="red_flag", direction="supported", units=self.units(5))]
        self.assertEqual(scoring.outcome_check(hs), "insufficient_evidence")

    def test_insufficient_with_fewer_than_three_independent_units_in_total(self):
        dependent = [{"study": 9, "independent": False}]
        hs = [hyp("a", units=self.units(1, 2) + dependent), hyp("b", units=self.units(2))]  # study 2 counted once
        self.assertEqual(scoring.outcome_check(hs), "insufficient_evidence")

    def test_contradicting_units_count_too(self):
        h = hyp("a", units=self.units(1))
        h["ratings"]["units"]["contradicts"] = self.units(2, 3)
        self.assertEqual(scoring.outcome_check([h]), "findings")

    def test_no_hypotheses_is_insufficient(self):
        self.assertEqual(scoring.outcome_check([]), "insufficient_evidence")


if __name__ == "__main__":
    unittest.main()
