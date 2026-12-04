"""1F synthesis (PLAN B8.23, B8.24): code order, citation rules, repair, settling, ranking withheld. Synthetic text;
fake providers; no network."""

import json
import re

from tests.research_testkit import ResearchTestCase

from app.research import llm, settings as S
from app.research.prices import PriceTable
from app.research.providers import FakeProvider
from app.research.ratelimit import Limiters
from app.research.runner import Worker
from app.research.steps import build_pipeline, report as R

from tests import test_research_gaps as GT


def st(text, kind="caveat", **ids):
    return {"text": text, "kind": kind, "claim_ids": ids.get("c", []), "seg_ids": ids.get("u", []),
            "item_ids": ids.get("k", []), "flag_ids": [ids["f"]] if ids.get("f") else []}


def good_report(order=("noise", "wax")):
    return {"plain_summary": [st("Studies link noise to ringing.", "evidence", c=["C1"])],
            "case_summary": [st("The ringing is in the left ear.", "case_fact", u=["U2"])],
            "medical_attention": [st("Raise the ringing with a clinician.", "recommendation", f="F0")],
            "hypotheses": [{"key": k, "summary": [st(f"Summary for {k}.", "inference", c=["C1"])],
                            "evidence_for": [], "evidence_against": []} for k in order],
            "unexplained": [], "missing_information": [], "discuss_with_doctor": [], "self_tracking": [],
            "confidence_uncertainty": [st("Few studies were found in the searched sources.")]}


class ReportBase(ResearchTestCase):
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

    async def run_inv(self, inv_id, stop_at="critique", profile="quality"):
        ctx = llm.CallContext(db=self.db, settings=S.build(profile),
                              providers={"openai": FakeProvider("openai", self.handler),
                                         "anthropic": FakeProvider("anthropic", self.handler)},
                              limiters=Limiters({}), prices=PriceTable())
        pipeline, _ = build_pipeline(ctx, stop_at=stop_at)
        worker = Worker(self.db, pipeline, services=ctx, max_parallel=2)
        await worker.machine.advance(inv_id)
        await worker.run_until_idle()

    def draft(self, inv_id):
        return self.db.one("SELECT * FROM reports WHERE investigation_id = ?", (inv_id,))


class SynthesisTests(ReportBase):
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
        self.assertEqual(d["medical_attention"][0]["flag_ids"], ["F0"])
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


class CritiqueBase(ReportBase):
    """1F critique (B8.25): regexes, critics, the batched support check, the next stage."""

    def setUp(self):
        super().setUp()
        self.calls = []
        self.critic_issues = {}
        self.support = {"openai": "supported", "anthropic": "not_supported"}
        self.unrelated = lambda family, statement, cites: []
        self.fail_critic = None

    def ctx_handler(self, family):
        def h(request):
            self.calls.append((request.schema_name, family, request.system))
            if request.schema_name == "Report":
                r = good_report()
                r["hypotheses"][1]["summary"].append(st("You have wax in the ear.", "inference", c=["C1"]))
                return r
            if request.schema_name == "IssueSet":
                name = re.search(r"report review(?: \((\w+)\))?", request.system).group(1) or "combined"
                if name == self.fail_critic:
                    raise AssertionError("critic down")
                return {"issues": self.critic_issues.get(name, [])}
            if request.schema_name == "SupportBatch":
                ids = re.findall(r"^(S\d+) \(cites ([^)]*)\)", request.user, re.M)
                return {"items": [{"statement": i, "verdict": self.support[family],
                                   "unrelated": self.unrelated(family, i, cites.split(", ")), "note": ""}
                                  for i, cites in ids]}
            raise AssertionError(request.schema_name)
        return h

    async def run_inv(self, inv_id, stop_at="revising", profile="quality"):
        ctx = llm.CallContext(db=self.db, settings=S.build(profile),
                              providers={"openai": FakeProvider("openai", self.ctx_handler("openai")),
                                         "anthropic": FakeProvider("anthropic", self.ctx_handler("anthropic"))},
                              limiters=Limiters({}), prices=PriceTable())
        if profile != "quality":
            self.db.update_investigation(inv_id, settings_snapshot=S.build(profile).model_dump(mode="json"))
        pipeline, _ = build_pipeline(ctx, stop_at=stop_at)
        worker = Worker(self.db, pipeline, services=ctx, max_parallel=2)
        await worker.machine.advance(inv_id)
        await worker.run_until_idle()

    def reason(self, inv_id):
        return self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'complete'",
                           (inv_id,))["data"]["reason"]



