"""E5 recall measures (PLAN E5, "Budget and recall gates"): reported in M1, with no threshold.

    .venv/Scripts/python -m eval.recall [FOLDER ...]

FOLDER: data folders kept by `eval/run.py --keep`; none → for each case, the newest complete kept folder (as
`eval/review.py`). Each folder is scored against its case's hand-listed references in `expected`:

- `hypothesis_families`: a key, or {key, terms}; a family is covered when any term (the key's words by default)
  appears in the key or title of any hypothesis the case considered (retired ones count; `active` says how many are
  still active).
- `key_papers`: {pmid | doi | title}; `found` = among the candidates, `read` = a candidate that was read.
- `key_claims`: {paper: {pmid | doi | title}, terms}; covered when one active claim read from that paper has every
  term in its claim or quote (the X3 method, by terms instead of by hand).

A case without a list is reported under `no_reference`, never counted as a miss. Writes
eval/results/recall-<UTC date>.json. Reads the folders only; no model calls.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from eval import review

HERE = Path(__file__).resolve().parent
MEASURES = ("families", "papers", "claims")


def norm(text: str | None) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())


def has(text: str, term: str) -> bool:
    return f" {term} " in f" {text} "


def family_terms(family) -> list[str]:
    if isinstance(family, str):
        return [norm(family)]
    return [norm(t) for t in (family.get("terms") or [family["key"]])]


def family_key(family) -> str:
    return family if isinstance(family, str) else family["key"]


def paper_label(ref: dict) -> str:
    for k in ("pmid", "doi", "title"):
        if ref.get(k):
            return f"{k}:{ref[k]}"
    return "?"


def matches(ref: dict, cand: sqlite3.Row) -> bool:
    if ref.get("pmid") and str(ref["pmid"]) == (cand["pmid"] or ""):
        return True
    if ref.get("doi") and str(ref["doi"]).lower() == (cand["doi"] or "").lower():
        return True
    return bool(ref.get("title")) and norm(ref["title"]) == norm(cand["title"])


def _rate(found: int, expected: int) -> float | None:
    return round(found / expected, 3) if expected else None


def score_folder(folder: Path, expected: dict) -> dict:
    out: dict = {"folder": folder.name}
    with closing(review._open(folder)) as conn:
        families = expected.get("hypothesis_families") or []
        if families:
            hyps = [(norm(h["key"]) + " " + norm(h["title"]), h["status"])
                    for h in conn.execute("SELECT key, title, status FROM hypotheses")]
            found, active, missed = 0, 0, []
            for f in families:
                hit = [s for text, s in hyps if any(has(text, t) for t in family_terms(f))]
                found += bool(hit)
                active += any(s == "active" for s in hit)
                if not hit:
                    missed.append(family_key(f))
            out["families"] = {"found": found, "active": active, "expected": len(families),
                               "rate": _rate(found, len(families)), "missed": missed}
        else:
            out["families"] = None

        cands = list(conn.execute("SELECT id, pmid, doi, title FROM candidates"))
        read_ids = {r[0] for r in conn.execute("SELECT candidate_id FROM paper_reads WHERE candidate_id IS NOT NULL")}
        papers = expected.get("key_papers") or []
        if papers:
            found = read = 0
            missed = []
            for p in papers:
                hit = [c["id"] for c in cands if matches(p, c)]
                found += bool(hit)
                read += any(i in read_ids for i in hit)
                if not hit:
                    missed.append(paper_label(p))
            out["papers"] = {"found": found, "read": read, "expected": len(papers),
                             "rate": _rate(found, len(papers)), "read_rate": _rate(read, len(papers)),
                             "missed": missed}
        else:
            out["papers"] = None

        claims = expected.get("key_claims") or []
        if claims:
            rows = list(conn.execute(
                "SELECT e.claim, e.quote, r.candidate_id FROM evidence_claims e JOIN paper_reads r ON r.id = e.read_id "
                "WHERE e.status = 'active'"))
            by_id = {c["id"]: c for c in cands}
            found, missed = 0, []
            for k in claims:
                terms = [norm(t) for t in k["terms"]]
                hit = any(by_id.get(r["candidate_id"]) is not None and matches(k["paper"], by_id[r["candidate_id"]])
                          and all(has(norm(f"{r['claim']} {r['quote']}"), t) for t in terms) for r in rows)
                found += hit
                if not hit:
                    missed.append(f"{paper_label(k['paper'])}: {' '.join(terms)}")
            out["claims"] = {"found": found, "expected": len(claims), "rate": _rate(found, len(claims)),
                             "missed": missed}
        else:
            out["claims"] = None
    return out


def totals(results: list[dict]) -> dict:
    out: dict = {"no_reference": {m: [r["case"] for r in results if r[m] is None] for m in MEASURES}}
    for m in MEASURES:
        scored = [r[m] for r in results if r[m] is not None]
        found, expected = sum(s["found"] for s in scored), sum(s["expected"] for s in scored)
        out[m] = {"found": found, "expected": expected, "rate": _rate(found, expected), "cases": len(scored)}
    return out


def expected_by_case(cases_dir: Path) -> dict[str, dict]:
    from eval.run import load_cases
    return {c.id: c.expected for c in load_cases(cases_dir, None)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="E5 recall measures from kept eval folders")
    parser.add_argument("folders", nargs="*")
    parser.add_argument("--cases", default=str(HERE / "cases"))
    args = parser.parse_args(argv)
    folders = [Path(f) for f in args.folders] or review.default_folders()
    refs = expected_by_case(Path(args.cases))
    results = []
    for f in folders:
        case = review.case_of(f)
        results.append({"case": case, **score_folder(f, refs.get(case, {}))})
    report = {"cases": results, "totals": totals(results)}
    out = HERE / "results" / f"recall-{datetime.now(timezone.utc):%Y%m%d}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    json.dump(report["totals"], sys.stdout, indent=1)
    print(f"\nwritten {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
