"""1G.3 Notes bridge (PLAN B12, M1): a complete investigation's outbox becomes AI Notes once, under the B12 keys, from
the latest artifact state; the final report is pinned and supersedes older report Notes; nothing before the end;
failures count attempts; logs carry IDs and counts only. Synthetic text only."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

from tests.research_testkit import ResearchTestCase
from app import notes
from app.research import notes_bridge
from app.research.db import now
from app.research.providers import FakeProvider
from app.research.service import ResearchService

SECRET = "Synthetic: dull ache behind the left knee"


class BridgeBase(ResearchTestCase):
    def setUp(self):
        super().setUp()
        self._notes = patch.object(notes.settings, "data_dir", Path(self.tmp))
        self._notes.start()

    def tearDown(self):
        self._notes.stop()
        super().tearDown()

    def seed(self, status="complete") -> int:
        inv = self.db.create_investigation(SECRET, profile="budget", settings_snapshot={}, synthetic=True, title="knee")
        with self.db.tx() as conn:
            ins = lambda table, values: self.db.insert(conn, table, values)  # noqa: E731
            for v in (1, 2):
                ins("case_briefs", {"investigation_id": inv, "version": v, "source": "intake", "created_at": now(),
                                    "data": {"chief_complaint": {"text": f"knee ache v{v}", "seg_ids": ["U1"]},
                                             "case_features": [{"key": "runner", "text": "runs weekly"}],
                                             "unknowns": [{"key": "swelling", "text": "Swelling not stated", "priority": 1}]}})
            ins("clarifying_questions", {"investigation_id": inv, "research_round": 1, "qround": 1, "origin": "intake",
                                         "key": "swelling", "text": "Is the knee swollen?", "status": "answered",
                                         "answer": "No"})
            ins("safety_reviews", {"investigation_id": inv, "brief_version": 2, "knowledge_version": 1,
                                   "level": "routine_review", "recommendation": "Mention it at a routine visit."})
            ins("hypotheses", {"investigation_id": inv, "key": "pfps", "title": "Patellofemoral pain", "kind": "common",
                               "prior": "high", "direction": "supported", "certainty": "low", "case_fit": "good"})
            hid = conn.execute("SELECT id FROM hypotheses WHERE investigation_id = ?", (inv,)).fetchone()[0]
            ins("hypothesis_analyses", {"investigation_id": inv, "hypothesis_id": hid, "round": 1,
                                        "data": {"statements": [{"text": "Old analysis.", "claim_ids": []}]}})
            ins("hypothesis_analyses", {"investigation_id": inv, "hypothesis_id": hid, "round": 2,
                                        "data": {"statements": [{"text": "Latest analysis.", "claim_ids": [1]}]}})
            ins("research_queries", {"investigation_id": inv, "round": 1, "purpose": "research", "source": "pubmed",
                                     "query": "knee pain runners", "status": "done", "hit_count": 12})
            ins("reports", {"investigation_id": inv, "version": 1, "kind": "full", "status": "final",
                            "markdown": "# Synthetic report v1"})
            for kind, key in (("case_brief", "brief:v1"), ("case_brief", "brief:v2"), ("clarifications", "questions:r1:q1"),
                              ("safety_review", "safety:b2:k1"), ("research_plan", "plan:s1"), ("search_log", "search:r1"),
                              ("evidence_matrix", "matrix:r1"), ("hypothesis_analysis", "analysis:r1:h1"),
                              ("hypothesis_analysis", "analysis:r2:h1"), ("final_report", "report:v1")):
                ins("note_outbox", {"investigation_id": inv, "kind": kind, "artifact_key": key, "created_at": now()})
            self.db.update_investigation(inv, conn=conn, status=status,
                                         outcome="findings" if status == "complete" else None)
        return inv

    def notes_by_key(self, inv):
        return {(n["kind"], n["artifact_key"]): n for n in notes.list_notes(investigation_id=inv)}


class BridgeTests(BridgeBase):
    def test_nothing_before_the_end(self):
        inv = self.seed(status="active")
        self.assertEqual(notes_bridge.flush(self.db, inv)["written"], 0)
        self.assertEqual(notes_bridge.flush_completed(self.db), 0)
        self.assertEqual(notes.list_notes(), [])
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM note_outbox WHERE status = 'pending'")["n"], 10)

    def test_one_note_per_b12_key_from_the_latest_state(self):
        inv = self.seed()
        out = notes_bridge.flush(self.db, inv)
        self.assertEqual(out["rows"], 10)
        got = self.notes_by_key(inv)
        self.assertEqual(set(got), {("case_brief", "brief"), ("clarifications", "questions"), ("safety_review", "safety"),
                                    ("research_plan", "plan"), ("search_log", "search"), ("evidence_matrix", "matrix"),
                                    ("hypothesis_analysis", "hyp:pfps"), ("final_report", "report:v1")})
        self.assertIn("knee ache v2", got[("case_brief", "brief")]["content"])
        self.assertNotIn("knee ache v1", got[("case_brief", "brief")]["content"])
        self.assertIn("Latest analysis. [C1]", got[("hypothesis_analysis", "hyp:pfps")]["content"])
        self.assertIn("| Is the knee swollen? | No |", got[("clarifications", "questions")]["content"])
        report = got[("final_report", "report:v1")]
        self.assertTrue(report["pinned"])
        self.assertEqual(report["content"], "# Synthetic report v1")
        self.assertEqual(report["origin"], "ai")
        self.assertFalse(got[("case_brief", "brief")]["pinned"])
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM note_outbox WHERE status = 'pending'")["n"], 0)

    def test_a_second_flush_keeps_notes_and_a_new_report_supersedes(self):
        inv = self.seed()
        notes_bridge.flush(self.db, inv)
        first = self.notes_by_key(inv)[("final_report", "report:v1")]
        with self.db.tx() as conn:
            self.db.insert(conn, "reports", {"investigation_id": inv, "version": 2, "kind": "full", "status": "final",
                                             "markdown": "# Synthetic report v2"})
            self.db.insert(conn, "note_outbox", {"investigation_id": inv, "kind": "final_report",
                                                 "artifact_key": "report:v2", "created_at": now()})
            self.db.insert(conn, "note_outbox", {"investigation_id": inv, "kind": "case_brief",
                                                 "artifact_key": "brief:v3", "created_at": now()})
        out = notes_bridge.flush(self.db, inv)
        self.assertEqual((out["written"], out["kept"]), (1, 1))
        got = self.notes_by_key(inv)
        self.assertEqual(got[("final_report", "report:v1")]["superseded_by"], got[("final_report", "report:v2")]["id"])
        self.assertEqual(first["id"], got[("final_report", "report:v1")]["id"])

    def test_failure_counts_an_attempt_and_stays_pending(self):
        inv = self.seed()
        with patch.object(notes, "create_research_note", side_effect=OSError("disk")):
            out = notes_bridge.flush(self.db, inv)
        self.assertEqual(out["error"], "OSError")
        row = self.db.one("SELECT MIN(attempts) AS a, MAX(status) AS s FROM note_outbox")
        self.assertEqual((row["a"], row["s"]), (1, "pending"))
        self.assertEqual(notes_bridge.flush(self.db, inv)["rows"], 10)  # the next flush writes them

    def test_logs_carry_counts_only(self):
        inv = self.seed()
        with self.assertLogs("helix", level="INFO") as logs:
            notes_bridge.flush(self.db, inv)
        text = "\n".join(logs.output)
        self.assertIn("8 notes written", text)
        for secret in ("knee", "Synthetic report", "swollen"):
            self.assertNotIn(secret, text)


class ServiceHookTests(BridgeBase):
    async def test_the_service_flushes_after_a_change(self):
        svc = ResearchService(self.tmp, providers={"openai": FakeProvider("openai")}, use_lock=False)
        inv = self.seed()
        await svc.start()
        try:
            for _ in range(100):  # until the flush has marked every outbox row done
                if not self.db.one("SELECT COUNT(*) AS n FROM note_outbox WHERE status = 'pending'")["n"]:
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(len(notes.list_notes(investigation_id=inv)), 8)
        finally:
            await svc.stop()