class CritiqueTests(CritiqueBase):
    async def test_quality_critics_regexes_and_support_lead_to_revising(self):
        inv_id = self.seed()
        self.critic_issues = {"evidence": [{"statement_id": "R1", "category": "overreach", "severity": "minor"},
                                           {"statement_id": "R1", "category": "overreach", "severity": "major"},
                                           {"statement_id": "R99", "category": "other", "severity": "minor"}],
                              "safety": [{"statement_id": None, "category": "missing_population_caveat",
                                          "severity": "major"}]}
        await self.run_inv(inv_id)
        critics = sorted(re.search(r"\((\w+)\)", s).group(1) for n, _, s in self.calls if n == "IssueSet")
        self.assertEqual(critics, ["evidence", "evidence", "reasoning", "safety"])  # R99: one repair
        r = self.draft(inv_id)
        issues = {(i["statement_id"], i["category"]): i for i in r["issues"]}
        self.assertEqual(issues[("R1", "overreach")]["severity"], "major")  # merged, the most severe kept
        self.assertTrue(issues[(None, "missing_population_caveat")]["safety"])
        diag = [i for i in r["issues"] if i["category"] == "diagnostic_language"]
        self.assertEqual([(i["origin"], i["severity"], i["safety"]) for i in diag], [("regex", "critical", True)])
        self.assertTrue(r["support_checks"])
        self.assertTrue(all(c["verdict"] == "not_supported" and len(c["votes"]) == 2 for c in r["support_checks"]))
        self.assertIn("misattributed", {i["category"] for i in r["issues"] if i["origin"] == "support"})
        self.assertEqual(r["review_incomplete"], 0)
        self.assertIn("revising", self.reason(inv_id))
        for kind in ("critic", "support", "critique"):
            for e in self.db.query("SELECT data FROM events WHERE investigation_id = ? AND kind = ?", (inv_id, kind)):
                self.assertNotIn("wax", json.dumps(e["data"]).lower())

    async def test_a_failed_critic_marks_the_review_incomplete_and_the_run_goes_on(self):
        inv_id = self.seed()
        self.fail_critic = "reasoning"
        self.support = {"openai": "supported", "anthropic": "supported"}
        await self.run_inv(inv_id)
        r = self.draft(inv_id)
        self.assertEqual(r["review_incomplete"], 1)
        self.assertEqual(self.db.investigation(inv_id)["status"], "complete")
        self.assertIn("revising", self.reason(inv_id))  # the regex's critical issue is still open

    async def test_budget_runs_one_combined_critic_and_one_support_call(self):
        inv_id = self.seed()
        self.support = {"openai": "supported", "anthropic": "supported"}
        await self.run_inv(inv_id, profile="budget")
        names = [n for n, _, _ in self.calls]
        self.assertEqual((names.count("IssueSet"), names.count("SupportBatch")), (1, 1))
        keys = [t["key"] for t in self.db.query("SELECT key FROM research_tasks WHERE investigation_id = ? AND "
                                                "step = 'critic'", (inv_id,))]
        self.assertEqual(keys, ["critic:v1i0:combined"])
        self.assertEqual({f for n, f, _ in self.calls}, {"openai"})


