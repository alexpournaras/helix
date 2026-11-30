"""X10: support.v2 (one verdict per statement, all its claims together) against the support.v1 verdicts stored on a
kept report draft (1F live check: ~84% of multi-claim statements came out `partial` under v1, and every
`not_supported` was one weak extra citation on a statement its other claims backed).

Run from backend/ on a data folder kept by `eval.run --keep` that holds a report draft with v1 support checks:
    .venv/Scripts/python -m eval.spikes.x10_support <data folder> [--mode fake|live]
The folder is copied; the original is not touched. Only the support step runs (role `support_check`, budget
profile), through the quota ledger in live mode. Prints counts only and writes them to
eval/spikes/results/x10_support.json (no report text).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from app.research import transport
from app.research.db import ResearchDB, _decode
from app.research.runner import TaskContext
from app.research.steps import critique as C
from app.research.steps.report import iter_statements
from eval.run import _context

RESULTS = Path(__file__).parent / "results" / "x10_support.json"


def fake_answer(request):
    import re
    ids = re.findall(r"^(S\d+) \(cites", request.user, re.M)
    return {"items": [{"statement": i, "verdict": "supported", "unrelated": [], "note": ""} for i in ids]}


async def main(folder: Path, mode: str) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="helix-x10-"))
    shutil.copytree(folder, tmp, dirs_exist_ok=True)
    db = ResearchDB(tmp / "research.sqlite3")
    db.init()
    ctx = _context(db, "fake" if mode == "fake" else "live", "budget")
    if mode == "fake":
        from app.research.providers import FakeProvider
        ctx.providers["openai"] = FakeProvider("openai", fake_answer)
    inv = db.query("SELECT * FROM investigations")[0]
    inv["settings_snapshot"] = ctx.settings.model_dump(mode="json")
    with db.read() as conn:
        rep = C.latest_draft(conn, inv["id"])
    old_checks = rep["support_checks"]
    old = C.by_statement(old_checks)
    with db.tx() as conn:
        conn.execute("UPDATE reports SET support_checks = '[]' WHERE id = ?", (rep["id"],))
    first_call = (db.one("SELECT COALESCE(MAX(id), 0) AS m FROM llm_calls") or {"m": 0})["m"]
    units = C.support_units(rep["draft_data"])
    batches = C.support_batches(units, int((ctx.settings.review or {}).get("support_batch") or 20))
    rec = transport.RecordTransport(tmp / "recordings") if mode == "live" else transport.BlockedTransport()
    with transport.use_transport(rec):
        for k, part in enumerate(batches, 1):
            task = {"id": None, "key": f"x10:b{k}", "payload": {"report_id": rep["id"], "statements": part}}
            commit = await C.run_support(TaskContext(db, task, inv, ctx))
            with db.tx() as conn:
                commit(conn)
    new_checks = _decode(db.one("SELECT support_checks FROM reports WHERE id = ?", (rep["id"],)))["support_checks"]
    new = C.by_statement(new_checks)
    paths = {s["id"]: p.split(".")[-1] for p, s in iter_statements(rep["draft_data"])}
    n_claims = {s["id"]: len(s.get("claim_ids") or []) for _, s in iter_statements(rep["draft_data"])}
    calls = db.query("SELECT input_tokens, output_tokens, cached, status FROM llm_calls WHERE id > ? AND step = "
                     "'support'", (first_call,))
    out = {
        "mode": mode, "statements": len(units), "pairs": sum(len(u[1]) for u in units), "calls": len(calls),
        "tokens": sum((c["input_tokens"] or 0) + (c["output_tokens"] or 0) for c in calls if not c["cached"]),
        "v1": dict(Counter(old[s] for s, _ in units if s in old)),
        "v2": dict(Counter(new.values())),
        "transitions": dict(Counter(f"{old.get(s, '-')} -> {new.get(s, '-')}" for s, _ in units)),
        "v2_by_claims": {str(k): dict(Counter(new[s] for s, _ in units if min(n_claims[s], 4) == k))
                         for k in (1, 2, 3, 4)},
        "v2_by_section": {sec: dict(Counter(new[s] for s, _ in units if paths[s] == sec))
                          for sec in sorted(set(paths[s] for s, _ in units))},
        "unrelated_citations": sum(bool(c.get("unrelated")) for c in new_checks),
        "issues_v1": dict(Counter(i["category"] for i in C.support_issues(old_checks))),
        "issues_v2": dict(Counter(i["category"] for i in C.support_issues(new_checks))),
        "not_supported_v2": sorted(s for s, v in new.items() if v == "not_supported"),
        "data_copy": str(tmp),
    }
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--mode", choices=("fake", "live"), default="fake")
    args = ap.parse_args()
    result = asyncio.run(main(Path(args.folder), args.mode))
    print(json.dumps(result, indent=2))
    if args.mode == "live":
        RESULTS.parent.mkdir(parents=True, exist_ok=True)
        RESULTS.write_text(json.dumps(result, indent=2), encoding="utf-8")
