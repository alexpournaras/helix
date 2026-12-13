"""1A.10 eval runner (Part E, G.3–4): case loading, fake / replay / live modes, waits, E1 checks, compare."""

import asyncio
import json
import tempfile
from pathlib import Path

import httpx

from tests.research_testkit import ResearchTestCase
from app.research import settings as S, transport
from app.research.pipeline import Complete, Pipeline, StageDef, StepDef, Wait
from eval import run as ev


def _write(folder: Path, name: str, data: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    import yaml
    (folder / name).write_text(yaml.safe_dump(data), "utf-8")


CASE = {"id": "ent.synthetic-1", "system": "ent", "synthetic": True, "problem_text": "Synthetic problem.",
        "profile": "quality", "answers": {"q1": "Synthetic answer."}}


def factory(fetch_url: str | None = None):
    """intake (optionally one HTTP call) → wait for answers → done."""
    seen = {"answers": None}

    def build(ctx):
        async def intake(tc):
            if fetch_url:
                async with transport.client() as client:
                    (await client.get(fetch_url)).raise_for_status()
            return None

        def intake_done(sc):
            return Wait("answers") if seen["answers"] is None else "done"

        stages = {"intake": StageDef("intake", on_enter=lambda sc: sc.queue("intake", "intake:1"),
                                     on_complete=intake_done),
                  "done": StageDef("done", on_complete=lambda sc: Complete("findings"))}
        steps = {"intake": StepDef("intake", intake)}

        def answer(case, inv):
            def apply(sc):
                seen["answers"] = dict(case.answers)
                return "done"
            return apply

        return Pipeline(stages=stages, steps=steps), {"answers": answer}

    build.seen = seen
    return build


class CaseLoadingTests(ResearchTestCase):
    def test_load_filter_and_examples(self):
        folder = self.tmp / "cases"
        _write(folder / "ent", "a.yaml", CASE)
        _write(folder / "ent", "_example.yaml", {**CASE, "id": "example"})
        _write(folder / "skin", "b.yaml", {**CASE, "id": "skin.synthetic-1", "system": "skin"})
        self.assertEqual([c.id for c in ev.load_cases(folder)], ["ent.synthetic-1", "skin.synthetic-1"])
        self.assertEqual([c.id for c in ev.load_cases(folder, "skin.synthetic-1")], ["skin.synthetic-1"])

    def test_real_cases_are_refused(self):
        folder = self.tmp / "cases"
        _write(folder, "real.yaml", {**CASE, "synthetic": False})
        with self.assertRaises(ValueError):
            ev.load_cases(folder)

    def test_duplicate_ids_are_refused(self):
        folder = self.tmp / "cases"
        _write(folder, "a.yaml", CASE)
        _write(folder, "b.yaml", CASE)
        with self.assertRaises(ValueError):
            ev.load_cases(folder)

    def test_repo_example_case_is_valid(self):
        example = Path(ev.CASES_DIR) / "_example.yaml"
        import yaml
        ev.EvalCase.model_validate(yaml.safe_load(example.read_text("utf-8")))


class RunTests(ResearchTestCase):
    async def test_fake_mode_answers_waits_and_writes_results(self):
        build = factory()
        report = await ev.run([ev.EvalCase(**CASE)], mode="fake", factory=build, name="t",
                              recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        case = report["cases"][0]
        self.assertEqual((case["status"], case["outcome"], case["waits"]), ("complete", "findings", ["answers"]))
        self.assertTrue(case["e1_ok"])
        self.assertEqual(build.seen["answers"], {"q1": "Synthetic answer."})
        saved = json.loads((self.tmp / "results" / "t-fake.json").read_text("utf-8"))
        self.assertEqual(saved["summary"], {"cases": 1, "complete": 1, "e1_failures": 0, "tokens": 0, "over_target": []})

    async def test_fake_mode_blocks_the_network(self):
        report = await ev.run([ev.EvalCase(**CASE)], mode="fake", factory=factory("https://example.test/x"), name="t",
                              recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        self.assertEqual(report["cases"][0]["status"], "failed")

    async def test_replay_serves_recordings_and_fails_on_unknown_requests(self):
        rec = self.tmp / "rec" / "t"

        def handler(request):
            return httpx.Response(200, json={"ok": True})
        async with httpx.AsyncClient(transport=transport.RecordTransport(rec, inner=httpx.MockTransport(handler))) as c:
            await c.get("https://example.test/x")

        report = await ev.run([ev.EvalCase(**CASE)], mode="replay", factory=factory("https://example.test/x"),
                              name="t", recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        self.assertEqual(report["cases"][0]["status"], "complete")
        report = await ev.run([ev.EvalCase(**CASE)], mode="replay", factory=factory("https://example.test/other"),
                              name="t", recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        self.assertEqual(report["cases"][0]["status"], "failed")

    async def test_replay_without_recordings_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            await ev.run([ev.EvalCase(**CASE)], mode="replay", factory=factory(), name="missing",
                         recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")

    async def test_live_mode_stops_at_preflight_without_the_privacy_answer(self):
        report = await ev.run([ev.EvalCase(**CASE)], mode="live", factory=factory(), name="t",
                              recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        case = report["cases"][0]
        self.assertEqual(case["status"], "preflight_failed")
        self.assertTrue(any("privacy question" in e for e in case["errors"]))

    async def test_live_mode_uses_the_saved_privacy_answer(self):
        S.SettingsStore(self.tmp / "research.json").save("dev", {"privacy": {"openai_project_shares_data": True}})
        self.assertEqual(ev.local_overrides(), {"privacy": {"openai_project_shares_data": True}})
        report = await ev.run([ev.EvalCase(**CASE)], mode="live", factory=factory(), name="t",
                              recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        self.assertNotEqual(report["cases"][0]["status"], "preflight_failed")

    async def test_a_slow_case_is_reported_as_a_timeout(self):
        def slow_factory(ctx):
            async def step(tc):
                await asyncio.sleep(5)
            stages = {"intake": StageDef("intake", on_enter=lambda sc: sc.queue("intake", "intake:1"),
                                         on_complete=lambda sc: Complete("findings"))}
            return Pipeline(stages=stages, steps={"intake": StepDef("intake", step)}), {}
        report = await ev.run([ev.EvalCase(**CASE)], mode="fake", factory=slow_factory, name="t",
                              recordings_root=self.tmp / "rec", results_dir=self.tmp / "results", timeout=0.3)
        self.assertEqual(report["cases"][0]["status"], "timeout")
        self.assertTrue((self.tmp / "results" / "t-fake.json").exists())

    async def test_settings_overlays_reach_the_run(self):
        seen = {}

        def capture(ctx):
            seen["settings"] = ctx.settings
            return factory()(ctx)
        case = ev.EvalCase(**{**CASE, "settings": {"guards": {"max_screened": 200}, "loop": {"max_rounds": 2}}})
        report = await ev.run([case], mode="fake", factory=capture, name="t", recordings_root=self.tmp / "rec",
                              results_dir=self.tmp / "results", settings={"loop": {"max_rounds": 1}})
        s = seen["settings"].model_dump()
        self.assertEqual(s["guards"]["max_screened"], 200)  # the case's overlay
        self.assertEqual(s["loop"]["max_rounds"], 1)  # the command line's overlay wins over the case's
        self.assertEqual(s["guards"]["max_total_papers"], 120)  # untouched keys keep the profile's value
        self.assertEqual(report["cases"][0]["settings_overlay"],
                         {"guards": {"max_screened": 200}, "loop": {"max_rounds": 1}})

    def test_overlays_cant_change_privacy_or_profile(self):
        for bad in ({"privacy": {"store_prompts": True}}, {"profile": "quality"}):
            with self.assertRaises(ValueError):
                ev.EvalCase(**{**CASE, "settings": bad})
            with self.assertRaises(ValueError):
                ev.check_overlay(bad)

    def test_unknown_setting_is_an_error(self):
        with self.assertRaises(ValueError):
            ev.EvalCase(**{**CASE, "settings": {"guards": {"max_screened": "many"}}})

    def test_set_arguments_and_settings_files(self):
        self.assertEqual(ev.parse_sets(["guards.max_tokens=2000000", "snowball.enabled=false", "search.sources=[pubmed]"]),
                         {"guards": {"max_tokens": 2000000}, "snowball": {"enabled": False},
                          "search": {"sources": ["pubmed"]}})
        with self.assertRaises(ValueError):
            ev.parse_sets(["no-equals-sign"])
        path = self.tmp / "limits.yaml"
        path.write_text("guards: {max_screened: 50}\n", "utf-8")
        self.assertEqual(ev.overlay_from(str(path), ["guards.max_tokens=10"]),
                         {"guards": {"max_screened": 50, "max_tokens": 10}})

    def test_profile_option_replaces_each_cases_profile(self):
        cases = ev.with_profile([ev.EvalCase(**CASE)], "dev_ollama")
        self.assertEqual(cases[0].profile, "dev_ollama")
        self.assertEqual(ev.with_profile([ev.EvalCase(**CASE)], None)[0].profile, "quality")
        with self.assertRaises(ValueError):
            ev.with_profile([ev.EvalCase(**CASE)], "no_such_profile")

    def test_repo_limit_files_are_valid(self):
        files = sorted(Path(ev.LIMITS_DIR).glob("*.yaml"))
        self.assertTrue(files)
        for path in files:
            overlay = ev.overlay_from(str(path), [])
            S.build("dev_openai", overlay)  # validates

    def test_compare(self):
        old = {"cases": [{"id": "a", "status": "complete", "outcome": "findings", "e1_ok": True},
                         {"id": "gone", "status": "complete"}]}
        new = {"cases": [{"id": "a", "status": "complete", "outcome": "insufficient_evidence", "e1_ok": True},
                         {"id": "b", "status": "complete"}]}
        self.assertEqual(ev.compare(old, new), ["a: outcome findings → insufficient_evidence", "b: new case",
                                                "gone: no longer run"])

    def test_missing_factory_explains_itself(self):
        with self.assertRaises(SystemExit) as caught:
            ev.load_factory("app.research.steps:no_such_factory")
        self.assertIn("isn't available", str(caught.exception))

    def test_default_factory_loads(self):
        pipeline, resolvers = ev.load_factory(ev.DEFAULT_FACTORY)(None)
        self.assertEqual(pipeline.first_stage, "intake")
        self.assertIn("problem_rewrite", resolvers)


class BudgetReportTests(ResearchTestCase):
    """1R.5: tokens per stage group against the B17.4 targets, and the audit disagreement rate."""

    def test_groups_targets_reserves_and_audits(self):
        snap = S.build("budget", {"guards": {"max_tokens": 2_400_000}}).model_dump(mode="json")
        inv_id = self.db.create_investigation("Synthetic.", profile="budget", settings_snapshot=snap, synthetic=True)
        for step, tokens in (("intake", 40_000), ("ground", 450_000), ("read", 100_000), ("fit", 50_000)):
            self.db.log_call({"investigation_id": inv_id, "step": step, "role": "r", "provider": "openai",
                              "model": "gpt-5.4-mini", "status": "ok", "cached": False, "attempt_kind": "first",
                              "input_tokens": tokens, "output_tokens": 0})
        with self.db.tx() as conn:
            rid = self.db.insert(conn, "paper_reads", {"investigation_id": inv_id, "round": 1, "status": "read"})
            for n, stages in enumerate((["verify", "audit"], ["verify", "audit", "adjudicate"], ["verify"])):
                cid = self.db.insert(conn, "evidence_claims", {"investigation_id": inv_id, "read_id": rid,
                                                               "claim": f"c{n}", "status": "active", "round": 1})
                for st in stages:
                    conn.execute("INSERT INTO claim_votes (claim_id, stage, model, verdict, created_at) "
                                 "VALUES (?, ?, 'm', 'supported', 'x')", (cid, st))
        report = ev.budget_report(self.db, self.db.investigation(inv_id))
        self.assertEqual(report["total"], 640_000)
        self.assertEqual(report["groups"], {"intake_safety": 40_000, "grounding": 450_000, "read": 100_000,
                                            "assess": 50_000})
        self.assertEqual(report["over"], ["grounding"])  # 450k > its 400k target
        self.assertEqual(report["protected_left"], 600_000 + 150_000)  # 650k − 50k assess, retry untouched
        self.assertEqual(report["audit"], {"audited": 2, "disagreements": 1})

    def test_compare_shows_token_changes_per_group(self):
        old = {"cases": [{"id": "a", "status": "complete", "budget": {"groups": {"read": 100}}}]}
        new = {"cases": [{"id": "a", "status": "complete", "budget": {"groups": {"read": 80, "screen": 5}}}]}
        self.assertEqual(ev.compare(old, new), ["a: tokens read 100 → 80", "a: tokens screen 0 → 5"])



class ResumeTests(ResearchTestCase):
    async def test_recover_after_a_hard_kill_requeues_the_running_task(self):
        # E2 hard kill (12-08): a killed run leaves its task `running`; `--resume-stage recover` does what the app's
        # worker does at startup (requeue it, count a restart) instead of reopening a stage.
        from app.research.db import ResearchDB
        killed = self.tmp / "killed"
        killed.mkdir()
        db = ResearchDB(killed / "research.sqlite3")
        db.init()
        iid = db.create_investigation("Synthetic problem.", profile="quality", synthetic=True, settings_snapshot={},
                                      title=CASE["id"])
        db.update_investigation(iid, status="active", stage="intake")
        with db.tx() as conn:
            db.queue_task(conn, iid, "intake", "intake:1")
            conn.execute("UPDATE research_tasks SET status = 'running', attempts = 1")
        build = factory()
        report = await ev.run([ev.EvalCase(**CASE)], mode="fake", factory=build, name="t", resume=killed,
                              resume_stage="recover", recordings_root=self.tmp / "rec", results_dir=self.tmp / "results")
        case = report["cases"][0]
        self.assertEqual((case["status"], case["outcome"]), ("complete", "findings"))
        self.assertEqual(db.query("SELECT status FROM research_tasks")[0]["status"], "running")  # the original stays

    def test_reopen_makes_the_one_investigation_active_at_the_stage(self):
        from eval import run as R
        iid = self.db.create_investigation("Synthetic case.", profile="budget", synthetic=True, settings_snapshot={})
        self.db.update_investigation(iid, status="complete", stage="synthesis", outcome="incomplete",
                                     stop_reason="x")
        self.assertEqual(R.reopen(self.db, "synthesis"), iid)
        inv = self.db.investigation(iid)
        self.assertEqual((inv["status"], inv["stage"], inv["outcome"], inv["stop_reason"]),
                         ("active", "synthesis", None, None))
        self.db.create_investigation("Synthetic case.", profile="budget", synthetic=True, settings_snapshot={})
        with self.assertRaises(ValueError):
            R.reopen(self.db, "synthesis")

    def test_reopen_at_synthesis_forgets_the_finished_report_only(self):
        from eval import run as R
        iid = self.db.create_investigation("Synthetic case.", profile="budget", synthetic=True, settings_snapshot={})
        with self.db.tx() as conn:
            self.db.queue_task(conn, iid, "read", "read:1")
            self.db.queue_task(conn, iid, "synthesis", "synthesis:r1")
            self.db.event(iid, "report_level", "synthesis:r1", stage="synthesis", conn=conn, data={"level": "full"})
            self.db.insert(conn, "reports", {"investigation_id": iid, "version": 1, "kind": "full", "status": "final"})
        R.reopen(self.db, "synthesis")
        self.assertEqual([r["step"] for r in self.db.query("SELECT step FROM research_tasks")], ["read"])
        self.assertEqual(self.db.query("SELECT id FROM reports"), [])
        self.assertEqual(self.db.query("SELECT id FROM events WHERE kind = 'report_level'"), [])

    def test_reopen_at_matrix_reruns_the_rating_and_everything_after_it(self):
        # 12-13: tasks dedupe by key, so a folder reopened at `matrix` kept its old `matrix:r1`, fits and report and
        # the new rating code (abstract-only downgrade) never ran. Earlier rounds and earlier stages stay.
        from eval import run as R
        iid = self.db.create_investigation("Synthetic case.", profile="budget", synthetic=True, settings_snapshot={})
        self.db.update_investigation(iid, round=1)
        with self.db.tx() as conn:
            for step, key in [("read", "read:1"), ("confirm", "confirm:r1"), ("matrix", "matrix:r1"),
                              ("fit", "fit:r1:gerd"), ("analysis", "analysis:r1:gerd"), ("gaps", "gaps:r1"),
                              ("synthesis", "synthesis:r1")]:
                self.db.queue_task(conn, iid, step, key)
            hid = self.db.insert(conn, "hypotheses", {"investigation_id": iid, "key": "gerd", "title": "GERD",
                                                      "status": "active"})
            for rnd in (0, 1):
                conn.execute("INSERT INTO feature_fit (investigation_id, round, feature_key, hypothesis_id, fit, "
                             "claim_ids, reason, copied) VALUES (?, ?, 'f1', ?, 'unknown', '[]', '', 0)",
                             (iid, rnd, hid))
                conn.execute("INSERT INTO hypothesis_analyses (investigation_id, hypothesis_id, round, data, copied) "
                             "VALUES (?, ?, ?, '{}', 0)", (iid, hid, rnd))
            self.db.insert(conn, "reports", {"investigation_id": iid, "version": 1, "kind": "full", "status": "final"})
        R.reopen(self.db, "matrix")
        self.assertEqual(sorted(r["step"] for r in self.db.query("SELECT step FROM research_tasks")),
                         ["confirm", "read"])
        self.assertEqual([r["round"] for r in self.db.query("SELECT round FROM feature_fit")], [0])
        self.assertEqual([r["round"] for r in self.db.query("SELECT round FROM hypothesis_analyses")], [0])
        self.assertEqual(self.db.query("SELECT id FROM reports"), [])
        self.assertEqual(self.db.investigation(iid)["stage"], "matrix")

    def test_reopen_applies_the_command_line_overlay_to_the_saved_settings(self):
        # The stages read guards and budgets from the saved snapshot, so `--set guards.max_tokens=…` must reach it.
        from eval import run as R
        iid = self.db.create_investigation("Synthetic case.", profile="budget", synthetic=True,
                                           settings_snapshot={"guards": {"max_tokens": 2400000, "reserve": 0}})
        R.reopen(self.db, "synthesis", {"guards": {"max_tokens": 1690000}})
        self.assertEqual(self.db.investigation(iid)["settings_snapshot"]["guards"],
                         {"max_tokens": 1690000, "reserve": 0})
