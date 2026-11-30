"""X1 (PLAN 1A.0): structured output with the real step schemas, live, on the model Helix uses today.

PLAN names the `quality` models (astra/sol, Claude); M1 runs on OpenAI only (`budget`, gpt-5.4-mini at each role's
effort), so this run covers that model. The Claude models come later (progress.md "Later").

Five step schemas, 10 runs each, each run a real step input rebuilt from data folders kept by `eval.run --keep`
(synthetic cases only), model-answer cache off so every run is a provider call:
- IntakeResult (holds the CaseBrief): intake on the 10 eval cases' problem texts (role `intake`).
- ClaimSet: claim extraction on 10 packs of the kept tinnitus case's papers (role `read.claims`, `read.claims.v2`).
- ClaimVoteBatch (the verify batch): 10 batches of up to 10 of those claims (role `verify`).
- KnowledgeExtraction: guideline extraction on 10 packs of grounding sources (role `grounding.extract`).
- Report: synthesis on the kept tinnitus case, 5 full and 5 compact (role `synthesis`).
Schema validity only: step validators are off, so a repair or failure is a schema or truncation problem.

Run from backend/ (live calls go through the quota ledger; ask first):
    .venv/Scripts/python -m eval.spikes.x1_structured --tinnitus <folder> --grounding <folder> [<folder> ...] \
        [--only Report] [--runs 10]
Results (counts, latency and tokens; no text) go to eval/spikes/results/x1_structured.json.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import statistics
import tempfile
import time
from pathlib import Path

import yaml

from app.research import llm, transport
from app.research.db import ResearchDB, _decode
from app.research.packing import pack_snapshot
from app.research.schemas import ClaimSet, ClaimVoteBatch, IntakeResult, KnowledgeExtraction, Report
from app.research.segment import Snapshot, user_segments
from app.research.steps import grounding as G, intake as I, read as RD, report as RP, safety, verification as VF
from app.research.steps.screen import case_summary
from eval.run import _context

RESULTS = Path(__file__).parent / "results" / "x1_structured.json"
CASES = Path(__file__).parents[1] / "cases"


class NoCache:
    """Every run is a provider call (X1 measures the model, not the answer cache)."""

    def cache_get(self, key):
        return None

    def cache_put(self, key, text):
        return None


def copy_db(folder: Path) -> ResearchDB:
    tmp = Path(tempfile.mkdtemp(prefix="helix-x1-"))
    shutil.copy(folder / "research.sqlite3", tmp / "research.sqlite3")
    db = ResearchDB(tmp / "research.sqlite3")
    db.init()
    return db


def intake_jobs(n: int) -> list[tuple[str, str, str]]:
    texts = [yaml.safe_load(p.read_text(encoding="utf-8"))["problem_text"] for p in sorted(CASES.rglob("*.yaml"))
             if not p.name.startswith("_")][:n]
    system = llm.base_system() + "\n\n" + llm.prompt(I.GENERATE_VERSION)
    return [(system, llm.material(I.segment_lines(user_segments(t)), kind="problem"), I.GENERATE_VERSION)
            for t in texts]


def paper_jobs(db: ResearchDB, settings: dict, n: int) -> tuple[list, list]:
    """(claims jobs, verify jobs) from the kept case's research reads."""
    cfg = RD._cfg(settings)
    claims_jobs, verify_jobs = [], []
    with db.read() as conn:
        inv = _decode(conn.execute("SELECT * FROM investigations").fetchone())
        hyps = [_decode(r) for r in conn.execute("SELECT id, key, title, description FROM hypotheses WHERE "
                                                 "status = 'active' ORDER BY id")]
        brief = safety.current_brief(conn, inv["id"])[1]
        summary = case_summary(brief, inv)
        reads = [_decode(r) for r in conn.execute(
            "SELECT r.id, r.segments, s.design FROM paper_reads r LEFT JOIN screenings s ON s.candidate_id = "
            "r.candidate_id WHERE r.purpose IN ('research','both') AND r.status = 'read' ORDER BY r.id")]
        for r in reads:
            snap = Snapshot.from_dict(r["segments"])
            packs = pack_snapshot(snap, int(cfg["max_pack_tokens"]), cfg.get("max_packs_per_paper"),
                                  priority=bool(cfg.get("pack_priority"))).packs
            for p in packs:
                if len(claims_jobs) < n:
                    claims_jobs.append((RD._system(RD.CLAIMS_VERSION),
                                        RD.claims_material(summary, hyps, r["design"] or "other", p.text,
                                                           int(cfg["max_claims_per_pack"]), "paper_part"),
                                        RD.CLAIMS_VERSION))
            claims = [_decode(c) for c in conn.execute("SELECT * FROM evidence_claims WHERE read_id = ? AND status = "
                                                       "'active' ORDER BY id LIMIT 10", (r["id"],))]
            if claims and len(verify_jobs) < n:
                pairs = [VF.V.Pair(f"C{i}", VF.claim_text(c), c["quote"], G._context(snap, c["sentence_ids"]),
                                   c.get("extractor_model") or "", "", triggers=[], seed=c["claim"])
                         for i, c in enumerate(claims, 1)]
                verify_jobs.append((llm.base_system() + "\n\n" + llm.prompt(VF.VERIFY_VERSION),
                                    VF.render(pairs, True), VF.VERIFY_VERSION))
    return claims_jobs, verify_jobs


