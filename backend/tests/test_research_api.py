"""1G.1 Research API (PLAN B13, B16): loopback guard, create with pre-flight / privacy gate / quota / one open
investigation, waiting actions, controls, secure delete with Notes, data routes, settings, knowledge cache, readiness,
status. Fake providers only; no task is executed (the step tests cover the pipeline). Synthetic text only."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI

from tests.research_testkit import ResearchTestCase
from app import notes
from app.config import settings as app_settings
from app.research import api, quota
from app.research.providers import FakeProvider
from app.research.service import ResearchService, set_service
from app.research.steps import questions

TEXT = "Synthetic test case: a dull ache behind the left knee after running, for two weeks."


class ApiBase(ResearchTestCase):
    async def asyncSetUp(self):
        self._notes = patch.object(notes.settings, "data_dir", Path(self.tmp))
        self._notes.start()
        self.svc = ResearchService(self.tmp, providers={"openai": FakeProvider("openai")}, use_lock=False)
        set_service(self.svc)
        app = FastAPI()
        app.include_router(api.router)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    async def asyncTearDown(self):
        await self.client.aclose()
        set_service(None)
        self._notes.stop()

    async def share_data(self, shares: bool = True):
        r = await self.client.put("/api/research/settings", json={
            "profile": "budget", "overrides": {"privacy": {"openai_project_shares_data": shares}}})
        self.assertEqual(r.status_code, 200, r.text)

    async def create(self, **extra):
        body = {"problem_text": TEXT, "synthetic": True, **extra}
        return await self.client.post("/api/investigations", json=body)

    async def created(self) -> int:
        await self.share_data()
        r = await self.create()
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def wait_for(self, inv_id: int, waiting_for: str):
        self.svc.db.update_investigation(inv_id, status="waiting_user", waiting_for=waiting_for, active_since=None)


class GuardTests(ApiBase):
    async def test_refuses_unless_bound_to_loopback(self):
        with patch.dict(os.environ, {"HELIX_HOST": "0.0.0.0", "HELIX_ALLOW_REMOTE": ""}):
            r = await self.client.get("/api/investigations")
            self.assertEqual(r.status_code, 403)
            self.assertEqual((await self.client.get("/api/research/status")).status_code, 403)
        with patch.dict(os.environ, {"HELIX_HOST": "0.0.0.0", "HELIX_ALLOW_REMOTE": "1"}):
            self.assertEqual((await self.client.get("/api/investigations")).status_code, 200)
        self.assertEqual((await self.client.get("/api/investigations")).status_code, 200)


class CreateTests(ApiBase):
    async def test_privacy_question_must_be_answered_first(self):
        r = await self.create()
        self.assertEqual(r.status_code, 422)
        self.assertIn("privacy question", " ".join(r.json()["detail"]["preflight"]["errors"]))
        self.assertEqual(self.svc.db.list_investigations(), [])

    async def test_shared_project_blocks_real_text(self):
        await self.share_data(True)
        r = await self.create(synthetic=False)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Real health text is blocked", " ".join(r.json()["detail"]["preflight"]["errors"]))

    async def test_creates_queues_intake_and_allows_one_open(self):
        await self.share_data()
        r = await self.create(title="knee")
        self.assertEqual(r.status_code, 201, r.text)
        out = r.json()
        self.assertEqual((out["status"], out["stage"], out["synthetic"], out["title"]), ("active", "intake", True, "knee"))
        self.assertEqual(out["preflight"]["providers"], ["openai"])
        tasks = self.svc.db.tasks(out["id"])
        self.assertEqual([t["step"] for t in tasks], ["intake"])
        inv = self.svc.db.investigation(out["id"])
        self.assertEqual(inv["settings_snapshot"]["profile"], "budget")
        self.assertTrue(inv["settings_snapshot"]["privacy"]["openai_project_shares_data"])
        again = await self.create()
        self.assertEqual(again.status_code, 409)

    async def test_autonomy_and_overrides_go_into_the_snapshot(self):
        await self.share_data()
        r = await self.create(autonomy="autonomous", overrides={"guards": {"max_tokens": 1_000_000}})
        self.assertEqual(r.status_code, 201, r.text)
        snap = self.svc.db.investigation(r.json()["id"])["settings_snapshot"]
        self.assertEqual(snap["autonomy"], "autonomous")
        self.assertEqual(snap["guards"]["max_tokens"], 1_000_000)
        self.assertEqual((await self.create(overrides={"autonomy": "sometimes"})).status_code, 409)  # still open

    async def test_invalid_settings_and_empty_text(self):
        await self.share_data()
        self.assertEqual((await self.create(overrides={"autonomy": "sometimes"})).status_code, 422)
        self.assertEqual((await self.create(problem_text="   ")).status_code, 422)
        self.assertEqual((await self.create(problem_text="x" * 20_001)).status_code, 422)

    async def test_refuses_when_the_day_quota_cannot_fit_a_case(self):
        await self.share_data()
        quota.default_ledger().add_external("openai", 2_390_000)
        r = await self.create()
        self.assertEqual(r.status_code, 429)
        self.assertFalse(r.json()["detail"]["quota"]["case_can_start"])
        self.assertEqual(self.svc.db.list_investigations(), [])

    async def test_case_limits_go_into_the_snapshot(self):
        await self.share_data()
        r = await self.create(max_tokens=5_000_000, max_papers=20, max_cost_usd=12.5)
        self.assertEqual(r.status_code, 201, r.text)
        g = self.svc.db.investigation(r.json()["id"])["settings_snapshot"]["guards"]
        self.assertEqual((g["max_tokens"], g["max_total_papers"], g["max_cost_usd"]), (5_000_000, 20, 12.5))
        limits = (await self.client.get(f"/api/investigations/{r.json()['id']}")).json()["limits"]
        self.assertEqual(limits, {"max_tokens": 5_000_000, "max_papers": 20, "max_cost_usd": 12.5, "max_rounds": 2})

    async def test_default_limit_is_2m(self):
        inv_id = await self.created()
        g = self.svc.db.investigation(inv_id)["settings_snapshot"]["guards"]
        self.assertEqual((g["max_tokens"], g["max_total_papers"], g["max_cost_usd"]), (2_000_000, 12, None))

    async def test_case_limits_are_validated(self):
        await self.share_data()
        for bad in ({"max_tokens": 999_999}, {"max_tokens": 10_000_001}, {"max_papers": 0}, {"max_cost_usd": 0}):
            self.assertEqual((await self.create(**bad)).status_code, 422, bad)
        self.assertEqual(self.svc.db.list_investigations(), [])

    async def test_a_case_starts_when_the_day_has_room_for_its_first_part(self):
        await self.share_data()
        quota.default_ledger().add_external("openai", 1_300_000)  # 1.1M left today
        self.assertEqual((await self.create()).status_code, 429)  # a 2M case needs 2M to start
        r = await self.create(max_tokens=1_000_000)
        self.assertEqual(r.status_code, 201, r.text)

    async def test_no_start_check_when_the_daily_quota_is_off(self):
        await self.share_data()
        quota.default_ledger().add_external("openai", 2_390_000)
        with patch.object(app_settings, "daily_quota", False):
            self.assertEqual((await self.create()).status_code, 201)

    async def test_case_shape_estimate(self):
        r = await self.client.get("/api/research/case-shape", params={"max_tokens": 5_000_000})
        self.assertEqual(r.status_code, 200, r.text)
        e = r.json()
        self.assertEqual((e["papers"], e["rounds"], e["quota_days"], e["daily_quota"]), (41, 3, 3, True))
        r = await self.client.get("/api/research/case-shape", params={"max_tokens": 2_000_000, "max_papers": 30})
        self.assertEqual((r.json()["papers"], r.json()["rounds"]), (30, 3))
        self.assertEqual((await self.client.get("/api/research/case-shape",
                                                params={"max_tokens": 500_000})).status_code, 422)

    async def test_no_problem_text_in_logs_or_events(self):
        await self.share_data()
        with self.assertLogs("helix", level="DEBUG") as logs:
            logging.getLogger("helix").debug("canary start")
            inv_id = (await self.create()).json()["id"]
        self.assertNotIn("left knee", "\n".join(logs.output))
        events = self.svc.db.query("SELECT message, data FROM events WHERE investigation_id = ?", (inv_id,))
        self.assertNotIn("left knee", repr(events))


class DetailTests(ApiBase):
    async def test_detail_and_list(self):
        inv_id = await self.created()
        r = await self.client.get(f"/api/investigations/{inv_id}")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["problem_text"], TEXT)
        for key in ("complaints", "systems", "special_populations", "readiness", "usage", "providers",
                    "independence", "brief", "questions", "safety", "hypotheses", "autonomy", "open_tasks"):
            self.assertIn(key, d)
        self.assertEqual(d["open_tasks"], 1)
        listed = (await self.client.get("/api/investigations")).json()
        self.assertEqual([i["id"] for i in listed], [inv_id])
        self.assertNotIn("problem_text", listed[0])
        self.assertEqual((await self.client.get("/api/investigations/999")).status_code, 404)

    async def test_patch_title(self):
        inv_id = await self.created()
        r = await self.client.patch(f"/api/investigations/{inv_id}", json={"title": " Knee "})
        self.assertEqual(r.json()["title"], "Knee")


class WaitingTests(ApiBase):
    async def test_actions_need_the_matching_wait(self):
        inv_id = await self.created()
        for method, path, body in (("put", "problem", {"problem_text": "new"}), ("post", "answers", {"answers": {}}),
                                   ("post", "safety/acknowledge", None), ("put", "plan", {})):
            r = await self.client.request(method.upper(), f"/api/investigations/{inv_id}/{path}", json=body)
            self.assertEqual(r.status_code, 409, path)

    async def test_problem_rewrite_starts_intake_again(self):
        inv_id = await self.created()
        with self.svc.db.tx() as conn:
            conn.execute("DELETE FROM research_tasks WHERE investigation_id = ?", (inv_id,))
        self.wait_for(inv_id, "problem_rewrite")
        r = await self.client.put(f"/api/investigations/{inv_id}/problem",
                                  json={"problem_text": "Synthetic: knee ache after runs, three weeks."})
        self.assertEqual(r.status_code, 200, r.text)
        inv = self.svc.db.investigation(inv_id)
        self.assertEqual((inv["status"], inv["stage"], inv["problem_version"]), ("active", "intake", 2))
        self.assertEqual([t["step"] for t in self.svc.db.tasks(inv_id, statuses=["queued"])], ["intake"])

    async def test_detail_carries_the_waiting_message(self):
        inv_id = await self.created()
        self.assertIsNone((await self.client.get(f"/api/investigations/{inv_id}")).json()["waiting_message"])
        self.wait_for(inv_id, "answers")
        self.svc.db.event(inv_id, "waiting", "answers", data={"message": "Please answer what you can."})
        d = (await self.client.get(f"/api/investigations/{inv_id}")).json()
        self.assertEqual(d["waiting_message"], "Please answer what you can.")

    async def test_detail_shows_a_quota_wait(self):
        inv_id = await self.created()
        self.assertIsNone((await self.client.get(f"/api/investigations/{inv_id}")).json()["quota_wait_until"])
        with self.svc.db.tx() as conn:
            conn.execute("UPDATE research_tasks SET not_before = '2026-12-03T00:00:05.000Z', error_kind = 'quota' "
                         "WHERE investigation_id = ?", (inv_id,))
        d = (await self.client.get(f"/api/investigations/{inv_id}")).json()
        self.assertEqual(d["quota_wait_until"], "2026-12-03T00:00:05.000Z")

    async def test_safety_acknowledge(self):
        inv_id = await self.created()
        self.wait_for(inv_id, "safety_ack")
        r = await self.client.post(f"/api/investigations/{inv_id}/safety/acknowledge")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.svc.db.investigation(inv_id)["stage"], "safety")

    async def test_answers_are_passed_to_the_answer_step(self):
        inv_id = await self.created()
        self.wait_for(inv_id, "answers")
        seen = {}

        def fake_answer(answers):
            seen.update(answers)
            return lambda sc: None  # stays waiting
        with patch.object(questions, "answer", fake_answer):
            r = await self.client.post(f"/api/investigations/{inv_id}/answers",
                                       json={"answers": {"12": "No fever", "13": None}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(seen, {"12": "No fever", "13": None})
        long = await self.client.post(f"/api/investigations/{inv_id}/answers", json={"answers": {"1": "x" * 2001}})
        self.assertEqual(long.status_code, 422)

    def seed_plan(self, inv_id):
        from app.research.db import now
        with self.svc.db.tx() as conn:
            self.svc.db.insert(conn, "case_briefs", {"investigation_id": inv_id, "version": 1, "source": "intake",
                                                     "created_at": now(), "data": {"case_features": [
                                                         {"key": "after_runs", "text": "worse after runs", "seg_ids": ["U1"]},
                                                         {"key": "stairs", "text": "worse on stairs", "seg_ids": ["U1"]}]}})
            for i, kind in enumerate(["red_flag", "common", "common", "common", "less_common"]):
                self.svc.db.insert(conn, "hypotheses", {"investigation_id": inv_id, "key": f"h{i}", "title": f"H{i}",
                                                        "kind": kind, "prior": "moderate",
                                                        "features_explained": ["after_runs"]})

    async def test_plan_add_and_retire(self):
        inv_id = await self.created()
        self.seed_plan(inv_id)
        self.wait_for(inv_id, "plan_approval")
        new = {"key": "itb_syndrome", "title": "Iliotibial band syndrome", "description": "Synthetic",
               "kind": "common", "prior": "low", "features_explained": ["stairs"]}
        r = await self.client.put(f"/api/investigations/{inv_id}/plan",
                                  json={"retire": {"h4": "not relevant"}, "add": [new]})
        self.assertEqual(r.status_code, 200, r.text)
        rows = {h["key"]: h for h in self.svc.db.query("SELECT key, status, origin FROM hypotheses WHERE "
                                                        "investigation_id = ?", (inv_id,))}
        self.assertEqual((rows["itb_syndrome"]["status"], rows["itb_syndrome"]["origin"]), ("active", "user"))
        self.assertEqual(rows["h4"]["status"], "retired")
        self.assertEqual(self.svc.db.investigation(inv_id)["stage"], "querying")

    async def test_plan_add_with_an_unknown_feature_is_422(self):
        inv_id = await self.created()
        self.seed_plan(inv_id)
        self.wait_for(inv_id, "plan_approval")
        r = await self.client.put(f"/api/investigations/{inv_id}/plan", json={"add": [
            {"key": "x", "title": "X", "kind": "common", "prior": "low", "features_explained": ["nope"]}]})
        self.assertEqual(r.status_code, 422)
        self.assertIn("unknown case feature", r.text)

    async def test_plan_check_failure_is_422(self):
        inv_id = await self.created()
        self.wait_for(inv_id, "plan_approval")
        r = await self.client.put(f"/api/investigations/{inv_id}/plan", json={"retire": {"nope": "not relevant"}})
        self.assertEqual(r.status_code, 422)
        self.assertIn("not an active hypothesis", r.text)
        self.assertEqual(self.svc.db.investigation(inv_id)["status"], "waiting_user")


class ControlTests(ApiBase):
    async def test_pause_resume_cancel(self):
        inv_id = await self.created()
        base = f"/api/investigations/{inv_id}"
        self.assertEqual((await self.client.post(f"{base}/pause")).json()["status"], "paused")
        self.assertEqual((await self.client.post(f"{base}/pause")).status_code, 409)
        self.assertEqual((await self.client.post(f"{base}/resume")).json()["status"], "active")
        self.assertEqual((await self.client.post(f"{base}/retry")).status_code, 409)
        self.assertEqual((await self.client.post(f"{base}/cancel")).json()["status"], "cancelled")
        self.assertEqual(self.svc.db.tasks(inv_id)[0]["status"], "cancelled")
        task = self.svc.db.tasks(inv_id)[0]["id"]
        self.assertEqual((await self.client.post(f"{base}/tasks/{task}/retry")).status_code, 409)
        self.assertEqual((await self.client.post("/api/investigations/999/pause")).status_code, 404)


class DeleteTests(ApiBase):
    async def note(self, inv_id):
        return notes.create_research_note(investigation_id=inv_id, kind="case_brief", artifact_key="brief",
                                          title="Synthetic brief", content="synthetic")

    async def test_running_investigation_cannot_be_deleted(self):
        inv_id = await self.created()
        self.assertEqual((await self.client.delete(f"/api/investigations/{inv_id}")).status_code, 409)

    async def test_delete_detaches_notes_by_default(self):
        inv_id = await self.created()
        await self.note(inv_id)
        await self.client.post(f"/api/investigations/{inv_id}/cancel")
        r = await self.client.delete(f"/api/investigations/{inv_id}")
        self.assertEqual(r.json(), {"deleted": inv_id, "notes_detached": 1})
        self.assertIsNone(self.svc.db.investigation(inv_id))
        self.assertEqual(self.svc.db.tasks(inv_id), [])
        kept = notes.list_notes()
        self.assertEqual(len(kept), 1)
        self.assertIsNone(kept[0]["investigation_id"] if isinstance(kept[0], dict) else kept[0].investigation_id)

    async def test_delete_with_notes(self):
        inv_id = await self.created()
        await self.note(inv_id)
        await self.client.post(f"/api/investigations/{inv_id}/cancel")
        r = await self.client.delete(f"/api/investigations/{inv_id}?delete_notes=true")
        self.assertEqual(r.json(), {"deleted": inv_id, "notes_deleted": 1})
        self.assertEqual(len(notes.list_notes()), 0)


class DataTests(ApiBase):
    ROUTES = ("events", "tasks", "knowledge", "grounding", "queries", "candidates", "papers", "studies", "claims",
              "matrix", "coverage", "reports", "llm-calls", "rejected")

    async def test_every_data_route_answers(self):
        inv_id = await self.created()
        for route in self.ROUTES:
            r = await self.client.get(f"/api/investigations/{inv_id}/{route}")
            self.assertEqual(r.status_code, 200, route)
            self.assertEqual((await self.client.get(f"/api/investigations/999/{route}")).status_code, 404, route)
        events = (await self.client.get(f"/api/investigations/{inv_id}/events")).json()
        self.assertGreaterEqual(events["total"], 1)
        last = events["items"][-1]["id"]
        self.assertEqual((await self.client.get(f"/api/investigations/{inv_id}/events?after={last}")).json()["items"], [])

    async def test_tasks_newest_first(self):
        inv_id = await self.created()
        with self.svc.db.tx() as conn:
            for n in range(3):
                self.svc.db.queue_task(conn, inv_id, "dummy", f"dummy:{n}", {})
        items = (await self.client.get(f"/api/investigations/{inv_id}/tasks")).json()["items"]
        ids = [t["id"] for t in items]
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertEqual(items[0]["key"], "dummy:2")
        self.assertEqual([t["key"] for t in (await self.client.get(
            f"/api/investigations/{inv_id}/tasks?limit=1")).json()["items"]], ["dummy:2"])  # the limit keeps the newest

    async def test_reports_and_markdown(self):
        inv_id = await self.created()
        with self.svc.db.tx() as conn:
            self.svc.db.insert(conn, "reports", {"investigation_id": inv_id, "version": 1, "kind": "full",
                                                 "status": "final", "markdown": "# Synthetic report"})
        listed = (await self.client.get(f"/api/investigations/{inv_id}/reports")).json()
        self.assertEqual([r["version"] for r in listed], [1])
        self.assertNotIn("markdown", listed[0])
        md = await self.client.get(f"/api/investigations/{inv_id}/reports/1/markdown")
        self.assertEqual(md.status_code, 200)
        self.assertEqual(md.text, "# Synthetic report")
        self.assertIn("attachment", md.headers["content-disposition"])
        self.assertEqual((await self.client.get(f"/api/investigations/{inv_id}/reports/2")).status_code, 404)

    async def test_report_pdf(self):
        inv_id = await self.created()
        with self.svc.db.tx() as conn:
            self.svc.db.insert(conn, "reports", {"investigation_id": inv_id, "version": 1, "kind": "full",
                                                 "status": "final", "data": {"level": "full"},
                                                 "markdown": "# Research report\n\n## In plain words\n- Synthetic."})
            self.svc.db.insert(conn, "reports", {"investigation_id": inv_id, "version": 2, "kind": "full",
                                                 "status": "draft"})
        r = await self.client.get(f"/api/investigations/{inv_id}/reports/1/pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(f'attachment; filename="helix-investigation-{inv_id}-v1.pdf"', r.headers["content-disposition"])
        inline = await self.client.get(f"/api/investigations/{inv_id}/reports/1/pdf?inline=true")
        self.assertTrue(inline.headers["content-disposition"].startswith("inline"))
        self.assertEqual((await self.client.get(f"/api/investigations/{inv_id}/reports/2/pdf")).status_code, 404)
        self.assertEqual((await self.client.get(f"/api/investigations/{inv_id}/reports/9/pdf")).status_code, 404)

    async def test_llm_calls_leave_out_request_and_response(self):
        inv_id = await self.created()
        self.svc.db.log_call({"investigation_id": inv_id, "step": "intake", "role": "intake", "provider": "openai",
                              "model": "m", "prompt_version": "v", "cache_key": "k", "cached": 0,
                              "input_tokens": 10, "output_tokens": 5, "status": "ok",
                              "request_excerpt": "secret prompt", "response": "secret answer", "created_at": "t"})
        items = (await self.client.get(f"/api/investigations/{inv_id}/llm-calls")).json()["items"]
        self.assertEqual(len(items), 1)
        self.assertNotIn("response", items[0])
        self.assertNotIn("request_excerpt", items[0])

    async def test_votes_and_attestations_belong_to_the_investigation(self):
        inv_id = await self.created()
        self.assertEqual((await self.client.get(f"/api/investigations/{inv_id}/claims/5/votes")).status_code, 404)
        self.assertEqual((await self.client.get(f"/api/investigations/{inv_id}/knowledge/5/attestations")).status_code,
                         404)


class ResearchRouteTests(ApiBase):
    async def test_settings_put_refreshes_and_reset(self):
        r = await self.client.get("/api/research/settings")
        self.assertEqual(r.json()["profile"], "budget")
        bad = await self.client.put("/api/research/settings", json={"profile": "budget",
                                                                     "overrides": {"autonomy": "sometimes"}})
        self.assertEqual(bad.status_code, 422)
        ok = await self.client.put("/api/research/settings", json={"profile": "budget",
                                                                    "overrides": {"autonomy": "autonomous"}})
        self.assertEqual(ok.json()["settings"]["autonomy"], "autonomous")
        self.assertEqual(self.svc.context.settings.autonomy, "autonomous")
        reset = await self.client.post("/api/research/settings/reset")
        self.assertEqual(reset.json()["overrides"], {})
        self.assertEqual(self.svc.settings.autonomy, "review_plan")

    async def test_profiles_models_knowledge_readiness_status(self):
        profiles = (await self.client.get("/api/research/profiles")).json()
        self.assertIn("budget", [p["id"] for p in profiles])
        models = (await self.client.get("/api/research/models")).json()
        self.assertTrue(models["keys"]["openai"])
        knowledge = (await self.client.get("/api/research/knowledge")).json()
        self.assertGreater(knowledge["floor"]["rules"], 0)
        self.assertIn("tinnitus", [p["complaint"] for p in knowledge["packs"]])
        readiness = (await self.client.get("/api/research/readiness")).json()["systems"]
        self.assertIn("neurology", [s["system"] for s in readiness])
        status = (await self.client.get("/api/research/status")).json()
        self.assertEqual(status["profile"], "budget")
        self.assertEqual(status["quota"][0]["provider"], "openai")
        self.assertEqual(status["quota"][0]["ceiling"], 2_400_000)

    async def test_knowledge_cache_clear(self):
        self.svc.db.knowledge_cache_put("k1", complaint_key="D000001", mesh_ui="D000001", population="general",
                                        versions={}, status="ok", gap_reason=None, payload={})
        r = await self.client.post("/api/research/knowledge/cache/clear")
        self.assertEqual(r.json(), {"removed": 1})
        self.assertEqual(self.svc.db.knowledge_cache_stats()["entries"], 0)

    async def test_probe_skips_providers_without_a_key(self):
        self.svc.context.providers = {}
        r = await self.client.post("/api/research/models/probe")
        self.assertTrue(r.json()["probes"])
        self.assertTrue(all(p["status"] == "skipped" for p in r.json()["probes"]))


class LifecycleTests(ResearchTestCase):
    async def test_one_worker_per_data_folder_and_settings_refresh(self):
        fake = {"openai": FakeProvider("openai")}
        first = ResearchService(self.tmp, providers=fake)
        second = ResearchService(self.tmp, providers=fake)
        try:
            self.assertTrue(await first.start())
            self.assertTrue(first.worker.enabled)
            self.assertFalse(await second.start())  # the instance lock is held
            self.assertFalse(second.worker.enabled)
        finally:
            await first.stop()
            await second.stop()
        self.assertFalse(first.worker.enabled)
        third = ResearchService(self.tmp, providers=fake)
        try:
            self.assertTrue(await third.start())  # released on stop
        finally:
            await third.stop()

    async def test_starting_the_app_pauses_what_was_left_active(self):
        svc = ResearchService(self.tmp, providers={"openai": FakeProvider("openai")}, use_lock=False)
        inv = svc.db.create_investigation("Synthetic.", profile="budget", settings_snapshot={}, synthetic=True)
        await svc.start()
        await svc.stop()
        self.assertEqual(svc.db.investigation(inv)["status"], "paused")


class InvestigationSettingsTests(ApiBase):
    async def test_model_calls_use_the_investigation_settings_not_the_saved_ones(self):
        # 12-02 live smoke: saved profile `dev` (Ollama in some roles), case created on `budget`; the worker resolved
        # roles from the saved settings and sent brief_check to Ollama.
        r = await self.client.put("/api/research/settings", json={
            "profile": "dev", "overrides": {"privacy": {"openai_project_shares_data": True}}})
        self.assertEqual(r.status_code, 200, r.text)
        created = await self.create(profile="budget")
        self.assertEqual(created.status_code, 201, created.text)
        inv_id = created.json()["id"]
        ctx = self.svc.context.with_task(task_id=1, step="intake", investigation_id=inv_id)
        self.assertEqual(ctx.settings.profile, "budget")
        self.assertEqual(ctx.settings.model_dump(mode="json"), self.svc.db.investigation(inv_id)["settings_snapshot"])
        families = {m.family for role in ctx.settings.roles.values() for m in role.members}
        self.assertEqual(families, {"openai"})
        self.assertEqual(self.svc.context.with_task(task_id=1, step="x").settings.profile, "dev")  # no investigation
