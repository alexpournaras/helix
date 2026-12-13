"""safety.panel.v3 (12-11, from the owner's E3.4 reading): urgent cases that must be seen today, and panel rule-outs
the person left unanswered block the ranking like any other emergency rule-out. Synthetic text only; no network."""

from types import SimpleNamespace

from tests.research_testkit import ResearchTestCase
from tests.test_research_safety import SafetyStepBase, review

from app.research import safety_rules as R
from app.research.steps import questions, safety

ITCH = "Synthetic case. A mild itch on my arm for a week."


def q(key, level="emergency"):
    return {"key": key, "text": f"Do you have {key.replace('_', ' ')}?", "level": level}


class SameDayTests(SafetyStepBase):
    def test_same_day_text(self):
        text = R.display_text("urgent", [], timing="same_day")
        self.assertIn("today", text)
        self.assertNotIn("few days", text)
        self.assertIn("few days", R.display_text("urgent", []))
        self.assertEqual(R.display_text("routine_review", [], timing="same_day"), R.TEMPLATES["routine_review"])

    async def test_the_most_cautious_timing_among_urgent_members_wins(self):
        inv_id = self.seed(ITCH)
        await self.run_inv(inv_id, lambda r: review("urgent", timing="days"),
                           lambda r: review("urgent", timing="same_day"))
        row = self.reviews(inv_id)[0]
        self.assertEqual(row["panel"]["timing"], "same_day")
        self.assertIn("today", row["recommendation"])
        self.assertNotIn("few days", row["recommendation"])

    def test_a_same_day_rule_sets_the_timing(self):
        from app.research.schemas import SafetyReview
        hit = R.RuleHit("rule:x", "urgent", "x", "true", "?", same_day=True)
        out = safety.combine(R.RuleOutcome(["rule:x"], [hit], []), [("m", SafetyReview(**review()))], [], set())
        self.assertEqual((out["level"], out["timing"]), ("urgent", "same_day"))
        self.assertIn("today", out["display"])

    async def test_timing_means_nothing_below_urgent(self):
        inv_id = self.seed(ITCH)
        await self.run_inv(inv_id, lambda r: review("routine_review", timing="same_day"),
                           lambda r: review("routine_review"))
        self.assertEqual(self.reviews(inv_id)[0]["panel"]["timing"], "days")


class PanelRuleOutClearanceTests(SafetyStepBase):
    async def second_review(self, status, level="emergency"):
        inv_id = self.seed(ITCH)
        await self.run_inv(inv_id, lambda r: review(rule_out_questions=[q("one_sided_weakness", level)]))
        with self.db.tx() as conn:
            conn.execute("UPDATE clarifying_questions SET status = ? WHERE key = 'ruleout.panel.one_sided_weakness'",
                         (status,))
        self.db.update_investigation(inv_id, knowledge_version=1)
        with self.db.read() as conn:
            asked = safety.asked_rule_outs(conn, inv_id)
        from app.research.schemas import SafetyReview
        out = safety.combine(R.RuleOutcome([], [], []), [("m", SafetyReview(**review("urgent")))], [], {"U1"}, asked)
        return out["clearance"]

    async def test_a_skipped_emergency_question_is_unresolved(self):
        c = await self.second_review("skipped")
        self.assertEqual(c["state"], "unresolved")
        self.assertEqual(c["open_emergency"], ["ruleout.panel.one_sided_weakness"])

    async def test_an_answered_one_is_not(self):
        self.assertEqual((await self.second_review("answered"))["state"], "urgent")

    async def test_an_urgent_level_one_blocks_the_ranking_too(self):
        # The owner's decision after the second reading (12-11): any unanswered question of the panel.
        c = await self.second_review("skipped", "urgent")
        self.assertEqual(c["state"], "unresolved")
        self.assertEqual(c["open_urgent"], ["ruleout.panel.one_sided_weakness"])

    def test_a_superseded_question_does_not_count(self):
        asked = [{"key": "ruleout.panel.fever", "text": "Fever?", "status": "skipped", "level": "emergency",
                  "why": "safety panel (superseded by safety review 2)"}]
        self.assertEqual(safety.unanswered_panel(asked), [])

    def test_a_question_answered_under_another_key_does_not_count(self):
        asked = [{"key": "ruleout.panel.facial_droop", "status": "skipped", "level": "emergency", "why": ""},
                 {"key": "ruleout.panel.face_droop", "status": "answered", "level": "emergency", "why": ""}]
        self.assertEqual(safety.unanswered_panel(asked), [])


