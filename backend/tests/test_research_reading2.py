"""Fixes for the causes behind the owner's second E3.4 reading (12-11, progress *42). Synthetic text; no network."""

from types import SimpleNamespace

from tests.research_testkit import ResearchTestCase
from tests.test_research_plan import PlanBase
from tests.test_research_safety import SafetyStepBase, review

from app.research import brief as B, safety_rules as R, scoring
from app.research.schemas import CaseBrief, ConsolidatedPlan, SafetyReview, SameCauses
from app.research.steps import finalize, plan, questions, report, safety

ITCH = "Synthetic case. A mild itch on my arm for a week."


def fact(text):
    return {"text": text, "seg_ids": ["U1"]}


def panel_q(key, text, status="open", level="urgent", why="safety panel"):
    return {"key": f"ruleout.panel.{key}", "text": text, "status": status, "level": level, "why": why}


def combine(asked=(), questions_=(), level="none"):
    r = SafetyReview(**review(level, rule_out_questions=list(questions_)))
    return safety.combine(R.RuleOutcome([], [], []), [("m", r)], [], set(), list(asked))


class CaseFeatureTests(ResearchTestCase):
    def brief(self, features=()):
        return CaseBrief.model_validate({
            "symptoms": [{"name": fact("Knee pain"), "body_site": fact("inner side of the knee"),
                          "duration": fact("a few minutes"), "triggers": fact("going down stairs"),
                          "onset": fact("two weeks ago")}],
            "associated_symptoms": [fact("clicking")],
            "case_features": [{"key": k, "text": t, "seg_ids": ["U1"]} for k, t in features]})

    def test_every_symptom_detail_becomes_a_feature(self):
        texts = " | ".join(f.text for f in B.complete_features(self.brief([("runner", "Runs weekly")])).case_features)
        for part in ("Runs weekly", "Knee pain", "inner side of the knee", "a few minutes", "going down stairs", "clicking"):
            self.assertIn(part, texts)

    def test_a_detail_already_named_is_not_repeated(self):
        done = B.complete_features(self.brief([("stairs", "Pain in the knee going down stairs")]))
        self.assertEqual(sum("stairs" in f.text for f in done.case_features), 1)

    def test_a_time_since_onset_is_not_an_episode_length(self):
        b = self.brief()
        b.symptoms[0].duration = b.symptoms[0].duration.model_copy(update={"text": "for about three weeks"})
        self.assertNotIn("three weeks", " ".join(f.text for f in B.complete_features(b).case_features))

    def test_keys_are_unique_stable_and_capped(self):
        b = self.brief()
        b.associated_symptoms = [b.associated_symptoms[0].model_copy(update={"text": f"{chr(97 + i) * 3} sign"})
                                 for i in range(20)]
        one, two = B.complete_features(b), B.complete_features(B.complete_features(b))
        keys = [f.key for f in one.case_features]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertLessEqual(len(keys), B.MAX_FEATURES)
        self.assertEqual(keys, [f.key for f in two.case_features])


class CoreQuestionTests(SafetyStepBase):
    def test_every_case_is_asked_the_core_signs_once(self):
        self.assertIn(safety.CORE_KEY, [q["key"] for q in combine()["questions"]])
        for status in ("answered", "skipped"):
            asked = [{"key": safety.CORE_KEY, "text": safety.CORE_QUESTION, "status": status, "level": "emergency",
                      "why": ""}]
            self.assertNotIn(safety.CORE_KEY, [q["key"] for q in combine(asked)["questions"]])

    def test_an_emergency_is_not_held_up_by_it(self):
        self.assertEqual(combine(level="emergency")["questions"], [])

    def test_it_covers_the_panels_single_signs(self):
        out = combine(questions_=[{"key": "melaena", "level": "emergency",
                                   "text": "Have you had black, tarry, or bloody stools, or vomited blood?"}])
        self.assertEqual([q["key"] for q in out["questions"]], [safety.CORE_KEY])

    def test_skipping_it_blocks_the_ranking(self):
        asked = [{"key": safety.CORE_KEY, "text": safety.CORE_QUESTION, "status": "skipped", "level": "emergency",
                  "why": ""}]
        self.assertEqual(combine(asked)["clearance"]["state"], "unresolved")


