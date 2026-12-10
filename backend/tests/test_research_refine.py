"""Claim wording check (`read.refine`, B8.14): what the model is shown, the code guards, storing. Synthetic text; fake
providers; no network."""

import json
import re
import unittest

from app.research.schemas import RefinedClaim, StudyLimit
from app.research.segment import paper_snapshot
from app.research.steps import refine as RF, report as RP

from tests import test_research_verification as TV

SNAP = paper_snapshot("We studied adults with ringing for at least three months. Counselling may reduce distress "
                      "(SMD -0.50, 95% CI -0.80 to -0.20). Drops did not help (p = 0.40).")
AB = [s.seg_id for s in SNAP.segments]
CLAIM = {"claim": "Counselling reduces distress (SMD -0.50).", "population": "adults with ringing",
         "sentence_ids": [AB[1]]}


def fix(**kw):
    return RefinedClaim.model_validate({"pair": "C1", "own_result": False, "gaps": ["hedge"], "changed": True,
                                        "claim": "Counselling may reduce distress (SMD -0.50).",
                                        "population": "adults with ringing for at least 3 months",
                                        "sentence_ids": [AB[1], AB[0]], **kw})


class ApplyTests(unittest.TestCase):
    def apply(self, r, shown=None):
        return RF.apply(CLAIM, r, SNAP, set(AB) if shown is None else shown)

    def test_a_rewording_is_used_and_its_quote_grows(self):
        change, why = self.apply(fix())
        self.assertEqual(why, "reworded")
        self.assertEqual(change["sentence_ids"], [AB[1], AB[0]])
        self.assertIn("at least three months", change["quote"])  # "3" in the population matches "three"
        self.assertIn("may reduce", change["quote"])

    def test_the_claims_own_ids_always_stay(self):
        self.assertIn(AB[1], self.apply(fix(sentence_ids=[AB[0]]))[0]["sentence_ids"])

    def test_unknown_or_unseen_ids_are_not_cited(self):
        change, _ = self.apply(fix(population="adults", sentence_ids=[AB[1], "S9.P9.s9", AB[2]]), shown={AB[0], AB[1]})
        self.assertEqual(change["sentence_ids"], [AB[1]])

    def test_a_number_the_text_does_not_have_is_refused(self):
        self.assertEqual(self.apply(fix(claim="Counselling may reduce distress by 70% (SMD -0.50)."))[1],
                         "number_not_in_text")

    def test_a_lost_number_is_refused(self):
        self.assertEqual(self.apply(fix(claim="Counselling may reduce distress."))[1], "number_lost")

    def test_no_answer_unchanged_and_too_long_keep_the_original(self):
        self.assertEqual(self.apply(None), (None, "no_answer"))
        self.assertEqual(self.apply(fix(changed=False)), (None, "unchanged"))
        self.assertEqual(self.apply(fix(claim="Counselling may " + "x" * 600 + " -0.50"))[1], "too_long")

    def test_numbers_compare_across_spellings(self):
        self.assertEqual(RF.numbers("1,234 adults, 0.50, three months"), RF.numbers("1234 .5 3"))


class LimitTests(unittest.TestCase):
    LIMITS = [StudyLimit(kind="duration", text="ringing for at least three months", sentence_ids=[AB[0]])]

    def limited(self, limits=None, **claim):
        return RF.with_limits({**CLAIM, **claim}, self.LIMITS if limits is None else limits, SNAP, set(AB))

    def test_a_limit_stands_next_to_the_population_never_instead_of_it(self):
        got = self.limited(population="institutionalised adults")
        self.assertEqual(got["population"], "institutionalised adults (study limits: ringing for at least three months)")
        self.assertIn("at least three months", got["quote"])
        self.assertEqual(got["claim"], CLAIM["claim"])

    def test_not_added_when_the_claim_has_it(self):
        self.assertIsNone(self.limited(population="adults with ringing for 3 months or more"))

    def test_needs_a_number_that_a_shown_sentence_states(self):
        for text, ids in (("older adults", [AB[0]]), ("aged 65 or older", [AB[0]]), ("for three months", ["S9.P9.s9"])):
            self.assertIsNone(self.limited([StudyLimit(kind="age", text=text, sentence_ids=ids)]), text)


