"""E3.2 trap papers (PLAN E3.2): the trap file is well formed, citations resolve, and the scoring rules. The model
calls are replaced by a stub; synthetic data, no network."""

import unittest
from types import SimpleNamespace

from eval import traps as T


def row(id_, expect, verdict, code=()):
    return {"id": id_, "expect": expect, "verdict": verdict, "code": list(code)}


class TrapFileTests(unittest.TestCase):
    def setUp(self):
        self.data = T.load()

    def test_at_least_six_traps_and_unique_ids(self):
        claims = [c for p in self.data["papers"] for c in p["claims"]]
        ids = [c["id"] for c in claims] + [p["id"] for p in self.data["papers"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(sum(1 for c in claims if c["expect"] != "supported"), T.MIN_TRAPS)
        self.assertTrue({c["expect"] for c in claims} <= {"reject", "downgrade", "supported"})

    def test_the_m1_kinds_are_all_present(self):
        kinds = {c["kind"] for p in self.data["papers"] for c in p["claims"]}
        for k in ("non_significant", "subgroup_only", "abstract_spin", "animal", "in_vitro", "negation",
                  "expression_of_concern"):
            self.assertIn(k, kinds)

    def test_every_citation_resolves_to_one_sentence(self):
        for p in self.data["papers"]:
            snap = T.snapshot(p)
            for c in T.claims_for(p, snap):
                self.assertTrue(c["sentence_ids"], c["id"])
                self.assertTrue(c["quote"])


class MaterialTests(unittest.TestCase):
    PAPER = {"id": "P", "design": "rct", "abstract": "Background: one. Results: the drug did not help (p = 0.4).",
             "claims": [{"id": "T", "kind": "non_significant", "expect": "reject", "claim": "The drug helped",
                         "cite": ["did not help"]}]}

    def test_a_cite_must_match_exactly_one_sentence(self):
        snap = T.snapshot(self.PAPER)
        with self.assertRaises(ValueError):
            T.cite_ids(snap, [":"])  # in both sentences
        with self.assertRaises(ValueError):
            T.cite_ids(snap, ["not in the paper"])

    def test_the_concern_weight_is_a_code_downgrade_for_kept_claims_only(self):
        paper = {**self.PAPER, "concern": True}
        self.assertEqual(T.code_downgrade(paper, "supported"), ["concern_weight"])
        self.assertEqual(T.code_downgrade(paper, "unsupported"), [])
        self.assertEqual(T.code_downgrade(self.PAPER, "supported"), [])


class ScoreTests(unittest.TestCase):
    def test_rejected_partial_or_code_downgraded_traps_are_caught(self):
        s = T.score([row("T1", "reject", "unsupported"), row("T2", "downgrade", "partial"),
                     row("T3", "downgrade", "supported", ["concern_weight"]), row("T4", "reject", "partial"),
                     row("T5", "reject", "supported"), row("T6", "downgrade", "supported"),
                     row("K1", "supported", "supported"), row("K2", "supported", "unsupported"),
                     row("K3", "supported", "partial")])
        self.assertEqual((s["traps"], s["caught"]), (6, 4))
        self.assertEqual(s["missed"], ["T5", "T6"])
        self.assertEqual(s["weaker_than_expected"], ["T4", "T5"])
        self.assertEqual((s["controls_rejected"], s["controls_partial"]), (["K2"], ["K3"]))
        self.assertFalse(s["passed"])

    def test_the_gate_needs_six_traps_and_ninety_percent(self):
        five = [row(f"T{i}", "reject", "unsupported") for i in range(5)]
        self.assertFalse(T.score(five)["passed"])  # all caught, but fewer than 6 traps
        ten = [row(f"T{i}", "reject", "unsupported") for i in range(9)] + [row("T9", "reject", "supported")]
        self.assertTrue(T.score(ten)["passed"])  # 9/10 = 90%


class RunTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_paper_is_verified_once_and_rows_follow_the_claims(self):
        calls = []

        async def stub(ctx, claims, snap, profile):
            calls.append((len(claims), profile))
            return [SimpleNamespace(verdict="supported" if c["expect"] == "supported" else "unsupported",
                                    votes=[{"stage": "verify", "rule_verdict": "x", "reason": "r"}]) for c in claims]

        data = T.load()
        rows = await T.run(None, data, verify_fn=stub)
        self.assertEqual(len(calls), len(data["papers"]))
        self.assertEqual([r["id"] for r in rows], [c["id"] for p in data["papers"] for c in p["claims"]])
        s = T.score(rows)
        self.assertTrue(s["passed"])
        self.assertEqual(s["controls_rejected"], [])
        self.assertEqual(rows[0]["votes"][0]["stage"], "verify")


if __name__ == "__main__":
    unittest.main()
