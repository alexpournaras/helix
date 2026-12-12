"""1F finalize (PLAN B8.26 end of review, B8.28, B17.5 item 6): closing the review, publication gates, outcomes,
the Markdown, the record, the compact level and the hard stop. Synthetic text; fake providers; no network."""

import json
import tempfile
from pathlib import Path

from tests.research_testkit import ResearchTestCase

from app.research import llm, safety_rules as SR, settings as S
from app.research.prices import PriceTable
from app.research.providers import FakeProvider
from app.research.ratelimit import Limiters
from app.research.runner import Worker
from app.research.steps import build_pipeline, finalize as F
from app.research.steps import report as R

from tests import test_research_report as RT
from app.research.db import now


def statement(sid, text="A statement.", kind="caveat", **ids):
    return {"id": sid, "text": text, "kind": kind, "claim_ids": ids.get("c", []), "seg_ids": [], "item_ids": [],
            "flag_ids": ids.get("f", [])}


def draft():
    d = {s: [] for s in R.SECTIONS}
    d["plain_summary"] = [statement("R1", "Studies link noise to ringing.", "evidence", c=[1])]
    d["medical_attention"] = [statement("R2", "Raise it with a clinician.", "recommendation", f=["F0"])]
    d["hypotheses"] = [{"key": "noise", "summary": [statement("R3", "Noise is a likely cause.", "inference", c=[1])],
                        "evidence_for": [statement("R4", "A cohort found a link.", "evidence", c=[2])],
                        "evidence_against": []}]
    d["confidence_uncertainty"] = [statement("R5", "Few studies.")]
    d["safety_flags"] = {"F0": {"flag": "safety review", "level": "routine", "reason": "See a clinician routinely."}}
    return d


def issue(sid, category, severity, safety=False, origin="critic.combined"):
    return {"statement_id": sid, "category": category, "severity": severity, "safety": safety, "origin": origin,
            "note": ""}


class CloseReviewTests(ResearchTestCase):
    def close(self, issues, checks=(), incomplete=False):
        return F.close_review(draft(), list(issues), list(checks), review_incomplete=incomplete)

    def ids(self, data):
        return [s["id"] for _, s in R.iter_statements(data)]

    def test_a_not_supported_statement_is_left_out_without_a_caveat(self):
        c = self.close([issue("R4", "misattributed", "major", origin="support")],
                       [{"statement_id": "R4", "claim_id": 2, "verdict": "not_supported"}])
        self.assertNotIn("R4", self.ids(c["data"]))
        self.assertFalse(any("removed here" in s["text"] for _, s in R.iter_statements(c["data"])))
        self.assertEqual(c["known_limitations"], [])  # counted once by the renderer, not as an issue
        self.assertEqual((c["log"]["replaced"], c["safety_stop"], c["critical"]), (1, [], []))

    def test_critical_and_safety_issues_on_a_statement_remove_it(self):
        c = self.close([issue("R1", "overreach", "critical"), issue("R3", "unsafe_recommendation", "major", True)])
        self.assertNotIn("R1", self.ids(c["data"]))
        self.assertEqual(c["data"]["hypotheses"][0]["summary"][0]["kind"], "caveat")  # emptied summary
        self.assertEqual((c["log"]["removed"], c["safety_stop"], c["critical"]), (2, [], []))

    def test_minor_and_major_issues_go_to_known_limitations(self):
        c = self.close([issue("R1", "overreach", "major"), issue("R5", "other", "minor"),
                        issue("R1", "population_mismatch", "major")])
        self.assertEqual(len(c["known_limitations"]), 3)
        self.assertIn("R1", self.ids(c["data"]))

    def test_an_incomplete_review_removes_statements_with_blocking_issues(self):
        c = self.close([issue("R1", "overreach", "major"), issue("R5", "other", "minor")], incomplete=True)
        self.assertNotIn("R1", self.ids(c["data"]))
        self.assertEqual([i["statement_id"] for i in c["known_limitations"]], ["R5"])

    def test_gates_for_what_removal_cannot_fix(self):
        c = self.close([issue(None, "missing_medical_attention", "critical", True)])
        self.assertEqual(len(c["safety_stop"]), 1)
        c = self.close([issue("R2", "ignored_red_flag", "major", True)])  # removing R2 would not add the red flag
        self.assertEqual(len(c["safety_stop"]), 1)
        c = self.close([issue(None, "inconsistency", "critical")])
        self.assertEqual((len(c["critical"]), c["safety_stop"]), (1, []))
        c = self.close([issue(None, "missing_population_caveat", "minor", True)])
        self.assertEqual((c["safety_stop"], len(c["known_limitations"])), ([], 1))

    def test_removing_the_only_medical_attention_statement_falls_back_to_the_safety_review(self):
        c = self.close([issue("R2", "diagnostic_language", "critical", True, origin="regex")])
        self.assertEqual(c["data"]["medical_attention"][0]["text"], "See a clinician routinely.")
        self.assertTrue(c["log"]["medical_attention_fallback"])