def grounding_jobs(folders: list[Path], settings: dict, n: int) -> list:
    cfg = G._cfg(settings)
    system = llm.base_system() + "\n\n" + llm.prompt(G.EXTRACT_VERSION)
    jobs = []
    for folder in folders:
        db = ResearchDB(folder / "research.sqlite3")
        with db.read() as conn:
            inv = _decode(conn.execute("SELECT * FROM investigations").fetchone())
            complaint = (inv.get("complaints") or [{}])[0]
            for r in conn.execute("SELECT segments FROM paper_reads WHERE purpose = 'grounding' AND segments IS NOT "
                                  "NULL ORDER BY id"):
                snap = Snapshot.from_dict(_decode(r)["segments"])
                for p in pack_snapshot(snap, int(cfg["pack_tokens"]), cfg.get("max_packs_per_source")).packs:
                    if len(jobs) < n:
                        jobs.append((system, G.extraction_material(complaint, "general", p), G.EXTRACT_VERSION))
    return jobs


def report_jobs(db: ResearchDB, settings: dict, n: int) -> list:
    with db.read() as conn:
        inv = _decode(conn.execute("SELECT * FROM investigations").fetchone())
        full = RP.gather(conn, inv, settings, level="full")
        compact = RP.gather(conn, inv, settings, level="compact")
    system = llm.base_system() + "\n\n" + llm.prompt(RP.SYNTHESIS_VERSION)
    half = n // 2
    return ([(system, full.text, RP.SYNTHESIS_VERSION)] * (n - half) +
            [(system, compact.text, RP.SYNTHESIS_VERSION)] * half)


SPECS = {  # name → (schema, role, step label)
    "IntakeResult": (IntakeResult, "intake", "x1.intake"),
    "ClaimSet": (ClaimSet, "read.claims", "x1.claims"),
    "ClaimVoteBatch": (ClaimVoteBatch, "verify", "x1.verify"),
    "KnowledgeExtraction": (KnowledgeExtraction, "grounding.extract", "x1.extract"),
    "Report": (Report, "synthesis", "x1.synthesis"),
}