class ReviseTests(CritiqueBase):
    """1F revise and recheck (B8.26): IDs kept, the recheck scoped to what changed, the iteration limit."""

    def ctx_handler(self, family):
        base = super().ctx_handler(family)

        def h(request):
            if request.schema_name == "Report" and "Issues to resolve" in request.user:
                self.calls.append(("Revise", family, request.user))
                r = good_report()
                if self.fix:
                    r["hypotheses"][1]["summary"].append(st("Wax is one possible explanation.", "inference", c=["C1"]))
                else:
                    r["hypotheses"][1]["summary"].append(st("You have wax in the ear.", "inference", c=["C1"]))
                return r
            return base(request)
        return h

    def setUp(self):
        super().setUp()
        self.fix = True
        self.support = {"openai": "supported", "anthropic": "supported"}

    async def test_a_revision_resolves_the_issue_keeps_ids_and_rechecks_only_the_change(self):
        inv_id = self.seed()
        await self.run_inv(inv_id, stop_at="final_check")
        r = self.draft(inv_id)
        self.assertEqual(len(r["resolutions"]), 1)
        res = r["resolutions"][0]
        self.assertEqual(len(res["changed"]), 1)  # only the fixed statement got a new ID
        self.assertIn("diagnostic_language", [i["category"] for i in res["issues"]])
        ids = [s["id"] for _, s in R.iter_statements(r["draft_data"])]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn(res["changed"][0], ids)
        self.assertNotIn("diagnostic_language", [i["category"] for i in r["issues"]])
        critics = [n for n, _, _ in self.calls if n == "IssueSet"]
        self.assertEqual(len(critics), 6)  # three critics, then three on the changed section
        recheck = [t["payload"] for t in self.db.query("SELECT payload FROM research_tasks WHERE investigation_id = ? "
                                                         "AND step = 'support' AND key LIKE 'support:v1i1:%'", (inv_id,))]
        pairs = [p for t in recheck for p in t["statements"]]
        self.assertTrue(pairs)
        self.assertEqual({sid for sid, _ in pairs}, {res["changed"][0]})  # only the changed statement
        self.assertIn("final_check", self.reason(inv_id))

    async def test_the_recheck_critic_sees_the_whole_report_and_judges_only_the_change(self):
        # 12-04 live (investigation 2): the recheck critic saw only the changed sections, not medical_attention,
        # and raised `missing_medical_attention`, which withheld the report.
        inv_id = self.seed()
        seen = []
        base = self.ctx_handler

        def spy(family):
            h = base(family)

            def inner(request):
                if request.schema_name == "IssueSet":
                    seen.append(request.user)
                return h(request)
            return inner
        self.ctx_handler = spy
        await self.run_inv(inv_id, stop_at="final_check", profile="budget")
        r = self.draft(inv_id)
        paths = self.db.one("SELECT payload FROM research_tasks WHERE investigation_id = ? AND key = "
                            "'critic:v1i1:combined'", (inv_id,))["payload"]["paths"]
        where = {s["id"]: path for path, s in R.iter_statements(r["draft_data"])}
        self.assertTrue(set(r["resolutions"][0]["changed"]) <= {x for x, p in where.items() if p in paths})
        recheck = seen[-1]
        self.assertIn("Recheck:", recheck)
        for sid, path in where.items():  # every statement is shown, those in the changed sections marked
            line = re.search(rf"^{sid} \[([^\]]*)\]", recheck, re.M)
            self.assertIsNotNone(line, sid)
            self.assertEqual(line.group(1).endswith("; under review"), path in paths, sid)
        self.assertTrue(any(p.startswith("medical_attention") for p in where.values()))
        self.assertNotIn("Recheck:", seen[0])

    async def test_a_recheck_critic_issue_on_an_unchanged_statement_is_out_of_scope(self):
        inv_id = self.seed()
        base = self.ctx_handler
        n = {"critic": 0}

        def second_call(family):
            h = base(family)

            def inner(request):
                if request.schema_name == "IssueSet":
                    n["critic"] += 1
                    if n["critic"] == 2:  # the recheck: R1 (plain_summary) was not changed
                        return {"issues": [
                            {"statement_id": "R1", "category": "overreach", "severity": "major", "note": "n"},
                            {"statement_id": None, "category": "missed_alternative", "severity": "minor",
                             "note": "n"}]}
                return h(request)
            return inner
        self.ctx_handler = second_call
        await self.run_inv(inv_id, stop_at="final_check", profile="budget")
        r = self.draft(inv_id)
        self.assertEqual(n["critic"], 2)
        self.assertNotIn("R1", r["resolutions"][0]["changed"])
        recheck = [i for i in r["issues"] if i["origin"] == "critic.combined"]
        self.assertEqual([(i["statement_id"], i["category"]) for i in recheck], [(None, "missed_alternative")])
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'critic' AND message = "
                         "'critic:v1i1:combined'", (inv_id,))["data"]
        self.assertEqual(ev["out_of_scope"], 1)

    async def test_iterations_stop_at_the_limit(self):
        inv_id = self.seed()
        self.fix = False  # the revision keeps the diagnostic statement
        await self.run_inv(inv_id, stop_at="final_check")
        r = self.draft(inv_id)
        self.assertEqual(len(r["resolutions"]), 3)  # quality: review.max_iterations 3
        self.assertIn("diagnostic_language", [i["category"] for i in r["issues"]])
        self.assertEqual(r["resolutions"][1]["changed"], [])  # same text: same IDs, nothing to recheck
        self.assertIn("final_check", self.reason(inv_id))

    async def test_budget_revises_once(self):
        inv_id = self.seed()
        self.fix = False
        await self.run_inv(inv_id, stop_at="final_check", profile="budget")
        self.assertEqual(len(self.draft(inv_id)["resolutions"]), 1)

    async def test_a_failed_revision_marks_the_review_incomplete(self):
        inv_id = self.seed()
        base = self.ctx_handler

        def broken(family):
            h = base(family)

            def inner(request):
                if request.schema_name == "Report" and "Issues to resolve" in request.user:
                    raise AssertionError("writer down")
                return h(request)
            return inner
        self.ctx_handler = broken
        await self.run_inv(inv_id, stop_at="final_check")
        r = self.draft(inv_id)
        self.assertEqual((r["review_incomplete"], r["resolutions"]), (1, []))
        self.assertIn("final_check", self.reason(inv_id))