class PopulationCaveatTests(ResearchTestCase):
    # Heartburn 12-12 (your note of 12-11): "medical treatment, refractory GERD management" was listed for a pregnant
    # person without the pregnancy caveat that synthesis.v4 asks for. Code adds it to any treatment topic that lacks it.
    def st(self, text):
        return {"id": "R1", "text": text, "kind": "recommendation"}

    def test_a_treatment_topic_without_the_caveat_gets_it(self):
        out = F.with_population_caveats([self.st("Guidelines describe medical treatment as a follow-up topic.")],
                                        ["pregnancy"])
        self.assertEqual(out[0]["text"], "Guidelines describe medical treatment as a follow-up topic. "
                         + F.POPULATION_CAVEATS["pregnancy"])

    def test_statements_that_have_it_or_name_no_treatment_are_kept(self):
        kept = [self.st("In pregnancy, guidelines describe medicines as a topic for the prenatal team."),
                self.st("Guidelines describe blood pressure checks as an option.")]
        self.assertEqual(F.with_population_caveats(kept, ["pregnancy"]), kept)
        treat = [self.st("Guidelines describe surgery as an option.")]
        self.assertEqual(F.with_population_caveats(treat, []), treat)
        self.assertIn("child", F.with_population_caveats(treat, ["child"])[0]["text"])


class ReviewNoteTests(ResearchTestCase):
    # Your note of 12-12 (cardiovascular): "3 statements with no support (major)" can't be found in the text; mark them
    # where they appear. Minor issues stay only in Known limitations.
    def test_major_issues_are_marked_on_their_statement(self):
        notes = F.review_notes([issue("R1", "unsupported", "major"), issue("R1", "overreach", "major"),
                                issue("R2", "overreach", "minor"), issue(None, "missed_alternative", "major")])
        self.assertEqual(notes, {"R1": "*(Review note: no support in the cited source; wording that goes further "
                                       "than the evidence.)*"})
        refs = F.Refs({}, {}, {})
        refs.notes = notes
        self.assertEqual(F._bullets([{"id": "R1", "text": "A statement."}, {"id": "R2", "text": "B."}], refs),
                         ["- A statement. " + notes["R1"], "- B."])


class ReadinessTests(ResearchTestCase):
    def test_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "readiness.json"
            path.write_text(json.dumps({"ent": {"cases": 12, "passed": True}, "neurology": {"cases": 3}}))
            got = F.readiness(["ent", "neurology", "skin"], {"scope": {"readiness_min_cases": 10}}, path)
        self.assertEqual(got, {"ent": "tested", "neurology": "limited: evaluated on 3 cases", "skin": "untested"})
        self.assertEqual(F.readiness(["ent"], None, Path("missing.json")), {"ent": "untested"})