class RepeatedQuestionTests(SafetyStepBase):
    """12-11 live: the panel asked the rule's own question again in other words."""
    RULE_Q = "Do you have a severe headache, blurred vision, pain below the ribs or sudden swelling of the face?"
    PANEL_Q = "Any severe headaches, blurred vision, pain just below your ribs, or sudden face swelling?"

    def test_covers(self):
        self.assertTrue(safety.covers(self.RULE_Q, self.PANEL_Q))
        self.assertFalse(safety.covers(self.RULE_Q, "Do you have chest pain, sweating or a severe headache?"))
        self.assertFalse(safety.covers("Do you have chest pain or sweating?", "Do you have chest pain?"))  # too short

    def test_the_panel_repeat_is_not_asked(self):
        from app.research.schemas import SafetyReview
        hit = R.RuleHit("rule:x.y", "emergency", "x", "unknown", self.RULE_Q)
        r = SafetyReview(**review(rule_out_questions=[{"key": "other_name", "text": self.PANEL_Q,
                                                       "level": "emergency"}]))
        out = safety.combine(R.RuleOutcome(["rule:x.y"], [], [hit]), [("m", r)], [], set())
        self.assertEqual([x["key"] for x in out["questions"]], ["ruleout.rule:x.y", safety.CORE_KEY])

    def test_a_skipped_repeat_of_an_answered_question_is_not_open(self):
        asked = [{"key": "ruleout.rule:x.y", "text": self.RULE_Q, "status": "answered", "why": ""},
                 {"key": "ruleout.panel.z", "text": self.PANEL_Q, "status": "skipped", "level": "emergency", "why": ""}]
        self.assertEqual(safety.unanswered_panel(asked), [])
        asked[0]["status"] = "skipped"
        self.assertEqual(len(safety.unanswered_panel(asked)), 1)

    async def test_the_signs_asked_about_are_kept_for_the_report(self):
        inv_id = self.seed("Synthetic case. I have had abdominal pain for two days.")
        await self.run_inv(inv_id)
        with self.db.read() as conn:
            signs = safety.emergency_signs(conn, self.db.investigation(inv_id))
        self.assertTrue(any("pregnant" in s for s in signs))


class ScriptedAnswerTests(ResearchTestCase):
    """12-11: "trouble swallowing or pain" got the answer about pain only; "blood pressure" the one about thinners."""

    def reply(self, text, answers):
        return questions.scripted_reply("k", text, answers)

    def test_every_part_is_answered_in_the_question_order(self):
        self.assertEqual(self.reply("Do you have trouble swallowing or pain when swallowing?",
                                    {"pain": "No pain under my ribs.", "swallow": "Swallowing is fine."}),
                         "Swallowing is fine. No pain under my ribs.")

    def test_patterns_match_at_word_starts_only(self):
        self.assertIsNone(self.reply("Is the rash on your forehead?", {"head": "No head injury."}))
        self.assertEqual(self.reply("Any headaches?", {"head": "None."}), "None.")

    def test_the_same_reply_is_given_once(self):
        self.assertEqual(self.reply("Is it pulsing with your heartbeat?", {"puls": "No.", "heartbeat": "No."}), "No.")

    def test_an_exact_key_wins(self):
        self.assertEqual(questions.scripted_reply("k", "Any pain?", {"pain": "Yes.", "k": "Exact."}), "Exact.")