class FinalCheckTests(CritiqueBase):
    """1F final check (B8.27): a fresh reader of the report and its quotes only; a critical issue goes back to
    revising while iterations are left."""

    def setUp(self):
        super().setUp()
        self.support = {"openai": "supported", "anthropic": "supported"}
        self.final_answers = []
        self.final_users = []

    def ctx_handler(self, family):
        base = super().ctx_handler(family)

        def h(request):
            if request.schema_name == "IssueSet" and "Step: final check" in request.system:
                self.final_users.append(request.user)
                return {"issues": self.final_answers.pop(0) if self.final_answers else []}
            if request.schema_name == "Report" and "Issues to resolve" in request.user:
                r = good_report()  # the revision drops the diagnostic statement
                if "final_check" in request.user or "overreach" in request.user:
                    r["plain_summary"][0]["text"] = "Some studies link noise to ringing."  # and fixes R1
                return r
            return base(request)
        return h

    async def test_the_final_reader_sees_only_the_report_and_quotes(self):
        inv_id = self.seed()
        await self.run_inv(inv_id, stop_at="finalizing")
        self.assertEqual(len(self.final_users), 1)
        user = self.final_users[0]
        self.assertIn("Quotes:", user)
        self.assertNotIn("Cited claims:", user)  # not the critics' material, no ratings
        self.assertNotIn("F1:", user)  # only the safety findings a statement cites (final_check.v3)
        self.assertNotIn("weight", user)
        r = self.draft(inv_id)
        self.assertEqual(r["final_check"]["issues"], 0)
        self.assertIn("finalizing", self.reason(inv_id))

    async def test_a_critical_final_issue_is_revised_again_while_iterations_are_left(self):
        inv_id = self.seed()
        self.final_answers = [[{"statement_id": "R1", "category": "overreach", "severity": "critical"}], []]
        await self.run_inv(inv_id, stop_at="finalizing")
        r = self.draft(inv_id)
        self.assertEqual(len(self.final_users), 2)
        self.assertEqual(len(r["resolutions"]), 2)  # the critique's revision, then the final check's
        self.assertNotIn("final_check", {i["origin"] for i in r["issues"] if i["severity"] == "critical"})
        self.assertIn("finalizing", self.reason(inv_id))

    async def test_no_iterations_left_goes_on_to_finalizing(self):
        inv_id = self.seed()
        self.final_answers = [[{"statement_id": "R1", "category": "overreach", "severity": "critical"}]] * 3
        await self.run_inv(inv_id, stop_at="finalizing", profile="budget")  # one revision, already used
        r = self.draft(inv_id)
        self.assertEqual((len(r["resolutions"]), len(self.final_users)), (1, 1))
        self.assertIn("final_check", {i["origin"] for i in r["issues"] if i["severity"] == "critical"})
        self.assertIn("finalizing", self.reason(inv_id))