class FinalizeFlowTests(RT.FinalCheckTests):
    """The whole report path with fake models, through finalize to the investigation's outcome."""

    def report(self, inv_id):
        return self.db.one("SELECT * FROM reports WHERE investigation_id = ? ORDER BY version DESC LIMIT 1", (inv_id,))

    def budget(self, inv_id, max_tokens=None):
        snap = S.build("budget").model_dump(mode="json")
        if max_tokens:
            snap["guards"]["max_tokens"] = max_tokens
        self.db.update_investigation(inv_id, settings_snapshot=snap, systems=["ent"])

    async def finish(self, inv_id, profile="budget"):
        await self.run_inv(inv_id, stop_at=None, profile=profile)
        return self.db.investigation(inv_id)

    async def run_inv(self, inv_id, stop_at=None, profile="budget"):
        """The investigation's own snapshot (set by `budget()`) is kept."""
        ctx = llm.CallContext(db=self.db, settings=S.build(profile),
                              providers={"openai": FakeProvider("openai", self.ctx_handler("openai")),
                                         "anthropic": FakeProvider("anthropic", self.ctx_handler("anthropic"))},
                              limiters=Limiters({}), prices=PriceTable())
        pipeline, _ = build_pipeline(ctx, stop_at=stop_at)
        worker = Worker(self.db, pipeline, services=ctx, max_parallel=2)
        await worker.machine.advance(inv_id)
        await worker.run_until_idle()

    async def test_findings_report_with_every_section_in_order(self):
        inv_id = self.seed()
        self.budget(inv_id)
        inv = await self.finish(inv_id)
        self.assertEqual((inv["status"], inv["outcome"]), ("complete", "findings"))
        r = self.report(inv_id)
        self.assertEqual((r["kind"], r["status"], r["version"]), ("full", "final", 1))
        md = r["markdown"]
        heads = ["In plain words", "Case summary", "Needs medical attention", "Possible explanations",
                 "Evidence for and against", "Not yet explained", "Missing information", "To discuss with a doctor",
                 "What you could track", "Confidence, uncertainty and limitations", "Bibliography", "Research log",
                 "Footnotes"]
        pos = [md.index(f"## {h}") for h in heads]
        self.assertEqual(pos, sorted(pos))
        self.assertLess(md.index("not a medical diagnosis"), md.index("> Outcome: findings"))
        self.assertIn("Readiness for ent: untested.", md)
        self.assertIn("Experimental area", md)
        self.assertIn("Independence: same model", md)
        self.assertIn("### 1. Noise damage", md)  # ranked
        self.assertIn("[^1]", md)
        self.assertIn("Guidelines outside the searched sources were not searched.", md)
        self.assertNotIn("you have", md.lower())  # the regex's diagnostic statement was revised away
        self.assertEqual(r["readiness"], {"ent": "untested"})
        self.assertEqual(r["data"]["outcome"], "findings")
        note = self.db.one("SELECT * FROM note_outbox WHERE investigation_id = ? AND kind = 'final_report'", (inv_id,))
        self.assertEqual(note["artifact_key"], "report:v1")
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'finalize'", (inv_id,))["data"]
        self.assertEqual((ev["outcome"], ev["level"]), ("findings", "full"))
        self.assertNotIn("noise", json.dumps(ev).lower())  # counts only

    async def test_a_continued_emergency_case_leads_with_the_emergency(self):
        # Your decision 2026-12-04: after "continue the research", the report still opens with the emergency.
        inv_id = self.seed()
        self.budget(inv_id)
        self.db.update_investigation(inv_id, safety_level="emergency")
        await self.finish(inv_id)
        md = self.report(inv_id)["markdown"]
        top = md.index(f"> **Emergency.** {SR.TEMPLATES['emergency']}")
        self.assertLess(top, md.index("not a medical diagnosis"))
        self.assertLess(top, md.index("## In plain words"))
        self.assertIn("you chose to continue the research", md[top:md.index("## In plain words")])

    async def test_the_emergency_lead_carries_the_panels_explanation(self):
        # Your decision 2026-12-06: one paragraph on what the safety review found and why it matters.
        inv_id = self.seed()
        self.budget(inv_id)
        why = "You describe sudden one-sided numbness, which can be a warning sign of a stroke."
        with self.db.tx() as conn:
            self.db.insert(conn, "safety_reviews", {"investigation_id": inv_id, "brief_version": 1,
                                                    "knowledge_version": 0, "level": "emergency",
                                                    "panel": {"explanation": why}, "recommendation": "x"})
        self.db.update_investigation(inv_id, safety_level="emergency")
        await self.finish(inv_id)
        md = self.report(inv_id)["markdown"]
        top = md.index(f"> **Emergency.** {SR.TEMPLATES['emergency']}")
        self.assertLess(top, md.index(f"> {why}"))
        self.assertLess(md.index(f"> {why}"), md.index("you chose to continue the research"))

    async def test_insufficient_evidence_lists_explanations_as_considered(self):
        inv_id = self.seed()
        self.budget(inv_id)
        with self.db.tx() as conn:
            conn.execute("UPDATE hypotheses SET direction = 'insufficient' WHERE investigation_id = ?", (inv_id,))
        inv = await self.finish(inv_id)
        self.assertEqual(inv["outcome"], "insufficient_evidence")
        md = self.report(inv_id)["markdown"]
        self.assertIn("Possible explanations (considered, not ranked)", md)
        self.assertNotIn("### 1.", md)

    async def test_an_unresolvable_safety_issue_withholds_the_report(self):
        inv_id = self.seed()
        self.budget(inv_id)
        # the final check finds it after the one revision has been used on the regex's issue
        self.final_answers = [[{"statement_id": None, "category": "missing_medical_attention",
                                "severity": "critical"}]]
        inv = await self.finish(inv_id)
        self.assertEqual(inv["outcome"], "safety_stop")
        r = self.report(inv_id)
        self.assertEqual(r["status"], "withheld")
        self.assertIn("Research report withheld", r["markdown"])
        self.assertIn("missing medical attention", r["markdown"])
        self.assertNotIn("## Possible explanations", r["markdown"])

    async def test_an_unresolvable_critical_issue_gives_the_record(self):
        inv_id = self.seed()
        self.budget(inv_id)
        self.critic_issues = {"combined": [{"statement_id": None, "category": "inconsistency", "severity": "critical"}]}
        inv = await self.finish(inv_id)
        self.assertEqual(inv["outcome"], "incomplete")
        r = self.report(inv_id)
        self.assertEqual((r["kind"], r["version"]), ("record", 2))
        self.assertIn("could not be resolved", r["markdown"])

    async def test_compact_level_skips_the_critic_and_the_revision(self):
        inv_id = self.seed()
        self.budget(inv_id, max_tokens=200000)  # below the full estimate (400k), above compact (150k)
        inv = await self.finish(inv_id)
        names = [n for n, _, _ in self.calls]
        self.assertNotIn("Revise", names)
        self.assertEqual(len(self.final_users), 1)
        self.assertEqual(sum(1 for n, _, s in self.calls if n == "IssueSet" and "final check" not in s), 0)
        self.assertIn("Compact report", self.report(inv_id)["markdown"])
        self.assertIn(inv["outcome"], ("findings", "incomplete", "safety_stop"))
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'finalize'", (inv_id,))["data"]
        self.assertEqual(ev["level"], "compact")

    async def test_too_few_tokens_left_builds_the_record_without_a_model_call(self):
        inv_id = self.seed()
        self.budget(inv_id, max_tokens=100000)  # below the compact estimate
        inv = await self.finish(inv_id)
        self.assertEqual(self.calls, [])
        self.assertEqual(inv["outcome"], "incomplete")
        r = self.report(inv_id)
        self.assertEqual((r["kind"], r["status"]), ("record", "final"))
        md = r["markdown"]
        self.assertIn(F.RECORD_BANNER, md)
        self.assertIn("## Explanations considered (alphabetical; evidence counts only)", md)
        self.assertLess(md.index("Ear wax"), md.index("Noise damage"))  # alphabetical, no ranking
        self.assertIn("Claim 1 about noise", md)

    async def test_a_hard_stop_finalizes_with_the_record(self):
        inv_id = self.seed()
        self.budget(inv_id, max_tokens=1000)
        with self.db.tx() as conn:
            self.db.insert(conn, "llm_calls", {"investigation_id": inv_id, "step": "read", "provider": "openai",
                                               "model": "m", "input_tokens": 5000, "output_tokens": 0, "status": "ok",
                                               "created_at": now()})
            self.db.update_investigation(inv_id, conn=conn, stage="reading")
        inv = await self.finish(inv_id)
        self.assertEqual(self.calls, [])
        self.assertEqual((inv["outcome"], inv["stage"]), ("incomplete", "finalizing"))
        self.assertIn("max_tokens", inv["stop_reason"])
        self.assertIn("max_tokens", self.report(inv_id)["markdown"])

    async def test_a_new_final_report_supersedes_the_previous_one(self):
        inv_id = self.seed()
        self.budget(inv_id, max_tokens=100000)
        await self.finish(inv_id)
        with self.db.tx() as conn:
            self.db.update_investigation(inv_id, conn=conn, status="active", stage="finalizing", segment_no=1)
        await self.finish(inv_id)
        rows = self.db.query("SELECT version, status FROM reports WHERE investigation_id = ? ORDER BY version",
                             (inv_id,))
        self.assertEqual([(r["version"], r["status"]) for r in rows], [(1, "superseded"), (2, "final")])


for _name in [n for n in dir(RT.FinalCheckTests) if n.startswith("test_")]:
    if _name not in FinalizeFlowTests.__dict__:
        setattr(FinalizeFlowTests, _name, None)  # run the inherited tests once, in their own module