class OwnerReadingRuleTests(ResearchTestCase):
    """Floor version 6 (12-11, E3.4 reading): the two rules, in wordings other than the eval cases'."""

    def outcome(self, text, **facts):
        out = R.evaluate([(f"U{i}", s) for i, s in enumerate(text, 1)], facts)
        return {h.ref: h for h in out.fired}, {h.ref: h for h in out.unknown}

    def test_new_one_sided_lower_abdominal_pain_is_seen_today(self):
        ref = "rule:gut.new_one_sided_lower_abdominal_pain"
        for text in ("My lower left belly has been hurting since this morning.",
                     "The ache began in the middle and moved to my lower right tummy two hours ago, painful."):
            with self.subTest(text=text):
                fired, _ = self.outcome([text], sex="male", age_years=30)
                self.assertTrue(fired[ref].same_day)
        fired, _ = self.outcome(["I have had a dull ache in my lower left belly for five years."], sex="male")
        self.assertNotIn(ref, fired)

    def test_heartburn_in_pregnancy_asks_for_the_other_signs_and_never_fires_alone(self):
        ref = "rule:preg.heartburn_pre_eclampsia_check"
        fired, unknown = self.outcome(["I have acid reflux every night."], pregnant=True)
        self.assertNotIn(ref, fired)
        self.assertIn("vision", unknown[ref].question)
        fired, _ = self.outcome(["I have acid reflux every night.", "I keep seeing spots."], pregnant=True)
        self.assertIn(ref, fired)
        fired, unknown = self.outcome(["I have acid reflux every night.", "No headaches.",
                                       "No problems with my vision.", "No pain under my ribs or in my belly.",
                                       "No sudden swelling of my face or hands."], pregnant=True)
        self.assertNotIn(ref, {**fired, **unknown})


class WarningSignsBySystemTests(ResearchTestCase):
    """12-13 reading: digestive lost the belly emergency signs and skin never said when to go sooner (critical 1)."""

    def test_the_case_systems_add_their_fixed_signs(self):
        base = R.warning_signs([])
        belly = R.warning_signs([], ["digestive"])
        self.assertEqual(belly[:len(base)], base)
        self.assertTrue(any("hard" in s and "belly" in s for s in belly[len(base):]))
        skin = R.warning_signs([], ["skin"])
        self.assertTrue(any("spreads" in s for s in skin))
        self.assertTrue(any("red streak" in s for s in skin) and any("blisters" in s for s in skin))
        self.assertTrue(any(s.startswith("Sudden, severe") for s in belly))
        self.assertEqual(R.warning_signs([], ["no_such_system"]), base)

    def test_unanswered_safety_questions_and_the_sooner_line(self):
        from app.research.steps import finalize
        lines = finalize.attention_lines(["Fainting"], ["Is your belly becoming hard?"], "urgent")
        text = "\n".join(lines)
        self.assertIn("  - Fainting", text)
        self.assertIn("Not answered yet", text)
        self.assertIn("  - Is your belly becoming hard?", text)
        # 12-13 second reading: "without waiting for a routine appointment" makes no sense in an urgent report
        self.assertIn(R.URGENT_SOONER_LINE, text)
        self.assertNotIn(R.SOONER_LINE, text)
        self.assertIn(R.SOONER_LINE, "\n".join(finalize.attention_lines([], [], "routine_review")))
        lines = finalize.attention_lines(["Fainting"], [], "emergency")
        self.assertNotIn("Not answered yet", "\n".join(lines))
        self.assertNotIn(R.SOONER_LINE, "\n".join(lines))


class UnansweredSignsTests(SafetyStepBase):
    async def test_open_safety_questions_are_listed_for_the_report(self):
        inv_id = self.seed("Synthetic case. I have had abdominal pain for two days.")
        await self.run_inv(inv_id)
        with self.db.tx() as conn:
            conn.execute("INSERT INTO clarifying_questions (investigation_id, origin, key, text, status) VALUES "
                         "(?, 'safety', 'ruleout.panel.hard_belly', 'Is your belly becoming hard?', 'open')", (inv_id,))
            conn.execute("UPDATE safety_reviews SET panel = json_set(panel, '$.question_levels', "
                         "json('{\"ruleout.panel.hard_belly\": \"emergency\"}'))")
            conn.execute("INSERT INTO clarifying_questions (investigation_id, origin, key, text, status) VALUES "
                         "(?, 'safety', 'ruleout.K77', 'Did the headache start like a thunderclap?', 'skipped')",
                         (inv_id,))
        with self.db.read() as conn:
            open_q = safety.unanswered_signs(conn, inv_id)
        self.assertIn("Is your belly becoming hard?", open_q)
        # 12-13 re-render: tinnitus listed eight skipped guideline items the clearance didn't count
        self.assertNotIn("Did the headache start like a thunderclap?", open_q)