class RoutingTests(ReportBase):
    async def test_mixed_ids_are_routed_and_long_sections_trimmed(self):
        # 1F live check: the writer put several F flags in claim_ids and wrote eight evidence_for statements.
        inv_id = self.seed()
        r = good_report()
        r["medical_attention"] = [st("Raise the one-sided ringing.", "recommendation", c=["F0", "F1"])]
        r["hypotheses"][0]["evidence_for"] = [st(f"Finding {n} on noise.", "evidence", c=["C1"]) for n in range(8)]
        self.answers = [r]
        await self.run_inv(inv_id, stop_at="critique")
        self.assertEqual(len(self.users), 1)  # no repair needed
        d = self.draft(inv_id)["draft_data"]
        self.assertEqual((d["medical_attention"][0]["flag_ids"], d["medical_attention"][0]["claim_ids"]),
                         (["F0", "F1"], []))
        self.assertEqual(len(d["hypotheses"][0]["evidence_for"]), 3)
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'synthesis'", (inv_id,))["data"]
        self.assertEqual(ev["trimmed"], 5)


class SupportV2Tests(CritiqueBase):
    """support.v2 (1F live check): one verdict per statement on all its claims, unrelated citations removed."""

    def test_batches_never_split_a_statement(self):
        from app.research.steps import critique as C
        units = [["R1", [1, 2, 3]], ["R2", [4]], ["R3", [5, 6]], ["R4", [7]]]
        self.assertEqual([[u[0] for u in b] for b in C.support_batches(units, 3)], [["R1"], ["R2", "R3"], ["R4"]])
        self.assertEqual(C.support_batches([], 20), [])

    def test_unrelated_citations_are_dropped_and_the_statement_kept(self):
        from app.research.steps import critique as C
        data = {s: [] for s in R.SECTIONS}
        data["hypotheses"] = []
        data["plain_summary"] = [{"id": "R1", "text": "x", "kind": "evidence", "claim_ids": [1, 2]},
                                 {"id": "R2", "text": "y", "kind": "evidence", "claim_ids": [3]},
                                 {"id": "R3", "text": "z", "kind": "evidence", "claim_ids": [4, 5]}]
        checks = [{"statement_id": "R1", "claim_id": 1, "verdict": "supported", "unrelated": False},
                  {"statement_id": "R1", "claim_id": 2, "verdict": "supported", "unrelated": True},
                  {"statement_id": "R2", "claim_id": 3, "verdict": "partial", "unrelated": True},  # its only claim
                  {"statement_id": "R3", "claim_id": 4, "verdict": "not_supported", "unrelated": True},
                  {"statement_id": "R3", "claim_id": 5, "verdict": "not_supported", "unrelated": False}]
        self.assertEqual(C.drop_unrelated(data, checks), 1)
        self.assertEqual([s["claim_ids"] for s in data["plain_summary"]], [[1], [3], [4, 5]])
        issues = {(i["statement_id"], i["category"]) for i in C.support_issues(checks)}
        self.assertEqual(issues, {("R2", "overreach"), ("R3", "misattributed")})  # R1 is supported

    async def test_one_call_judges_each_statement_on_all_its_claims(self):
        inv_id = self.seed()
        self.support = {"openai": "supported", "anthropic": "supported"}
        users = []
        base = self.ctx_handler

        def spy(family):
            h = base(family)

            def inner(request):
                if request.schema_name == "SupportBatch":
                    users.append(request.user)
                return h(request)
            return inner
        self.ctx_handler = spy
        self.unrelated = lambda family, statement, cites: cites[1:]  # every claim but the first is unrelated
        with self.db.tx() as conn:  # a second claim on noise, so a statement can cite two
            conn.execute("INSERT INTO claim_links (claim_id, hypothesis_id, origin, direction, strength, case_match) "
                         "VALUES (?, ?, 'extract', 'supports', 'weak', 'high')", (self.claims[1], self.h["wax"]))
        orig = good_report

        def two_claims(order=("noise", "wax")):
            r = orig(order)
            r["plain_summary"][0]["claim_ids"] = ["C1", "C2"]
            return r
        RT_good, globals()["good_report"] = good_report, two_claims
        try:
            await self.run_inv(inv_id, profile="budget")
        finally:
            globals()["good_report"] = RT_good
        self.assertEqual(len(users), 1)
        self.assertIn("Cited claims:", users[0])
        self.assertRegex(users[0], r"S\d+ \(cites Q1, Q2\)")
        self.assertEqual(users[0].count("Quote:"), len(set(re.findall(r"^(Q\d+):", users[0], re.M))))  # once each
        r = self.draft(inv_id)
        self.assertEqual(len(r["draft_data"]["plain_summary"][0]["claim_ids"]), 1)  # the unrelated one dropped
        self.assertNotIn("misattributed", {i["category"] for i in r["issues"]})
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'critique'", (inv_id,))["data"]
        self.assertEqual(ev["uncited"], 1)


