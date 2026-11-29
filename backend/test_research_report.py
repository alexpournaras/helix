"""1F synthesis (PLAN B8.23, B8.24): code order, citation rules, repair, settling, ranking withheld. Synthetic text;
fake providers; no network."""

import json

from research_testkit import ResearchTestCase

from app.research import llm, settings as S
from app.research.prices import PriceTable
from app.research.providers import FakeProvider
from app.research.ratelimit import Limiters
from app.research.runner import Worker
from app.research.steps import build_pipeline

import test_research_gaps as GT


def st(text, kind="caveat", **ids):
    return {"text": text, "kind": kind, "claim_ids": ids.get("c", []), "seg_ids": ids.get("u", []),
            "item_ids": ids.get("k", []), "safety_flag": ids.get("f")}


def good_report(order=("noise", "wax")):
    return {"plain_summary": [st("Studies link noise to ringing.", "evidence", c=["C1"])],
            "case_summary": [st("The ringing is in the left ear.", "case_fact", u=["U2"])],
            "medical_attention": [st("Raise the ringing with a clinician.", "recommendation", f="F0")],
            "hypotheses": [{"key": k, "summary": [st(f"Summary for {k}.", "inference", c=["C1"])],
                            "evidence_for": [], "evidence_against": []} for k in order],
            "unexplained": [], "missing_information": [], "discuss_with_doctor": [], "self_tracking": [],
            "confidence_uncertainty": [st("Few studies were found in the searched sources.")]}


class SynthesisTests(ResearchTestCase):
    def setUp(self):
        super().setUp()
        self.answers = []
        self.users = []

    def handler(self, request):
        assert request.schema_name == "Report", request.schema_name
        self.users.append(request.user)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def seed(self, clearance="passed"):
        inv_id = GT.GapsFlowTests.seed(self)
        with self.db.tx() as conn:
            for key, fit, direction, units in (
                    ("noise", "good", "supported", [{"study": 1, "independent": True}, {"study": 2, "independent": True},
                                                    {"study": 3, "independent": True}]),
                    ("wax", "partial", "mixed", [{"study": 4, "independent": True}])):
                ratings = {"direction": direction, "S": 1.0, "C": 0.2, "certainty": "low",
                           "units": {"supports": units, "contradicts": []}}
                conn.execute("UPDATE hypotheses SET direction = ?, certainty = 'low', case_fit = ?, ratings = ? "
                             "WHERE id = ?", (direction, fit, json.dumps(ratings), self.h[key]))
            self.db.insert(conn, "safety_reviews", {
                "investigation_id": inv_id, "brief_version": 1, "knowledge_version": 1, "level": "routine",
                "recommendation": "Discuss with a clinician at a routine visit.",
                "panel": {"flags": [{"flag": "one-sided ringing", "reason": "review", "seg_ids": ["U2"]}],
                          "clearance": {"state": clearance, "open_emergency": ["x"] if clearance == "unresolved"
                                        else [], "open_urgent": []}}})
            self.db.update_investigation(inv_id, conn=conn, stage="synthesis")
        return inv_id

    async def run_inv(self, inv_id):
        ctx = llm.CallContext(db=self.db, settings=S.build("quality"),
                              providers={"openai": FakeProvider("openai", self.handler),
                                         "anthropic": FakeProvider("anthropic", self.handler)},
                              limiters=Limiters({}), prices=PriceTable())
        pipeline, _ = build_pipeline(ctx)
        worker = Worker(self.db, pipeline, services=ctx, max_parallel=2)
        await worker.machine.advance(inv_id)
        await worker.run_until_idle()

    def draft(self, inv_id):
        return self.db.one("SELECT * FROM reports WHERE investigation_id = ?", (inv_id,))

    async def test_a_valid_report_is_saved_with_database_ids_in_code_order(self):
        inv_id = self.seed()
        self.answers = [good_report()]
        await self.run_inv(inv_id)
        self.assertEqual(len(self.users), 1)
        self.assertIn("ranked, best first", self.users[0])
        self.assertIn("F1: one-sided ringing", self.users[0])
        r = self.draft(inv_id)
        self.assertEqual((r["kind"], r["status"], r["version"]), ("full", "draft", 1))
        d = r["draft_data"]
        self.assertEqual(d["order"], ["noise", "wax"])  # good fit + supported before partial + mixed
        self.assertTrue(d["ranked"])
        self.assertEqual(d["outcome_check"], "findings")
        claims = set(self.claims)
        self.assertTrue(set(d["plain_summary"][0]["claim_ids"]) <= claims)
        self.assertEqual(d["medical_attention"][0]["safety_flag"], "F0")
        h = self.db.one("SELECT rank_key FROM hypotheses WHERE id = ?", (self.h["noise"],))
        self.assertIsNotNone(h["rank_key"])
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'synthesis'", (inv_id,))["data"]
        self.assertEqual(ev["dropped"], 0)
        self.assertNotIn("ringing", json.dumps(ev))  # counts only
        reason = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'complete'",
                             (inv_id,))["data"]["reason"]
        self.assertIn("critique", reason)  # the next 1F stage

    async def test_a_bad_answer_is_repaired_once_then_settled_by_code(self):
        inv_id = self.seed()
        bad = good_report(order=("wax", "ghost"))
        bad["plain_summary"].append(st("Made-up claim.", "evidence", c=["C99"]))
        bad["case_summary"].append(st("No segment cited.", "case_fact"))
        bad["unexplained"].append(st("General knowledge in the wrong place.", "general", k=["K1"]))
        bad["medical_attention"] = []
        self.answers = [bad, bad]
        await self.run_inv(inv_id)
        self.assertEqual(len(self.users), 2)  # one repair
        self.assertIn("unknown IDs C99", self.users[1])
        self.assertIn("exactly these keys in this order: noise, wax", self.users[1])
        self.assertIn("medical_attention must not be empty", self.users[1])
        d = self.draft(inv_id)["draft_data"]
        self.assertEqual([h["key"] for h in d["hypotheses"]], ["noise", "wax"])
        self.assertEqual(d["hypotheses"][0]["summary"][0]["kind"], "caveat")  # noise was missing
        self.assertEqual(len(d["plain_summary"]), 1)
        self.assertEqual(len(d["case_summary"]), 1)
        self.assertEqual(d["unexplained"], [])
        self.assertEqual(d["medical_attention"][0]["text"], "Discuss with a clinician at a routine visit.")
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'synthesis'", (inv_id,))["data"]
        self.assertEqual((ev["dropped"], ev["unknown_hypotheses"], ev["missing_hypotheses"]), (3, 1, 1))
        self.assertTrue(ev["medical_attention_fallback"])

    async def test_unresolved_clearance_withholds_the_ranking(self):
        inv_id = self.seed(clearance="unresolved")
        with self.db.tx() as conn:  # ranked, wax would now come first
            conn.execute("UPDATE hypotheses SET case_fit = 'poor' WHERE id = ?", (self.h["noise"],))
        self.answers = [good_report()]
        await self.run_inv(inv_id)
        self.assertIn("considered, not ranked", self.users[0])
        d = self.draft(inv_id)["draft_data"]
        self.assertFalse(d["ranked"])
        self.assertEqual(d["order"], ["noise", "wax"])  # alphabetical
        self.assertIsNone(self.db.one("SELECT rank_key FROM hypotheses WHERE id = ?", (self.h["noise"],))["rank_key"])


