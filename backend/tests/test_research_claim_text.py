"""How a claim's effect is written for the verifier and the reviewer (12-13 E3.3: a range across studies, stored in the
CI fields, read as "95% CI 5.0 to 100.0"; a missing value read as "None"). Synthetic text only."""

from tests.research_testkit import ResearchTestCase

from app.research.steps.verification import claim_text


class ClaimTextTests(ResearchTestCase):
    def test_a_range_is_not_called_a_confidence_interval(self):
        c = {"claim": "Rates ranged from 5% to 100%.", "effect": {"measure": "screening rate range (%)", "value": None,
                                                                   "ci_low": 5.0, "ci_high": 100.0, "p": None}}
        text = claim_text(c)
        self.assertIn("range 5.0 to 100.0", text)
        self.assertNotIn("CI", text)
        self.assertNotIn("None", text)

    def test_a_confidence_interval_stays(self):
        c = {"claim": "x", "effect": {"measure": "OR", "value": 1.5, "ci_low": 1.1, "ci_high": 2.0, "p": "0.01"},
             "population": "adults"}
        self.assertEqual(claim_text(c), "x (effect: OR 1.5, 95% CI 1.1 to 2.0, p 0.01) — population: adults")
