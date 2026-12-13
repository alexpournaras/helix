"""E3.3: run the claim wording check (`read.refine`) and the verifier on claims a person has already graded.

    .venv/Scripts/python -m eval.refine_check --set fresh [--name refine-1210] [--only-failed] [--profile budget]

Groups the set's claims by paper, rewords them as `verify:r{id}` does, verifies the result, and writes
eval/results/<name>.json and <name>.md: each claim's grade and note, the old and the new wording, the gaps the model
listed and the verdict. A person (or the agent, stated as such) then judges whether each graded problem is gone and
whether any faithful claim got worse. These claims guided the fix, so this is a check of the fix, never gate evidence.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from app.research.segment import Snapshot
from app.research.steps import refine as RF
from app.research.steps.verification import claim_text, verify_claims

from .review import OUT
from .traps import RESULTS, context


def without_limits(population: str | None) -> str | None:
    """The population as extraction gave it: the "(study limits: …)" note is added by refine's code, so the check
    starts without it and shows what the new `study_limits` give (12-13)."""
    if not population:
        return population
    out = re.sub(r"\s*\(?study limits: [^)]*\)?\s*$", "", population).strip()
    return out or None


def load(name: str) -> list[dict]:
    claims = json.loads((OUT / name / "claims.json").read_text("utf-8"))
    claims = claims if isinstance(claims, list) else claims["claims"]
    grades = json.loads((OUT / name / "grades.json").read_text("utf-8"))
    rows = []
    for c in claims:
        with closing(sqlite3.connect((Path(os.environ["TEMP"]) / c["folder"] / "research.sqlite3").as_uri() + "?mode=ro",
                                     uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            e = conn.execute("SELECT * FROM evidence_claims WHERE id = ?", (c["claim_id"],)).fetchone()
            rd = conn.execute("SELECT segments, profile FROM paper_reads WHERE id = ?", (e["read_id"],)).fetchone()
        g = grades.get(c["ref"]) or {}
        rows.append({"ref": c["ref"], "paper": f"{c['folder']}:{e['read_id']}", "title": c["title"],
                     "grade": g.get("grade"), "note": g.get("note") or "", "segments": json.loads(rd["segments"]),
                     "profile": json.loads(rd["profile"] or "{}"), "claim": e["claim"], "population": without_limits(e["population"]),
                     "sentence_ids": json.loads(e["sentence_ids"]), "quote": e["quote"],
                     "effect": json.loads(e["effect"]) if e["effect"] else None, "evidence_type": e["evidence_type"],
                     "extractor_model": e["extractor_model"], "extractor_family": "openai"})
    return rows


async def run(ctx, rows: list[dict], verify: bool = True) -> list[dict]:
    papers: dict[str, list[dict]] = {}
    for r in rows:
        papers.setdefault(r["paper"], []).append(r)

    async def one(group: list[dict]) -> list[dict]:
        snap, profile = Snapshot.from_dict(group[0]["segments"]), group[0]["profile"]
        results = await RF.refine_claims(ctx, group, snap, profile)
        new = [{**c, **(x["change"] or {})} for c, x in zip(group, results)]
        pairs = await verify_claims(ctx, new, snap, profile) if verify else [None] * len(new)
        return [{"ref": c["ref"], "title": c["title"], "grade": c["grade"], "note": c["note"], "reason": x["reason"],
                 "gaps": x["gaps"], "old": claim_text(c), "new": claim_text(n), "quote": n["quote"],
                 "verdict": p.verdict if p else None} for c, n, x, p in zip(group, new, results, pairs)]
    done = await asyncio.gather(*[one(g) for g in papers.values()])
    return sorted((r for g in done for r in g), key=lambda r: r["ref"])


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Reword and verify graded claims")
    ap.add_argument("--set", default="fresh")
    ap.add_argument("--name", default="refine-check")
    ap.add_argument("--profile", default="budget")
    ap.add_argument("--only-failed", action="store_true", help="only the claims not graded faithful")
    ap.add_argument("--refs", help="only these refs, comma-separated (cheaper re-checks)")
    ap.add_argument("--no-verify", action="store_true", help="only the rewording (cheaper while changing the prompt)")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    refs = set(args.refs.split(",")) if args.refs else None
    rows = [r for r in load(args.set) if (not args.only_failed or r["grade"] != "faithful")
            and (refs is None or r["ref"] in refs)]
    ctx = context(args.profile, args.name)
    out = asyncio.run(run(ctx, rows, not args.no_verify))
    with ctx.db.read() as conn:
        tokens = int(conn.execute("SELECT COALESCE(SUM(input_tokens), 0) + COALESCE(SUM(output_tokens), 0) FROM "
                                  "llm_calls WHERE cached = 0").fetchone()[0])
    (RESULTS / f"{args.name}.json").write_text(json.dumps({"version": RF.REFINE_VERSION, "tokens": tokens, "rows": out},
                                                          ensure_ascii=False, indent=1), "utf-8")
    md = [f"# {args.name}: {RF.REFINE_VERSION}, set {args.set}, {tokens} tokens\n"]
    for r in out:
        md.append(f"\n## {r['ref']} {r['grade']} → {r['reason']}, {r['verdict']}\n\n{r['note']}\n\n- old: {r['old']}\n"
                  f"- new: {r['new']}\n- gaps: {'; '.join(r['gaps']) or '-'}\n- quote: {r['quote']}\n")
    (RESULTS / f"{args.name}.md").write_text("".join(md), "utf-8")
    print(Counter((r["grade"], r["reason"], r["verdict"]) for r in out), f"{tokens} tokens")


if __name__ == "__main__":
    main()
