"""E3.3: a new blinded review set from kept folders, with the current claim wording check (`read.refine`) applied.

    .venv/Scripts/python -m eval.refine_set --set gate-1213-v5 --exclude gate-1213 <folder> <folder> ...

12-13: `read.refine.v5` was fixed on the graded set `gate-1213`, so those claims can't measure it. This draws other
active claims of the same runs (blind: random, round robin over the cases, before any rewording), runs the wording
check and the verifier on them by paper as `verify:r{id}` does, keeps the claims the verifier would keep (supported or
partial), and writes `claims.json` for `eval.review score` and `review.md` for grading. The extraction stays the
runs' own (`read.claims.v4`); only the wording check and the verifier are new.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from app.research.segment import Snapshot
from app.research.steps import grounding as G
from app.research.steps import refine as RF
from app.research.steps.verification import claim_text, verify_claims

from .refine_check import without_limits
from .review import OUT, case_of, draw, load_claims
from .traps import context

KEEP = ("supported", "partial")
HEADER = ["For each claim write one grade after `Grade:`: faithful, partial, unfaithful or unclear.",
          "`Note:` is optional (what is missing or wrong). Leave everything else as it is.", "",
          "- faithful: says what the paper says, with the same limits, certainty and population",
          "- partial: right in substance, but drops something (a hedge, a condition, the population) or a number is off",
          "- unfaithful: says something the paper doesn't say, or the opposite",
          "- unclear: you can't judge from the text shown", "", "---", ""]


def excluded(sets: list[str]) -> set[tuple[str, int]]:
    out = set()
    for name in sets:
        data = json.loads((OUT / name / "claims.json").read_text("utf-8"))
        out |= {(c["folder"], int(c["claim_id"])) for c in data["claims"]}
    return out


def full_row(folder: Path, claim_id: int) -> dict:
    with closing(sqlite3.connect(folder.joinpath("research.sqlite3").as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        e = conn.execute("SELECT * FROM evidence_claims WHERE id = ?", (claim_id,)).fetchone()
        rd = conn.execute("SELECT segments, profile FROM paper_reads WHERE id = ?", (e["read_id"],)).fetchone()
    return {"paper": f"{folder.name}:{e['read_id']}", "segments": json.loads(rd["segments"]),
            "profile": json.loads(rd["profile"] or "{}"), "claim": e["claim"],
            "population": without_limits(e["population"]), "sentence_ids": json.loads(e["sentence_ids"]),
            "quote": e["quote"], "effect": json.loads(e["effect"]) if e["effect"] else None,
            "evidence_type": e["evidence_type"], "extractor_model": e["extractor_model"], "extractor_family": "openai"}


async def refine_and_verify(ctx, drawn: list[dict], folders: dict[str, Path]) -> list[dict]:
    rows = [{**c, **full_row(folders[c["folder"]], int(c["claim_id"]))} for c in drawn]
    papers: dict[str, list[dict]] = {}
    for r in rows:
        papers.setdefault(r["paper"], []).append(r)

    async def one(group: list[dict]) -> list[dict]:
        snap, profile = Snapshot.from_dict(group[0]["segments"]), group[0]["profile"]
        results = await RF.refine_claims(ctx, group, snap, profile)
        new = [{**c, **(x["change"] or {})} for c, x in zip(group, results)]
        pairs = await verify_claims(ctx, new, snap, profile)
        return [{"ref": c["ref"], "case": c["case"], "folder": c["folder"], "claim_id": c["claim_id"],
                 "title": c["title"], "claim": claim_text(n), "quote": n["quote"] or "",
                 "paragraph": G._context(snap, n["sentence_ids"], limit=12000) if n["sentence_ids"] else "",
                 "verification": p.verdict, "evidence_type": c["evidence_type"], "refine": x["reason"]}
                for c, n, x, p in zip(group, new, results, pairs)]
    done = await asyncio.gather(*[one(g) for g in papers.values()])
    by_ref = {r["ref"]: r for g in done for r in g}
    return [by_ref[c["ref"]] for c in drawn]  # the drawn order


def sheet(name: str, claims: list[dict]) -> str:
    out = [f"# Blinded review: {name} ({len(claims)} claims)", "", *HEADER]
    for c in claims:
        out += [f"## {c['ref']}", "", f"**Paper:** {c['title']}", "", f"**Claim:** {c['claim']}", "",
                f"**Quote:** {c['quote']}", "", "**Paragraph:**", "", c["paragraph"], "", "Grade: ", "Note: ", "",
                "---", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="A new review set with the current wording check")
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--set", required=True)
    ap.add_argument("--exclude", action="append", default=[], help="review sets whose claims are left out")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--draw", type=int, default=72, help="claims drawn before the verifier drops some")
    ap.add_argument("--seed", type=int, default=1213)
    ap.add_argument("--profile", default="budget")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    out = OUT / args.set
    if (out / "grades.json").exists():
        raise SystemExit("grades.json exists: drawing again would change the claims")
    folders = {Path(f).name: Path(f) for f in args.folders}
    skip = excluded(args.exclude)
    pools = {case_of(f): [c for c in load_claims(f) if (c["folder"], int(c["claim_id"])) not in skip]
             for f in folders.values()}
    drawn = draw(pools, args.draw, args.seed)
    ctx = context(args.profile, args.set)
    done = asyncio.run(refine_and_verify(ctx, drawn, folders))
    kept = [c for c in done if c["verification"] in KEEP][:args.n]
    claims = [{**c, "ref": f"R{i:03d}"} for i, c in enumerate(kept, 1)]
    with ctx.db.read() as conn:
        tokens = int(conn.execute("SELECT COALESCE(SUM(input_tokens), 0) + COALESCE(SUM(output_tokens), 0) FROM "
                                  "llm_calls WHERE cached = 0").fetchone()[0])
    out.mkdir(parents=True, exist_ok=True)
    (out / "claims.json").write_text(json.dumps({"seed": args.seed, "folders": list(folders), "refine": RF.REFINE_VERSION,
                                                 "excluded_sets": args.exclude, "tokens": tokens, "claims": claims},
                                                ensure_ascii=False, indent=1), "utf-8")
    (out / "review.md").write_text(sheet(args.set, claims), "utf-8")
    print(f"{len(claims)} claims kept of {len(done)} drawn;", dict(Counter(c["case"] for c in claims)),
          dict(Counter((c["refine"], c["verification"]) for c in done)), f"{tokens} tokens")


if __name__ == "__main__":
    main()
