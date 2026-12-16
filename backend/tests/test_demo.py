"""Demo replay (app/demo.py) on a small synthetic investigation."""
import json
import sqlite3

import httpx
from fastapi import FastAPI

from tests.research_testkit import ResearchTestCase

from app import demo
from app.research.api import router as research_router
from app.research.service import ResearchService, set_service
from app.research.providers.fake import FakeProvider


def at(minute: float) -> str:
    return f"2026-12-01T10:{int(minute):02d}:{int(minute % 1 * 60):02d}.000Z"


class DemoTests(ResearchTestCase):
    def setUp(self):
        super().setUp()
        self.inv = self.seed()
        self.out = self.tmp / "demo" / str(self.inv)
        # Notes are written through the app's own data folder; the demo process points it at the demo folder.
        from unittest.mock import patch
        from app.config import settings
        p = patch.object(settings, "data_dir", self.out)
        p.start()
        self.addCleanup(p.stop)

    def seed(self) -> int:
        db = self.db
        inv = db.create_investigation("Synthetic ringing.", profile="budget", settings_snapshot={}, synthetic=True)
        other = db.create_investigation("Another synthetic case.", profile="budget", settings_snapshot={}, synthetic=True)
        with db.tx() as conn:
            def event(minute, kind, message="", stage=None, data=None):
                db.insert(conn, "events", {"investigation_id": inv, "at": at(minute), "kind": kind, "message": message,
                                           "stage": stage, "data": data})

            def task(step, key, start, stop, payload=None):
                db.insert(conn, "research_tasks", {"investigation_id": inv, "step": step, "key": key, "status": "done",
                                                   "payload": payload or {}, "attempts": 1, "created_at": at(start),
                                                   "started_at": at(start), "finished_at": at(stop)})
            h = db.insert(conn, "hypotheses", {"investigation_id": inv, "key": "ears", "title": "Ears"})
            gone = db.insert(conn, "hypotheses", {"investigation_id": inv, "key": "wax", "title": "Wax",
                                                  "status": "retired", "retired_reason": "user: checked"})
            q = db.insert(conn, "clarifying_questions", {"investigation_id": inv, "origin": "safety", "key": "k", "qround": 1,
                                                         "text": "Sudden?", "status": "answered", "answer": "no",
                                                         "answered_at": at(9)})
            query = db.insert(conn, "research_queries", {"investigation_id": inv, "hypothesis_id": h, "round": 1,
                                                         "source": "pubmed", "query": "x", "status": "done", "hit_count": 7})
            cand = db.insert(conn, "candidates", {"investigation_id": inv, "round_found": 1, "source": "pubmed",
                                                  "source_id": "1", "title": "Study", "query_ids": [query], "status": "read"})
            db.insert(conn, "screenings", {"candidate_id": cand, "decision": "include", "selected_round": 1})
            read = db.insert(conn, "paper_reads", {"investigation_id": inv, "candidate_id": cand, "round": 1, "status": "read"})
            claim = db.insert(conn, "evidence_claims", {"investigation_id": inv, "read_id": read, "claim": "c", "round": 1,
                                                        "status": "active", "verification": "supported"})
            db.insert(conn, "claim_links", {"claim_id": claim, "hypothesis_id": h, "origin": "mapping"})
            db.insert(conn, "reports", {"investigation_id": inv, "version": 1, "kind": "full", "status": "final",
                                        "markdown": "# Report", "data": {}})
            db.insert(conn, "llm_calls", {"investigation_id": inv, "provider": "openai", "model": "m", "status": "ok",
                                          "input_tokens": 10, "output_tokens": 5, "response": "secret answer",
                                          "created_at": at(0.5)})
            event(0, "created", "budget", "intake")
            task("intake", "intake:p1", 0, 1)
            event(1, "intake", "brief v1", "intake")
            event(1, "stage", "questions", "questions")
            task("questions", "questions:r1:q1", 1, 2)
            event(2, "waiting", "answers", "questions")
            event(9, "resolved", "answers", "planning")
            task("plan", "plan:s1", 9, 10)
            event(10, "waiting", "plan_approval", "planning")
            event(12, "plan_approved", "", "planning")
            event(12, "resolved", "plan_approval", "querying")
            task("queries", "queries:r1:ears", 12, 13)
            event(13, "queries", "r1:ears", "querying", {"round": 1, "hypothesis_id": h})
            event(13, "stage", "searching", "searching")
            task("search", f"search:{query}", 13, 14, {"query_id": query})
            event(14, "stage", "screening", "screening")
            task("prefilter", "prefilter:r1", 14, 14.1)
            task("screen", "screen:a", 14.1, 15, {"candidate_ids": [cand]})
            task("select", "select:r1", 15, 15.1)
            event(15.2, "stage", "reading", "reading")
            task("fetch", f"fetch:{cand}", 15.2, 15.5, {"candidate_id": cand})
            task("read", f"read:{cand}", 15.5, 18, {"candidate_id": cand})
            event(18, "read", f"c{cand}", "reading", {"candidate_id": cand, "read_id": read})
            event(18, "stage", "verifying", "verifying")
            task("verify", f"verify:r{read}", 18, 20, {"read_id": read})
            event(20, "verify", f"r{read}", "verifying", {"read_id": read})
            task("map", f"map:a:h{h}", 20, 21, {"claim_ids": [claim]})
            event(21, "stage", "gaps", "gaps")
            task("gaps", "gaps:r1", 21, 21.2, {})
            event(21.2, "round", "r2")
            event(21.2, "stage", "querying", "querying")
            late = db.insert(conn, "hypotheses", {"investigation_id": inv, "key": "jaw", "title": "Jaw", "round_added": 2})
            db.insert(conn, "research_queries", {"investigation_id": inv, "hypothesis_id": late, "round": 2, "origin": "gaps",
                                                 "source": "pubmed", "query": "y", "status": "done", "hit_count": 3})
            event(21.5, "stage", "synthesis", "synthesis")
            db.insert(conn, "research_tasks", {"investigation_id": inv, "step": "synthesis", "key": "synthesis:r1",
                                               "status": "done", "created_at": at(21.5), "started_at": at(50),
                                               "finished_at": at(52)})
            event(22, "quota_wait", "synthesis", "synthesis")
            event(50, "status", "active", "synthesis")
            event(52, "stage", "finalizing", "finalizing")
            task("finalize", "finalize:v1", 52, 53)
            event(53, "complete", "findings", "finalizing")
            conn.execute("UPDATE investigations SET status = 'complete', outcome = 'findings', stage = 'finalizing' "
                         "WHERE id = ?", (inv,))
            db.insert(conn, "events", {"investigation_id": other, "at": at(0), "kind": "created"})
        self.ids = {"h": h, "gone": gone, "q": q, "cand": cand, "claim": claim, "read": read}
        self.other = other
        return inv

    def player(self, minutes=1.0) -> demo.Player:
        demo.save(self.inv, data_dir=self.tmp)
        player = demo.Player(self.out, minutes=minutes)
        self.addCleanup(player.close)
        return player

    def rows(self, player, sql):
        conn = sqlite3.connect(player.path)
        try:
            return conn.execute(sql).fetchall()
        finally:
            conn.close()

    async def play_to(self, player, stage):
        for _ in range(60):
            if self.rows(player, "SELECT stage FROM investigations")[0][0] == stage:
                return
            await player.next()
        self.fail(f"never reached {stage}")

    def test_only_a_finished_made_up_case_is_saved_and_only_its_own_rows(self):
        with self.assertRaisesRegex(ValueError, "isn't finished"):
            demo.save(self.other, data_dir=self.tmp)
        with self.assertRaisesRegex(ValueError, "no investigation"):
            demo.save(99, data_dir=self.tmp)
        demo.save(self.inv, data_dir=self.tmp)
        conn = sqlite3.connect(self.out / demo.RECORDING)
        self.assertEqual(conn.execute("SELECT id FROM investigations").fetchall(), [(self.inv,)])
        self.assertEqual(conn.execute("SELECT response FROM llm_calls").fetchall(), [(None,)])
        conn.close()
        with self.db.tx() as tx:
            tx.execute("UPDATE investigations SET synthetic = 0 WHERE id = ?", (self.inv,))
        with self.assertRaisesRegex(ValueError, "made-up"):
            demo.save(self.inv, data_dir=self.tmp)

    def test_wording_changes_the_recording_everywhere_and_not_the_investigation(self):
        with self.db.tx() as conn:
            conn.execute("UPDATE investigations SET title = 'ringing m1' WHERE id = ?", (self.inv,))
            self.db.insert(conn, "user_segments", {"investigation_id": self.inv, "seg_id": "A1", "origin": "answer",
                                                   "ref_id": str(self.ids["q"]), "text": "Q: Sudden? A: no"})
        (self.tmp / "demo").mkdir()
        demo.wording_path(self.tmp, self.inv).write_text(json.dumps({
            "title": "Ringing in the ears", "answers": {"k": "No, it was gradual."},
            "removed": {"wax": "Examined; the ear canals were clear."}}), "utf-8")
        demo.save(self.inv, data_dir=self.tmp)
        conn = demo._connect(self.out / demo.RECORDING)
        conn.execute("INSERT INTO demo_notes VALUES (?)", (json.dumps(
            {"title": "Plan: Ringing in the ears", "content": "| Sudden? | No, it was gradual. |\nuser: Examined; the ear canals were clear."}),))
        demo.reword(conn, {"title": "Tinnitus", "answers": {"k": "No."}, "removed": {"wax": "Clear."}})
        note = json.loads(conn.execute("SELECT row FROM demo_notes").fetchone()["row"])
        self.assertEqual((note["title"], note["content"]), ("Plan: Tinnitus", "| Sudden? | No. |\nuser: Clear."))
        with self.assertRaisesRegex(ValueError, "no answered question"):
            demo.reword(conn, {"answers": {"other": "x"}})
        conn.close()
        demo.save(self.inv, data_dir=self.tmp)
        recording = demo.Recording(self.out / demo.RECORDING)
        self.assertEqual(recording.investigation["title"], "Ringing in the ears")
        self.assertEqual(recording.rows["clarifying_questions"][0]["answer"], "No, it was gradual.")
        self.assertEqual(recording.rows["user_segments"][0]["text"], "Q: Sudden? A: No, it was gradual.")
        self.assertIn("user: Examined; the ear canals were clear.", [h["retired_reason"] for h in recording.rows["hypotheses"]])
        self.assertEqual(self.db.investigation(self.inv)["title"], "ringing m1")  # the real one is as it was

    def test_first_save_writes_the_texts_to_edit(self):
        demo.save(self.inv, data_dir=self.tmp)
        path = demo.wording_path(self.tmp, self.inv)
        wording = json.loads(path.read_text("utf-8"))
        self.assertEqual((wording["answers"], wording["removed"]), ({"k": "no"}, {"wax": "checked"}))
        wording["answers"]["k"] = "No."
        path.write_text(json.dumps(wording), "utf-8")
        demo.save(self.inv, data_dir=self.tmp)
        self.assertEqual(demo.Recording(self.out / demo.RECORDING).rows["clarifying_questions"][0]["answer"], "No.")

    def test_a_failed_save_keeps_the_demo_there_was_and_a_playing_one_is_not_replaced(self):
        player = self.player()
        with self.assertRaisesRegex(ValueError, "is running"):
            demo.save(self.inv, data_dir=self.tmp)
        with self.assertRaises(demo.LockHeld):
            demo.Player(self.out)
        player.close()
        before = (self.out / demo.RECORDING).read_bytes()
        path = demo.wording_path(self.tmp, self.inv)
        for text, message in (("{", "isn't valid JSON"), ('{"answers": {"other": "x"}}', "no answered question")):
            path.write_text(text, "utf-8")
            with self.assertRaisesRegex(ValueError, message):
                demo.save(self.inv, data_dir=self.tmp)
            self.assertEqual((self.out / demo.RECORDING).read_bytes(), before)
        self.assertEqual(sorted(x.name for x in (self.tmp / "demo").iterdir()), [str(self.inv), path.name])

    def test_schedule_fills_the_time_and_leaves_out_the_waits(self):
        player = self.player(minutes=5)
        self.assertAlmostEqual(sum(s.seconds for s in player.stretches), 300, places=3)
        self.assertEqual(sum(s.hold for s in player.stretches), 2)
        self.assertFalse(any(s.start < demo._secs(at(30)) < s.end for s in player.stretches))  # the quota wait
        self.assertFalse(any(s.start < demo._secs(at(5)) < s.end for s in player.stretches))   # the person's answers

    async def test_it_starts_empty_waits_for_the_person_and_hides_what_comes_later(self):
        player = self.player()
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM investigations"), [(0,)])
        await player.advance(1000)  # not started: nothing moves
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM events"), [(0,)])
        await player.start()
        self.assertEqual(self.rows(player, "SELECT status, stage, outcome FROM investigations"), [("active", "intake", None)])
        await player.advance(1000)
        self.assertTrue(player.waiting)
        self.assertEqual(self.rows(player, "SELECT status, waiting_for FROM investigations"), [("waiting_user", "answers")])
        self.assertEqual(self.rows(player, "SELECT status, answer FROM clarifying_questions"), [("open", None)])
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM hypotheses"), [(0,)])
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM reports"), [(0,)])
        await player.advance(1000)
        self.assertTrue(player.waiting)
        await player.release()
        self.assertEqual(self.rows(player, "SELECT status, answer FROM clarifying_questions"), [("answered", "no")])
        await player.advance(1000)
        self.assertEqual(self.rows(player, "SELECT status FROM hypotheses"), [("active",), ("active",)])
        await player.release()
        self.assertEqual(self.rows(player, "SELECT status FROM hypotheses ORDER BY id"), [("active",), ("retired",)])

    async def test_studies_and_findings_change_step_by_step(self):
        player = self.player()
        await player.start()
        await self.play_to(player, "searching")
        self.assertEqual(self.rows(player, "SELECT status, hit_count FROM research_queries"), [("pending", None)])
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM candidates"), [(0,)])
        await self.play_to(player, "screening")
        self.assertEqual(self.rows(player, "SELECT status FROM candidates"), [("new",)])
        await self.play_to(player, "reading")
        self.assertEqual(self.rows(player, "SELECT status FROM candidates"), [("selected",)])
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM paper_reads"), [(0,)])
        await self.play_to(player, "verifying")
        self.assertEqual(self.rows(player, "SELECT status, verification FROM evidence_claims"), [("pending", None)])
        await self.play_to(player, "synthesis")
        self.assertEqual(self.rows(player, "SELECT status, verification FROM evidence_claims"), [("active", "supported")])
        self.assertEqual(self.rows(player, "SELECT status FROM research_tasks WHERE step = 'synthesis'"), [("running",)])
        await self.play_to(player, "finalizing")
        self.assertEqual(self.rows(player, "SELECT status, markdown FROM reports"), [("draft", None)])

    def dump(self, player):
        return {t: sorted(map(str, self.rows(player, f"SELECT * FROM {t}"))) for t in demo.TABLES}

    async def test_back_restores_every_earlier_stage_through_both_rounds(self):
        player = self.player()
        stretches = [(s.stage, s.round) for s in player.stretches]
        self.assertIn(("gaps", 1), stretches)
        self.assertEqual(stretches.count(("querying", 1)), 1)
        self.assertEqual(stretches.count(("querying", 2)), 1)
        await player.start()
        seen = [(player.index, self.dump(player))]  # at the beginning of each stage
        while not player.done:
            before = player.index
            await player.next()
            if player.index != before:
                seen.append((player.index, self.dump(player)))
        self.assertEqual(player.state()["round"], 2)
        seen.pop()  # the last stage: it is where "back" starts from
        self.assertTrue(player.state()["can_go_back"])
        for index, rows in reversed(seen):
            await player.back()
            self.assertEqual(player.index, index)
            self.assertFalse(player.done)
            self.assertEqual(self.dump(player), rows, player.stretch)
        self.assertFalse(player.state()["can_go_back"])
        await player.back()
        self.assertEqual((player.index, player.offset), (0, 0.0))
        await player.finish()
        self.assertEqual(self.rows(player, "SELECT status FROM investigations"), [("complete",)])

    async def test_the_end_is_the_recording_and_restart_clears_it(self):
        player = self.player()
        await player.finish()
        self.assertTrue(player.done)
        for table in demo.TABLES:
            played = {json.dumps([str(v) for v in r]) for r in self.rows(player, f"SELECT * FROM {table}")}
            saved = {json.dumps([str(v) for v in r.values()]) for r in player.recording.rows[table]
                     if not (table == "events" and r["kind"] in demo.PAUSE_EVENTS)}
            self.assertEqual(played, saved, table)
        await player.restart()
        self.assertFalse(player.started)
        self.assertEqual(self.rows(player, "SELECT COUNT(*) FROM events"), [(0,)])

    async def test_routes(self):
        player = self.player()
        svc = ResearchService(self.out, providers={"openai": FakeProvider("openai")}, use_lock=False)
        set_service(svc)
        self.addCleanup(set_service, None)
        app = FastAPI()
        demo.install(app, player)
        app.include_router(research_router)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            self.assertEqual((await client.get("/api/investigations")).json(), [])
            self.assertEqual((await client.post("/api/investigations", json={"problem_text": "x"})).json()["id"], self.inv)
            self.assertEqual((await client.post("/api/investigations", json={})).status_code, 409)
            r = await client.post(f"/api/investigations/{self.inv}/answers", json={"answers": {}})
            self.assertEqual(r.status_code, 409)  # it isn't waiting yet
            await client.post("/api/demo", json={"action": "next"})
            while not (await client.get("/api/demo")).json()["waiting"]:
                await client.post("/api/demo", json={"action": "next"})
            d = (await client.get(f"/api/investigations/{self.inv}")).json()
            self.assertEqual((d["status"], d["demo"]["answers"]), ("waiting_user", {str(self.ids["q"]): "no"}))
            self.assertEqual(d["demo"]["retire"], {"wax": "checked"})
            r = await client.post(f"/api/investigations/{self.inv}/answers", json={"answers": {}})
            self.assertEqual(r.status_code, 200)
            for method, path in (("DELETE", f"/api/investigations/{self.inv}"),
                                 ("POST", f"/api/investigations/{self.inv}/cancel"), ("PUT", "/api/research/settings"),
                                 ("GET", "/api/integrations/pubmed/peek")):
                self.assertEqual((await client.request(method, path)).status_code, 403, path)
            self.assertTrue((await client.post("/api/demo", json={"action": "report"})).json()["done"])
            d = (await client.get(f"/api/investigations/{self.inv}")).json()
            self.assertEqual((d["status"], d["outcome"]), ("complete", "findings"))


if __name__ == "__main__":
    import unittest
    unittest.main()