class SupportLabelTests(ResearchTestCase):
    def test_an_answer_that_copies_statement_text_is_mapped_to_the_labels_in_order(self):
        from app.research.schemas import SupportBatch
        from app.research.steps import critique as C
        cited = {"S1": ["Q1"], "S2": ["Q2"], "S3": ["Q1"]}
        texts = {"S1": "Same sentence.", "S2": "Other one.", "S3": "Same sentence."}
        b = SupportBatch.model_validate({"items": [
            {"statement": "same sentence", "verdict": "supported"}, {"statement": "S2", "verdict": "partial"},
            {"statement": "Same sentence.", "verdict": "partial"}]})
        C.support_validator(cited, texts)(b)
        self.assertEqual([i.statement for i in b.items], ["S1", "S2", "S3"])
        bad = SupportBatch.model_validate({"items": [{"statement": "S1", "verdict": "supported", "unrelated": ["Q2"]},
                                                     {"statement": "S2", "verdict": "supported"},
                                                     {"statement": "S3", "verdict": "supported"}]})
        with self.assertRaisesRegex(ValueError, "S1: Q2"):
            C.support_validator(cited, texts)(bad)


class RepairThresholdTests(ReportBase):
    """A repair is a whole second report: only structural problems or many failing statements get one."""

    async def test_a_few_failing_statements_are_dropped_without_a_repair(self):
        inv_id = self.seed()
        r = good_report()
        r["hypotheses"][1]["evidence_against"] = [st("An inference with no claim.", "inference")]
        r["plain_summary"].append(st("Evidence with no claim.", "evidence"))
        self.answers = [r]
        await self.run_inv(inv_id)
        self.assertEqual(len(self.users), 1)
        d = self.draft(inv_id)["draft_data"]
        self.assertEqual((len(d["plain_summary"]), d["hypotheses"][1]["evidence_against"]), (1, []))

    async def test_many_failing_statements_get_one_repair(self):
        inv_id = self.seed()
        r = good_report()
        r["plain_summary"] += [st(f"Evidence {n} with no claim.", "evidence") for n in range(R.REPAIR_MIN_STATEMENT_PROBLEMS)]
        self.answers = [r, good_report()]
        await self.run_inv(inv_id)
        self.assertEqual(len(self.users), 2)


