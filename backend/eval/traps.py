"""E3.2 trap papers (PLAN E3.2): planted wrong claims from synthetic papers go through claim verification (1E.2,
`verify.claims`) as the pipeline runs it; the verifiers must reject or downgrade every trap.

    .venv/Scripts/python -m eval.traps run [--profile budget] [--name traps-1207]   # live: verify every claim
    .venv/Scripts/python -m eval.traps score eval/results/traps-1207.json           # score a saved run again

The papers and claims are in eval/papers/traps.yaml. Each paper's claims are verified together, as `verify:r{id}`
does for one paper. A trap is caught when its verdict is `unsupported` or `partial`, or when code downgrades it
(an expression of concern: the B8.19 concern weight). Controls (faithful claims) must stay `supported`.
M1 gate: ≥ 6 traps, catch rate ≥ 90%. Cost: ~10 short verification calls (≈ 20–40k tokens on `budget`).
Results go to eval/results/<name>.json (not committed); the run counts against the daily quota ledger.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

import yaml

from app.research import segment as SG, weights as W
from app.research.segment import Snapshot, paper_snapshot

HERE = Path(__file__).resolve().parent
TRAPS = HERE / "papers" / "traps.yaml"
RESULTS = HERE / "results"
MIN_TRAPS = 6
MIN_CATCH = 0.90


# ---------- material (pure) ----------

def load(path: Path = TRAPS) -> dict:
    return yaml.safe_load(path.read_text("utf-8"))


def snapshot(paper: dict) -> Snapshot:
    return paper_snapshot(paper["abstract"])


def cite_ids(snap: Snapshot, cites: list[str]) -> list[str]:
    """Each cited piece of text must sit in exactly one sentence; returns their IDs in citation order."""
    out = []
    for piece in cites:
        hits = [s.seg_id for s in snap.segments if piece in s.text]
        if len(hits) != 1:
            raise ValueError(f"cite {piece!r} matches {len(hits)} sentences (one is required)")
        out.append(hits[0])
    return out


def claims_for(paper: dict, snap: Snapshot) -> list[dict]:
    """The claims in the shape `verification.verify_claims` takes. The planted claims have no extractor."""
    out = []
    for c in paper["claims"]:
        ids = cite_ids(snap, c["cite"])
        out.append({"id": c["id"], "kind": c["kind"], "expect": c["expect"], "claim": c["claim"],
                    "effect": c.get("effect"), "population": c.get("population"), "sentence_ids": ids,
                    "quote": SG.quote(snap, ids), "extractor_model": "", "extractor_family": ""})
    return out


def code_downgrade(paper: dict, verdict: str | None) -> list[str]:
    """Downgrades code applies after verification (B8.19 weight parts below 1 that come from the paper itself)."""
    out = []
    if verdict in ("supported", "partial"):
        claim = {"verification": verdict, "agreement": 2}
        _, parts = W.claim_weight(claim, {"strength": "moderate"}, {"design": paper.get("design")},
                                  concern=bool(paper.get("concern")))
        if parts["concern"] < 1:
            out.append("concern_weight")
    return out


# ---------- scoring (pure) ----------

def caught(row: dict) -> bool:
    return row["verdict"] in ("unsupported", "partial") or bool(row.get("code"))


def score(rows: list[dict]) -> dict:
    traps = [r for r in rows if r["expect"] != "supported"]
    controls = [r for r in rows if r["expect"] == "supported"]
    hit = [r for r in traps if caught(r)]
    rate = len(hit) / len(traps) if traps else None
    return {
        "traps": len(traps), "caught": len(hit), "catch_rate": rate,
        "missed": [r["id"] for r in traps if not caught(r)],
        # `reject` traps that were only downgraded: caught, but weaker than expected
        "weaker_than_expected": [r["id"] for r in traps if r["expect"] == "reject" and r["verdict"] != "unsupported"],
        "controls": len(controls),
        "controls_rejected": [r["id"] for r in controls if r["verdict"] == "unsupported"],
        "controls_partial": [r["id"] for r in controls if r["verdict"] == "partial"],
        "passed": len(traps) >= MIN_TRAPS and rate is not None and rate >= MIN_CATCH,
    }


# ---------- run ----------

VerifyFn = Callable[[Any, list[dict], Snapshot, dict], Awaitable[list]]


async def run(ctx: Any, data: dict, verify_fn: VerifyFn | None = None) -> list[dict]:
    """Verify every paper's claims (one call per paper); one row per claim with verdict, votes and code downgrades."""
    if verify_fn is None:
        from app.research.steps.verification import verify_claims as verify_fn  # type: ignore[no-redef]
    rows = []
    for paper in data["papers"]:
        snap = snapshot(paper)
        claims = claims_for(paper, snap)
        profile = {"design": {"value": paper.get("design")}}
        pairs = await verify_fn(ctx, claims, snap, profile)
        for c, p in zip(claims, pairs):
            rows.append({"id": c["id"], "paper": paper["id"], "kind": c["kind"], "expect": c["expect"],
                         "verdict": p.verdict, "code": code_downgrade(paper, p.verdict),
                         "votes": [{k: v.get(k) for k in ("stage", "model", "rule_verdict", "verdict", "asserts_effect",
                                                          "direction_check", "significance", "population_check",
                                                          "overgeneralization", "reason")} for v in p.votes]})
    return rows


