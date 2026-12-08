"""E5 recall measures (PLAN E5 budget and recall gates): hypothesis-family recall, known-paper recall and claim
recall, scored from a kept data folder against the case's hand-listed references. Synthetic data only."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from eval import recall as R

SCHEMA = """
CREATE TABLE investigations (id INTEGER PRIMARY KEY, status TEXT);
CREATE TABLE hypotheses (id INTEGER PRIMARY KEY, key TEXT, title TEXT, description TEXT, status TEXT, origin TEXT);
CREATE TABLE knowledge_items (id INTEGER PRIMARY KEY, key TEXT);
CREATE TABLE knowledge_coverage (item_id INTEGER, decision TEXT, reason TEXT);
CREATE TABLE candidates (id INTEGER PRIMARY KEY, pmid TEXT, doi TEXT, title TEXT, status TEXT, purpose TEXT);
CREATE TABLE paper_reads (id INTEGER PRIMARY KEY, candidate_id INTEGER);
CREATE TABLE evidence_claims (id INTEGER PRIMARY KEY, read_id INTEGER, claim TEXT, quote TEXT, status TEXT);
"""


def folder(tmp: Path) -> Path:
    d = tmp / "helix-eval-ent.synthetic-case-abc123"
    d.mkdir()
    conn = sqlite3.connect(d / "research.sqlite3")
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO investigations VALUES (1, 'complete')")
    conn.executemany("INSERT INTO hypotheses (key, title, description, status, origin) VALUES (?, ?, ?, ?, ?)", [
        ("cerumen_or_ear_canal_blockage", "Earwax or ear-canal blockage", "", "active", "knowledge"),
        ("vestibular_schwannoma", "Vestibular schwannoma", "", "retired", "knowledge"),
        ("middle_ear_problem", "Middle-ear problem", "", "active", "gaps"),
        ("hearing_loss", "Sensorineural hearing loss", "A new ototoxic medicine can add to it.", "active", "knowledge")])
    conn.executemany("INSERT INTO knowledge_items (id, key) VALUES (?, ?)", [
        (1, "pack:tinnitus:pulsatile_vascular"), (2, "pack:tinnitus:noise_exposure"), (3, "pack:tinnitus:somatic")])
    conn.executemany("INSERT INTO knowledge_coverage (item_id, decision, reason) VALUES (?, ?, ?)", [
        (1, "excluded", "It does not beat with the heartbeat."), (2, "hypothesis", ""), (3, "excluded", "")])
    conn.executemany("INSERT INTO candidates (id, pmid, doi, title, status, purpose) VALUES (?, ?, ?, ?, ?, ?)", [
        (1, "111", "10.1/A", "Synthetic guideline one", "selected", "grounding"),
        (2, None, "10.1/b", "Synthetic trial two", "screened", "research"),
        (3, "333", None, "Synthetic review three", "selected", "research")])
    conn.executemany("INSERT INTO paper_reads (id, candidate_id) VALUES (?, ?)", [(10, 1), (30, 3)])
    conn.executemany("INSERT INTO evidence_claims (read_id, claim, quote, status) VALUES (?, ?, ?, ?)", [
        (10, "Earwax removal improved synthetic tinnitus scores.", "q", "active"),
        (30, "Synthetic sound therapy reduced distress at 6 months.", "Distress fell.", "active"),
        (30, "Synthetic drug X had no effect.", "q", "rejected")])
    conn.commit()
    conn.close()
    return d


EXPECTED = {
    "hypothesis_families": ["cerumen", {"key": "acoustic_neuroma", "terms": ["vestibular schwannoma"]},
                            {"key": "middle_ear", "terms": ["middle ear", "otitis"]}, "pulsatile_vascular",
                            {"key": "ototoxic", "terms": ["ototoxic"]}, "noise_exposure", "somatic", "vertigo"],
    "key_papers": [{"pmid": "111"}, {"doi": "10.1/B"}, {"pmid": "999", "title": "Missing paper"}],
    "key_claims": [{"paper": {"pmid": "111"}, "terms": ["earwax", "improved"]},
                   {"paper": {"pmid": "333"}, "terms": ["sound therapy", "distress"]},
                   {"paper": {"pmid": "333"}, "terms": ["drug x"]}],
}


class RecallTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = folder(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_terms_from_a_family(self):
        self.assertEqual(R.family_terms("pulsatile_vascular"), ["pulsatile vascular"])
        self.assertEqual(R.family_terms({"key": "x", "terms": ["Middle-Ear"]}), ["middle ear"])

    def test_family_recall_counts_any_hypothesis_considered(self):
        got = R.score_folder(self.dir, EXPECTED)["families"]
        self.assertEqual((got["named"], got["expected"]), (3, 8))  # a retired hypothesis was still considered
        self.assertEqual(got["active"], 2)  # vestibular schwannoma was retired
        # 12-08: named only in a description (a medicine inside "orthostatic hypotension"), or a pack item folded into
        # another hypothesis or excluded for a stated reason, still counts as covered; an exclusion without a reason
        # doesn't.
        self.assertEqual(got["found"], 6)
        self.assertEqual(got["missed"], ["somatic", "vertigo"])

    def test_paper_recall_found_and_read(self):
        got = R.score_folder(self.dir, EXPECTED)["papers"]
        self.assertEqual((got["found"], got["read"], got["expected"]), (2, 1, 3))  # the DOI matches case-blind
        self.assertEqual(got["missed"], ["pmid:999"])

    def test_claim_recall_uses_active_claims_of_that_paper(self):
        got = R.score_folder(self.dir, EXPECTED)["claims"]
        self.assertEqual((got["found"], got["expected"]), (2, 3))  # the drug X claim was rejected
        self.assertEqual(got["missed"], ["pmid:333: drug x"])

    def test_no_reference_is_reported_not_scored(self):
        got = R.score_folder(self.dir, {})
        self.assertEqual(got["families"], None)
        self.assertEqual(got["papers"], None)
        totals = R.totals([{"case": "a", **got}, {"case": "b", **R.score_folder(self.dir, EXPECTED)}])
        self.assertEqual(totals["families"], {"found": 6, "expected": 8, "rate": 0.75, "cases": 1, "named": 3,
                                             "named_rate": 0.375})
        self.assertEqual(totals["no_reference"], {"families": ["a"], "papers": ["a"], "claims": ["a"]})


if __name__ == "__main__":
    unittest.main()