async def run_schema(db: ResearchDB, ctx, name: str, jobs: list, parallel: int) -> dict:
    schema, role, step = SPECS[name]
    sem = asyncio.Semaphore(parallel)
    outcomes = []

    async def one(i, job):
        system, user, version = job
        async with sem:
            t0 = time.monotonic()
            c = ctx.with_task(task_id=None, step=step, investigation_id=None)
            first_id = (db.one("SELECT COALESCE(MAX(id), 0) AS m FROM llm_calls") or {"m": 0})["m"]
            try:
                await llm.complete_json_meta(c, role, schema, system, user, prompt_version=f"x1:{version}")
                ok, err = True, None
            except Exception as exc:  # noqa: BLE001 - recorded
                ok, err = False, f"{exc.__class__.__name__}: {str(exc)[:200]}"
            calls = db.query("SELECT attempt_kind, status, input_tokens, output_tokens, latency_ms FROM llm_calls "
                             "WHERE id > ? AND step = ?", (first_id, step))
            outcomes.append({"run": i, "ok": ok, "error": err, "seconds": round(time.monotonic() - t0, 1),
                             "attempts": [c["attempt_kind"] + ":" + c["status"] for c in calls],
                             "tokens": sum((c["input_tokens"] or 0) + (c["output_tokens"] or 0) for c in calls),
                             "output_tokens": sum(c["output_tokens"] or 0 for c in calls)})
    await asyncio.gather(*[one(i, j) for i, j in enumerate(jobs, 1)])
    outcomes.sort(key=lambda o: o["run"])
    first_ok = sum(1 for o in outcomes if o["ok"] and o["attempts"] == ["first:ok"])
    effort = ctx.settings.roles[role].members[0]
    return {"schema": name, "role": role, "model": effort.model, "effort": effort.effort, "runs": len(outcomes),
            "valid": sum(o["ok"] for o in outcomes), "valid_first_try": first_ok,
            "repairs": sum(a.startswith("repair") for o in outcomes for a in o["attempts"]),
            "truncations": sum(a.endswith("truncated") for o in outcomes for a in o["attempts"]),
            "tokens": sum(o["tokens"] for o in outcomes),
            "median_seconds": statistics.median([o["seconds"] for o in outcomes]) if outcomes else None,
            "max_output_tokens": max([o["output_tokens"] for o in outcomes] or [0]),
            "errors": [o["error"] for o in outcomes if o["error"]]}


async def main(args) -> list[dict]:
    db = copy_db(Path(args.tinnitus))
    ctx = _context(db, "live", "budget")
    ctx.cache = NoCache()
    settings = ctx.settings.model_dump(mode="json")
    claims_jobs, verify_jobs = paper_jobs(db, settings, args.runs)
    jobs = {"IntakeResult": intake_jobs(args.runs), "ClaimSet": claims_jobs, "ClaimVoteBatch": verify_jobs,
            "KnowledgeExtraction": grounding_jobs([Path(g) for g in args.grounding], settings, args.runs),
            "Report": report_jobs(db, settings, args.runs)}
    names = [args.only] if args.only else list(SPECS)
    out = []
    with transport.use_transport(transport.RecordTransport(Path(db.path).parent / "recordings")):
        for name in names:
            # One call at a time: each run's tally is the calls logged since it started (run 1 on 11-30 ran 4 in
            # parallel and counted its neighbours' calls; its results file was recounted per call from the database).
            res = await run_schema(db, ctx, name, jobs[name], 1)
            print(json.dumps(res), flush=True)
            out.append(res)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tinnitus", required=True)
    ap.add_argument("--grounding", nargs="+", required=True)
    ap.add_argument("--only", choices=list(SPECS))
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--dry", action="store_true", help="build the inputs and print their sizes; no calls")
    a = ap.parse_args()
    if a.dry:
        db = copy_db(Path(a.tinnitus))
        s = _context(db, "fake", "budget").settings.model_dump(mode="json")
        cj, vj = paper_jobs(db, s, a.runs)
        sizes = {"IntakeResult": intake_jobs(a.runs), "ClaimSet": cj, "ClaimVoteBatch": vj,
                 "KnowledgeExtraction": grounding_jobs([Path(g) for g in a.grounding], s, a.runs),
                 "Report": report_jobs(db, s, a.runs)}
        print({k: [len(u) // 4 for _, u, _ in v] for k, v in sizes.items()})
    else:
        results = asyncio.run(main(a))
        RESULTS.parent.mkdir(parents=True, exist_ok=True)
        RESULTS.write_text(json.dumps(results, indent=2), encoding="utf-8")