class PanelQuestionsAreAskedTests(SafetyStepBase):
    def test_a_question_not_put_to_the_person_yet_is_kept(self):
        asked = [panel_q("night_sweats", "Do you wake up with drenching night sweats?")]
        self.assertIn("ruleout.panel.night_sweats", [q["key"] for q in combine(asked)["questions"]])

    def test_one_asked_in_other_words_is_not_kept_twice(self):
        asked = [panel_q("swollen_leg", "Is one calf or leg swollen, painful or red?")]
        out = combine(asked, [{"key": "leg_clot", "level": "emergency",
                               "text": "Do you have a swollen, painful or red calf or leg?"}])
        self.assertEqual(len([q for q in out["questions"] if q["key"] != safety.CORE_KEY]), 1)

    def test_a_shorter_version_of_another_question_is_not_kept(self):
        asked = [panel_q("slips", "Have you slipped because of the numbness?")]
        out = combine(asked, [{"key": "slips_or_cuts", "level": "urgent",
                               "text": "Have you slipped or cut yourself when the numbness happens?"}])
        self.assertEqual([q["key"] for q in out["questions"]], [safety.CORE_KEY, "ruleout.panel.slips_or_cuts"])

    def test_any_unanswered_panel_question_blocks_the_ranking(self):
        asked = [panel_q("night_sweats", "Do you wake up with drenching night sweats?", "skipped")]
        self.assertEqual(combine(asked)["clearance"]["state"], "unresolved")

    def test_a_merged_question_follows_the_one_it_was_merged_with(self):
        kept = panel_q("a", "Do you have a fever?", "answered")
        gone = panel_q("b", "Is your temperature above normal today?", "skipped",
                       why="safety panel (merged with ruleout.panel.a)")
        self.assertEqual(safety.unanswered_panel([kept, gone]), [])
        self.assertEqual(len(safety.unanswered_panel([{**kept, "status": "skipped"}, gone])), 2)

    async def test_the_clearance_sees_questions_that_were_never_answered(self):
        inv_id = self.seed(ITCH)
        await self.run_inv(inv_id, lambda r: review(rule_out_questions=[
            {"key": "night_sweats", "text": "Do you wake up with drenching night sweats?", "level": "urgent"}]))
        with self.db.tx() as conn:
            conn.execute("UPDATE clarifying_questions SET status = 'answered' WHERE key = ?", (safety.CORE_KEY,))
        with self.db.read() as conn:
            self.assertEqual(safety.latest_clearance(conn, inv_id)["state"], "unresolved")
        with self.db.tx() as conn:
            conn.execute("UPDATE clarifying_questions SET status = 'answered'")
        with self.db.read() as conn:
            self.assertEqual(safety.latest_clearance(conn, inv_id)["state"], "passed")


class WarningSignTests(SafetyStepBase):
    def test_the_core_signs_are_always_there(self):
        text = " ".join(R.warning_signs([]))
        for part in ("Chest pain", "breathlessness", "Fainting", "stroke", "confusion", "drowsiness", "black, tarry stools"):
            self.assertIn(part, text)
        self.assertNotIn("pregnan", text)

    def test_populations_add_their_own(self):
        self.assertIn("pre-eclampsia", " ".join(R.warning_signs(["pregnancy"])))
        self.assertIn("baby", " ".join(R.warning_signs(["infant"])))
        self.assertEqual(R.warning_signs(["unknown"]), R.warning_signs([]))

    def test_a_routine_case_names_no_days(self):
        text = R.display_text("routine_review", ["Please mention this at your next routine visit or within the next few days."])
        self.assertIn("at your next routine visit.", text)
        self.assertNotIn("days", text)
        self.assertIn("few days", R.display_text("urgent", []))


def hyp(key, fit, direction, kind="common", certainty="low"):
    return {"key": key, "kind": kind, "case_fit": fit, "direction": direction, "certainty": certainty, "ratings": {}}


class RankingTests(ResearchTestCase):
    def test_an_explanation_without_evidence_comes_after_those_with(self):
        got = scoring.rank([hyp("a", "good", "insufficient", certainty=None), hyp("b", "partial", "supported"),
                            hyp("c", "unknown", "insufficient", "red_flag", None)])
        self.assertEqual([h["key"] for h in got], ["c", "b", "a"])
        self.assertLess(scoring.rank_key(got[1]), scoring.rank_key(got[2]))