class FinalMaterialTests(ReportBase):
    def test_the_final_reader_sees_what_each_statement_cites(self):
        # final_check.v1 showed paper quotes only: statements resting on knowledge items came out "unsupported".
        from app.research.steps import critique as C
        inv_id = self.seed()
        with self.db.tx() as conn:
            k = self.db.insert(conn, "knowledge_items", {"investigation_id": inv_id, "version": 1, "kind": "evaluation",
                                                        "key": "otoscopy", "text": "Ear examination (otoscopy)",
                                                        "origin": "curated", "trust": "curated"})
        data = {s: [] for s in R.SECTIONS}
        data["hypotheses"] = []
        data["case_summary"] = [{"id": "R1", "text": "Ringing in the left ear.", "kind": "case_fact", "claim_ids": [],
                                 "seg_ids": ["U2"], "item_ids": [], "flag_ids": []}]
        data["discuss_with_doctor"] = [{"id": "R2", "text": "Guidelines describe an ear examination.", "kind": "general",
                                        "claim_ids": [], "seg_ids": [], "item_ids": [k], "flag_ids": []}]
        data["medical_attention"] = [{"id": "R3", "text": "See a clinician routinely.", "kind": "recommendation",
                                      "claim_ids": [], "seg_ids": [], "item_ids": [], "flag_ids": ["F0", "F1"]}]
        data["safety_flags"] = {"F0": {"flag": "safety review", "level": "routine", "reason": "Routine review."},
                                "F1": {"flag": "one-sided ringing", "reason": "review", "seg_ids": ["U2"]}}
        with self.db.read() as conn:
            text = C.final_material(conn, data, inv_id)
        self.assertIn(f"R2 [discuss_with_doctor; general; cites K{k}]", text)
        self.assertIn(f"K{k}: [curated, evaluation] Ear examination (otoscopy)", text)
        self.assertIn("R3 [medical_attention; recommendation; cites F0, F1]", text)  # v2 left the safety review out
        self.assertIn("F0: safety review (level routine): Routine review.", text)
        self.assertIn("F1: one-sided ringing: review", text)
        self.assertIn("The person's own words:", text)
        self.assertRegex(text, r"\nU2: \S")
        with self.db.read() as conn:
            critic = C.report_material(conn, data, investigation_id=inv_id)
            self.assertIn("Ear examination (otoscopy)", critic)
            # critic.*.v1 listed U2 by ID only: a statement citing the person's words could not be checked.
            self.assertIn("The person's own words:", critic)
            self.assertRegex(critic, r"\nU2: \S")
            recheck = C.report_material(conn, data, ["discuss_with_doctor"], investigation_id=inv_id)
        self.assertIn("R3 [medical_attention; recommendation; cites F0, F1] See a clinician routinely.", recheck)
        self.assertIn(f"R2 [discuss_with_doctor; general; cites item {k}; under review]", recheck)