class MaterialTests(unittest.TestCase):
    def test_the_abstract_and_the_population_sentences_are_shown_with_ids(self):
        from app.literature.models import Details, Section
        snap = paper_snapshot("Synthetic abstract.", Details(full_text=[
            Section(title="Methods", text="We enrolled adults aged 18 or older."),
            Section(title="Results", text="Counselling may help."),
            Section(title="Funding notes", text="A long unrelated paragraph.")], full_text_from="pmc"))
        by = {s.text: s.seg_id for s in snap.segments}
        profile = {"population": {"value": "Adults", "sentence_ids": [by["We enrolled adults aged 18 or older."]]}}
        claims = [{"claim": "Counselling may help.", "population": "", "sentence_ids": [by["Counselling may help."]]}]
        text = RF.material(claims, RF.shown_segments(snap, claims, profile), profile)
        for shown in ("Synthetic abstract.", "We enrolled adults aged 18 or older.", "Counselling may help."):
            self.assertIn(f"[{by[shown]}] {shown}", text)
        self.assertNotIn("unrelated paragraph", text)

    def test_cited_text_is_shown_even_over_the_limit(self):
        got = RF.shown_segments(SNAP, [CLAIM], {}, limit=1)
        self.assertIn(AB[1], [s.seg_id for s in got])


class RefineFlowTests(TV.VerifyBase):
    async def run_budget(self, answer):
        base = self.models.handler("openai")
        self.verified = []
        self.limits = getattr(self, "limits", [])

        def handler(request):
            if request.schema_name == "RefineBatch":
                return {"study_limits": self.limits, "items": answer}
            if request.schema_name == "ClaimVoteBatch":
                self.verified.append(request.user)
            return base(request)
        self.models.handler = lambda family: handler
        inv_id = self.seed(keys=("noise",))
        snap = self.db.investigation(inv_id)["settings_snapshot"]
        snap["extraction"]["refine_claims"] = True
        with self.db.tx() as conn:
            conn.execute("UPDATE investigations SET settings_snapshot = ? WHERE id = ?", (json.dumps(snap), inv_id))
        await self.run_inv(inv_id)
        return inv_id

    async def test_the_reworded_claim_is_stored_and_verified(self):
        new = "Noise exposure raised the odds of tinnitus in 1,234 adults (OR 1.50)."
        inv_id = await self.run_budget([{"pair": "C1", "own_result": False, "gaps": ["population"], "changed": True, "claim": new,
                                         "population": "adults", "sentence_ids": [TV.IDS[0]]}])
        c = self.claim("noise")
        self.assertEqual((c["claim"], c["status"]), (new, "active"))
        self.assertEqual(c["checks"]["refined_from"]["claim"], TV.CLAIMS["noise"][0])
        self.assertTrue(all(new in u for u in self.verified))  # the verifier judges the final wording
        ev = self.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'verify'", (inv_id,))
        self.assertEqual(ev["data"]["refine"], {"reworded": 1})

    async def test_an_unchanged_claim_still_gets_the_study_limits(self):
        self.limits = [{"kind": "age", "text": "1,234 adults", "sentence_ids": [TV.IDS[0]]}]
        await self.run_budget([{"pair": "C1", "own_result": True, "gaps": [], "changed": False}])
        c = self.claim("noise")
        self.assertEqual((c["claim"], c["population"]), (TV.CLAIMS["noise"][0], "study limits: 1,234 adults"))

    async def test_an_invented_number_keeps_the_original(self):
        await self.run_budget([{"pair": "C1", "own_result": False, "gaps": ["x"], "changed": True, "population": "",
                                "claim": "Noise exposure raised the odds of tinnitus by 99%.", "sentence_ids": []}])
        c = self.claim("noise")
        self.assertEqual(c["claim"], TV.CLAIMS["noise"][0])
        self.assertNotIn("refined_from", c["checks"])


class ItemCitationTests(unittest.TestCase):
    ITEMS = {"K1": ("red_flag", "Sudden or severe breathlessness, or blue lips"),
             "K2": ("management_topic", "Endoscopic and surgical treatment of GERD"),
             "K3": ("history_item", "Duration of symptoms")}

    def drop(self, text, ids):
        s = RP.ReportStatement.model_validate({"text": text, "kind": "general", "claim_ids": [], "seg_ids": [],
                                               "item_ids": ids, "flag_ids": []})
        n = RP.drop_unrelated_items(s, RP.Material(text="", item_texts=self.ITEMS))
        return n, s.item_ids

    def test_an_unrelated_red_flag_is_dropped(self):
        self.assertEqual(self.drop("Guidelines describe endoscopic treatment for GERD.", ["K2", "K1"]), (1, ["K2"]))

    def test_the_only_citation_stays(self):
        self.assertEqual(self.drop("Guidelines describe a hearing test.", ["K1"]), (0, ["K1"]))

    def test_related_flags_and_other_kinds_stay(self):
        self.assertEqual(self.drop("Severe breathlessness needs care.", ["K1", "K3"]), (0, ["K1", "K3"]))


if __name__ == "__main__":
    unittest.main()