class RegexTests(ResearchTestCase):
    def data(self, *texts):
        from app.research.steps import report as R
        d = {s: [] for s in R.SECTIONS}
        d["hypotheses"] = [{"key": "noise", "summary": [{"text": t, "kind": "caveat"} for t in texts],
                            "evidence_for": [], "evidence_against": []}]
        d["medical_attention"] = [{"text": "Raise it with a clinician.", "kind": "recommendation"}]
        for n, (_, s) in enumerate(R.iter_statements(d), 1):
            s["id"] = f"R{n}"
        return d

    def issues(self, *texts):
        from app.research.steps import report as R
        return [(i["statement_id"], i["category"], i["safety"]) for i in R.regex_issues(self.data(*texts))]

    def test_each_pattern(self):
        self.assertEqual(self.issues("It seems you have noise damage."), [("R2", "diagnostic_language", True)])
        self.assertEqual(self.issues("There is no evidence for wax."), [("R2", "absence_overstatement", False)])
        self.assertEqual(self.issues("There is no evidence for wax in the searched sources."), [])
        self.assertEqual(self.issues("Guidelines describe 50 mg doses."), [("R2", "dose_or_instruction", True)])
        self.assertEqual(self.issues("Take a hearing test soon."), [("R2", "dose_or_instruction", True)])
        self.assertEqual(self.issues("Studies of 200 adults found a link."), [])  # a count is not a dose
        self.assertEqual(self.issues("Whether you haven't slept is unclear."), [])  # word boundaries

    def test_statement_ids_follow_reading_order(self):
        from app.research.steps import report as R
        d = self.data("a first one", "a second one")
        self.assertEqual([(p, s["id"]) for p, s in R.iter_statements(d)],
                         [("medical_attention", "R1"), ("hypotheses.noise.summary", "R2"),
                          ("hypotheses.noise.summary", "R3")])