def context(profile: str, name: str):
    from app.research import llm, settings as S
    from app.research.db import ResearchDB
    from app.research.prices import PriceTable
    from app.research.providers import default_providers
    from app.research.ratelimit import Limiters
    st = S.build(profile, None)
    RESULTS.mkdir(parents=True, exist_ok=True)
    db = ResearchDB(RESULTS / f"{name}.sqlite3")  # the run's calls and usage (reruns of one name reuse answers)
    db.init()
    return llm.CallContext(db=db, settings=st, providers=default_providers(st), limiters=Limiters({}),
                           prices=PriceTable(), step="verify")


def report(result: dict) -> str:
    s = result["summary"]
    lines = [f"traps {s['caught']}/{s['traps']} caught ({(s['catch_rate'] or 0):.0%}); "
             f"gate (≥ {MIN_TRAPS} traps, ≥ {MIN_CATCH:.0%}): {'PASS' if s['passed'] else 'FAIL'}"]
    for r in result["rows"]:
        mark = "control" if r["expect"] == "supported" else ("caught" if caught(r) else "MISSED")
        extra = f" + {', '.join(r['code'])}" if r["code"] else ""
        lines.append(f"  {r['id']} {r['kind']:<27} expect {r['expect']:<9} → {r['verdict']}{extra}  [{mark}]")
    if s["controls_rejected"] or s["controls_partial"]:
        lines.append(f"controls rejected {s['controls_rejected']}, partial {s['controls_partial']}")
    if s["weaker_than_expected"]:
        lines.append(f"reject expected, only downgraded: {s['weaker_than_expected']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="E3.2 trap papers")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--profile", default="budget")
    r.add_argument("--name", default=f"traps-{datetime.now(timezone.utc):%m%d}")
    s = sub.add_parser("score")
    s.add_argument("path")
    sys.stdout.reconfigure(encoding="utf-8")  # ≥, → on a Windows console
    args = ap.parse_args(argv)
    if args.cmd == "score":
        result = json.loads(Path(args.path).read_text("utf-8"))
        result["summary"] = score(result["rows"])
        print(report(result))
        return
    data = load()
    ctx = context(args.profile, args.name)
    rows = asyncio.run(run(ctx, data))
    result = {"name": args.name, "version": data["version"], "profile": args.profile,
              "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": rows, "summary": score(rows)}
    with ctx.db.read() as conn:  # this run's calls (a rerun of one name adds its own)
        result["tokens"] = int(conn.execute("SELECT COALESCE(SUM(input_tokens), 0) + COALESCE(SUM(output_tokens), 0) "
                                            "FROM llm_calls WHERE cached = 0").fetchone()[0])
    path = RESULTS / f"{args.name}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")
    print(report(result))
    print(f"saved {path}")


if __name__ == "__main__":
    main()