class FitWordsTests(ResearchTestCase):
    def data(self, text, fit, path="plain_summary"):
        s = {"id": "R1", "text": text, "kind": "inference"}
        h = {"key": "k", "summary": [s] if path != "plain_summary" else [], "evidence_for": [], "evidence_against": []}
        return {"plain_summary": [s] if path == "plain_summary" else [], "hypotheses": [h],
                "ratings": {"k": {"case_fit": fit, "direction": "supported", "kind": "common"}}, "ranked": True}

    def found(self, *a):
        return [i["category"] for i in report.regex_issues(self.data(*a))]

    def test_best_fit_needs_a_rated_fit(self):
        self.assertIn("certainty_overstatement", self.found("Reflux fits best with the pattern.", "unknown"))
        self.assertEqual(self.found("Reflux fits best with the pattern.", "good"), [])

    def test_good_fit_needs_a_good_rating(self):
        self.assertIn("certainty_overstatement", self.found("This is a good fit for the timing.", "partial", "h"))
        self.assertEqual(self.found("This is a good fit for the timing.", "good", "h"), [])

    def test_how_to_detail_is_left_out_of_topics(self):
        self.assertEqual(report.topic_only("Guidelines describe calf stretching immediately after waking up as a topic."),
                         "Guidelines describe calf stretching as a topic.")


class SameCauseTests(PlanBase):
    def plan(self):
        h = lambda key, kind="common", **kw: {"key": key, "title": key, "kind": kind, "prior": "low", **kw}
        return ConsolidatedPlan.model_validate({
            "hypotheses": [h("a", features_explained=["x"]), h("b", "red_flag", features_explained=["y"],
                                                               safety_refs=["rule:z"]), h("c"), h("d")],
            "knowledge_coverage": [{"item_id": "K1", "decision": "hypothesis", "hypothesis_key": "b"}]})

    def same(self, *pairs):
        return SameCauses.model_validate({"same": [{"keep": k, "drop": d, "reason": "r"} for k, d in pairs]})

    def test_one_cause_under_two_names_is_merged(self):
        got = plan.merge_same(self.plan(), self.same(("a", "b")), minimum=3)
        self.assertEqual([h.key for h in got.hypotheses], ["a", "c", "d"])
        a = got.hypotheses[0]
        self.assertEqual((a.kind, a.features_explained, a.safety_refs), ("red_flag", ["x", "y"], ["rule:z"]))
        self.assertEqual(got.knowledge_coverage[0].hypothesis_key, "a")

    def test_unknown_keys_chains_and_the_minimum(self):
        got = plan.merge_same(self.plan(), self.same(("a", "nope"), ("a", "a"), ("a", "b"), ("b", "c")), minimum=3)
        self.assertEqual([h.key for h in got.hypotheses], ["a", "c", "d"])
        self.assertEqual(len(plan.merge_same(self.plan(), self.same(("a", "b"), ("c", "d")), minimum=4).hypotheses), 4)


class MergeRuleOutTests(ResearchTestCase):
    def test_a_merge_that_would_lose_a_sign_is_refused(self):
        rows = [{"id": 1, **panel_q("a", "Have you fainted?")},
                {"id": 2, **panel_q("b", "Do you have a swollen calf, coughed blood or a racing heart?")}]
        _, ask, merged = questions.plan([], existing=[], rule_outs=rows, unknowns=[], items=[], max_per_round=10,
                                        merges=[SimpleNamespace(keep="ruleout.panel.a", drop=["ruleout.panel.b"])])
        self.assertEqual((ask, merged), ([1, 2], []))


class ReportLineTests(ResearchTestCase):
    def test_tests_for_the_serious_causes(self):
        lines = finalize.rule_out_lines([{"title": "Low sodium", "discriminators": ["serum sodium", "take 5 mg daily"]}])
        self.assertIn("serum sodium", lines[0])
        self.assertNotIn("5 mg", lines[0])
        self.assertEqual(finalize.rule_out_lines([{"title": "X", "discriminators": []}]), [])
