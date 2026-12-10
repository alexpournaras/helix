"""E3.3 blinded review of claims (PLAN E3.3): random active claims from kept eval folders, graded by a person who
sees the claim, its quote and the paragraph around it, but no verdicts.

    .venv/Scripts/python -m eval.review sample [--n 60] [--seed 1207] [FOLDER ...]   # draw the claims once
    .venv/Scripts/python -m eval.review serve [--port 8765]                          # the grading page (loopback)
    .venv/Scripts/python -m eval.review score                                        # rates against the M1 gate
    add --set NAME to any of them for a separate set under eval/results/review/NAME/ (e.g. the fresh v4 claims)

FOLDER: data folders kept by `eval/run.py --keep`; none → for each case, the newest complete folder with active
claims under %TEMP%. Claims are drawn in turn from each investigation (round robin) so every system is covered,
then shuffled. Everything is written under eval/results/review/ (git-ignored): `claims.json` (with the system's
verdicts, never sent to the page) and `grades.json` (saved after every grade).
M1 gate: ≥ 60 claims from ≥ 3 systems, faithful ≥ 92%, unfaithful ≤ 2% (`unclear` grades are left out of both).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "review"
GRADES = ("faithful", "partial", "unfaithful", "unclear")
MIN_CLAIMS, MIN_SYSTEMS, MIN_FAITHFUL, MAX_UNFAITHFUL = 60, 3, 0.92, 0.02
PUBLIC = ("ref", "title", "claim", "quote", "paragraph")  # what the page may see


# ---------- folders and claims ----------

def case_of(folder: Path) -> str:
    """`helix-eval-skin.hand-dermatitis-xghagcip` → `skin.hand-dermatitis`."""
    return re.sub(r"^helix-eval-", "", folder.name).rsplit("-", 1)[0]


def _open(folder: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{folder / 'research.sqlite3'}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def default_folders(root: Path | None = None) -> list[Path]:
    """Per case, the newest complete kept folder that has active claims."""
    root = root or Path(os.environ.get("TEMP") or os.environ.get("TMPDIR") or "/tmp")
    best: dict[str, tuple[float, Path]] = {}
    for d in root.glob("helix-eval-*"):
        if not (d / "research.sqlite3").exists():
            continue
        try:
            with closing(_open(d)) as conn:
                done = conn.execute("SELECT status FROM investigations").fetchone()
                n = conn.execute("SELECT COUNT(*) FROM evidence_claims WHERE status = 'active'").fetchone()[0]
        except sqlite3.Error:
            continue
        if not done or done[0] != "complete" or not n:
            continue
        t = d.stat().st_mtime
        if case_of(d) not in best or t > best[case_of(d)][0]:
            best[case_of(d)] = (t, d)
    return [p for _, p in sorted(best.values(), key=lambda x: x[1].name)]


def load_claims(folder: Path) -> list[dict]:
    """Active claims of one kept folder with what the reviewer sees and the system's verdict (hidden)."""
    from app.research.segment import Snapshot
    from app.research.steps import grounding as G
    from app.research.steps.verification import claim_text
    out = []
    with closing(_open(folder)) as conn:
        reads = {r["id"]: r for r in conn.execute(
            "SELECT r.id, r.segments, r.study_identity, c.title FROM paper_reads r "
            "LEFT JOIN candidates c ON c.id = r.candidate_id")}
        snaps: dict[int, Snapshot] = {}
        for c in conn.execute("SELECT * FROM evidence_claims WHERE status = 'active' ORDER BY id"):
            rd = reads.get(c["read_id"])
            if rd is None:
                continue
            if c["read_id"] not in snaps:
                snaps[c["read_id"]] = Snapshot.from_dict(json.loads(rd["segments"]))
            ids = json.loads(c["sentence_ids"] or "[]")
            title = rd["title"] or (json.loads(rd["study_identity"] or "{}") or {}).get("title") or ""
            row = {"claim": c["claim"], "effect": json.loads(c["effect"]) if c["effect"] else None,
                   "population": c["population"]}
            out.append({"case": case_of(folder), "folder": folder.name, "claim_id": c["id"], "title": title,
                        "claim": claim_text(row), "quote": c["quote"] or "",
                        "paragraph": G._context(snaps[c["read_id"]], ids, limit=12000) if ids else "",
                        "verification": c["verification"], "evidence_type": c["evidence_type"]})
    return out


def system_of(case: str) -> str:
    return case.split(".", 1)[0]


def draw(pools: dict[str, list[dict]], n: int, seed: int) -> list[dict]:
    """Round robin over the investigations (each pool shuffled), then shuffled; refs R001… in the final order."""
    rng = random.Random(seed)
    queues = {k: rng.sample(v, len(v)) for k, v in sorted(pools.items())}
    picked: list[dict] = []
    while len(picked) < n and any(queues.values()):
        for k in list(queues):
            if queues[k] and len(picked) < n:
                picked.append(queues[k].pop())
    rng.shuffle(picked)
    return [{"ref": f"R{i:03d}", **c} for i, c in enumerate(picked, 1)]


# ---------- grades and score ----------

def load_json(path: Path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def save_grade(grades: dict, ref: str, grade: str, note: str = "") -> dict:
    if grade not in GRADES:
        raise ValueError(f"grade must be one of {', '.join(GRADES)}")
    grades[ref] = {"grade": grade, "note": note[:500], "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return grades


def score(claims: list[dict], grades: dict) -> dict:
    graded = [c for c in claims if c["ref"] in grades]
    judged = [c for c in graded if grades[c["ref"]]["grade"] != "unclear"]
    count = {g: sum(1 for c in graded if grades[c["ref"]]["grade"] == g) for g in GRADES}
    n = len(judged)
    faithful = count["faithful"] / n if n else None
    unfaithful = count["unfaithful"] / n if n else None
    systems = sorted({system_of(c["case"]) for c in judged})
    by_verdict: dict[str, dict] = {}
    for c in judged:
        v = by_verdict.setdefault(c.get("verification") or "?", {g: 0 for g in GRADES[:3]})
        v[grades[c["ref"]]["grade"]] += 1
    return {"claims": len(claims), "graded": len(graded), "judged": n, **count, "faithful_rate": faithful,
            "unfaithful_rate": unfaithful, "systems": systems, "by_system_verdict": by_verdict,
            "unfaithful_refs": [c["ref"] for c in judged if grades[c["ref"]]["grade"] == "unfaithful"],
            "passed": n >= MIN_CLAIMS and len(systems) >= MIN_SYSTEMS and faithful is not None
            and faithful >= MIN_FAITHFUL and unfaithful <= MAX_UNFAITHFUL}


# ---------- page ----------

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Helix claim review</title>
<style>
 body{font:16px/1.55 system-ui,sans-serif;background:#111418;color:#e6e6e6;margin:0}
 main{max-width:860px;margin:0 auto;padding:28px 20px 80px}
 h1{font-size:18px;font-weight:600;margin:0 0 4px} .muted{color:#9aa3ad;font-size:14px}
 .bar{height:6px;background:#2a2f36;border-radius:3px;margin:14px 0 22px}.bar>div{height:100%;background:#4f9d8f;border-radius:3px}
 .label{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#9aa3ad;margin:20px 0 6px}
 .claim{font-size:19px;font-weight:600} .quote{border-left:3px solid #4f9d8f;padding:6px 12px;background:#181c21}
 .para{color:#c3c9cf;font-size:15px;background:#181c21;padding:10px 12px;border-radius:4px}
 .grades{display:flex;gap:10px;flex-wrap:wrap;margin-top:24px}
 button{font:inherit;padding:10px 16px;border-radius:6px;border:1px solid #3a4048;background:#1d2228;color:#e6e6e6;cursor:pointer}
 button.on{border-color:#4f9d8f;background:#21332f} button:hover{border-color:#6b7580}
 textarea{width:100%;box-sizing:border-box;margin-top:14px;background:#181c21;color:#e6e6e6;border:1px solid #3a4048;border-radius:6px;padding:8px;font:inherit;font-size:14px}
 nav{display:flex;justify-content:space-between;margin-top:18px} dl{font-size:14px;color:#9aa3ad} dt{font-weight:600;color:#c3c9cf}
</style></head><body><main>
<h1>Claim review (blinded)</h1>
<div class="muted">Is the claim a faithful reading of the quoted text? Judge only the text shown. Keys: 1 faithful · 2 partly · 3 unfaithful · 4 can't tell · ← →</div>
<div class="bar"><div id="bar"></div></div>
<div class="muted" id="pos"></div>
<div class="label">Paper</div><div class="muted" id="title"></div>
<div class="label">Claim</div><div class="claim" id="claim"></div>
<div class="label">Quoted text</div><div class="quote" id="quote"></div>
<div class="label">Paragraph around it</div><div class="para" id="para"></div>
<div class="grades" id="grades"></div>
<textarea id="note" rows="2" placeholder="Note (optional): what is wrong or missing"></textarea>
<nav><button id="prev">← Previous</button><button id="next">Next ungraded →</button></nav>
<details style="margin-top:28px"><summary class="muted">What the grades mean</summary><dl>
<dt>Faithful</dt><dd>The text states the claim, with the same direction, population and strength.</dd>
<dt>Partly</dt><dd>The text supports part of it, or something weaker (broader population, causal wording, a missing condition).</dd>
<dt>Unfaithful</dt><dd>The text does not state it, states something else, or the opposite.</dd>
<dt>Can't tell</dt><dd>The shown text is not enough to judge (left out of the rates).</dd></dl></details>
</main><script>
const LABEL={faithful:"1 Faithful",partial:"2 Partly",unfaithful:"3 Unfaithful",unclear:"4 Can't tell"};
let claims=[],grades={},i=0;
const $=id=>document.getElementById(id);
async function load(){const r=await (await fetch("/api/claims")).json();claims=r.claims;grades=r.grades;
 i=Math.max(0,claims.findIndex(c=>!grades[c.ref]));if(i<0)i=0;show();}
function show(){const c=claims[i];if(!c)return;const done=claims.filter(c=>grades[c.ref]).length;
 $("bar").style.width=(100*done/claims.length)+"%";$("pos").textContent=`${c.ref} · ${i+1} of ${claims.length} · graded ${done}`;
 $("title").textContent=c.title||"(untitled)";$("claim").textContent=c.claim;$("quote").textContent=c.quote;$("para").textContent=c.paragraph||"(none)";
 const g=grades[c.ref];$("note").value=g?g.note||"":"";$("grades").innerHTML="";
 for(const k of Object.keys(LABEL)){const b=document.createElement("button");b.textContent=LABEL[k];if(g&&g.grade===k)b.className="on";b.onclick=()=>grade(k);$("grades").appendChild(b);}}
async function grade(k){const c=claims[i];const r=await fetch("/api/grade",{method:"POST",headers:{"Content-Type":"application/json"},
 body:JSON.stringify({ref:c.ref,grade:k,note:$("note").value})});if(!r.ok){alert("not saved");return;}
 grades[c.ref]={grade:k,note:$("note").value};nextUngraded();}
function nextUngraded(){const j=claims.findIndex((c,n)=>n>i&&!grades[c.ref]);i=j>=0?j:Math.min(i+1,claims.length-1);show();}
$("prev").onclick=()=>{i=Math.max(0,i-1);show();};$("next").onclick=nextUngraded;
document.addEventListener("keydown",e=>{if(e.target.tagName==="TEXTAREA")return;
 const k={"1":"faithful","2":"partial","3":"unfaithful","4":"unclear"}[e.key];if(k)grade(k);
 if(e.key==="ArrowLeft")$("prev").click();if(e.key==="ArrowRight"){i=Math.min(claims.length-1,i+1);show();}});
load();
</script></body></html>"""


def public(claims: list[dict]) -> list[dict]:
    return [{k: c[k] for k in PUBLIC} for c in claims]


def make_handler(out: Path):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path == "/":
                return self._send(200, PAGE.encode("utf-8"), "text/html")
            if self.path == "/api/claims":
                claims = load_json(out / "claims.json", {"claims": []})["claims"]
                body = {"claims": public(claims), "grades": load_json(out / "grades.json", {})}
                return self._send(200, json.dumps(body, ensure_ascii=False).encode("utf-8"))
            self._send(404, b"{}")

        def do_POST(self):  # noqa: N802
            if self.path != "/api/grade":
                return self._send(404, b"{}")
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                refs = {c["ref"] for c in load_json(out / "claims.json", {"claims": []})["claims"]}
                if data.get("ref") not in refs:
                    raise ValueError("unknown claim")
                grades = save_grade(load_json(out / "grades.json", {}), data["ref"], data.get("grade", ""),
                                    data.get("note") or "")
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                return self._send(400, json.dumps({"error": str(e)}).encode("utf-8"))
            (out / "grades.json").write_text(json.dumps(grades, ensure_ascii=False, indent=1), "utf-8")
            self._send(200, b"{}")

        def log_message(self, *args) -> None:  # no claim text in logs
            pass
    return Handler


# ---------- CLI ----------

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="E3.3 blinded claim review")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--set", default="", help="a named review set under eval/results/review/<set>/ (12-08: the "
                                                   "fresh v4 claims are graded apart from the first set)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", parents=[common])
    s.add_argument("folders", nargs="*")
    s.add_argument("--n", type=int, default=MIN_CLAIMS)
    s.add_argument("--seed", type=int, default=1207)
    s.add_argument("--force", action="store_true", help="draw again even if grades exist")
    v = sub.add_parser("serve", parents=[common])
    v.add_argument("--port", type=int, default=8765)
    sub.add_parser("score", parents=[common])
    args = ap.parse_args(argv)
    out = OUT / args.set if args.set else OUT
    out.mkdir(parents=True, exist_ok=True)
    if args.cmd == "sample":
        if (out / "grades.json").exists() and not args.force:
            raise SystemExit("grades.json exists: drawing again would change the claims (use --force)")
        folders = [Path(f) for f in args.folders] or default_folders()
        pools = {case_of(f): load_claims(f) for f in folders}
        claims = draw(pools, args.n, args.seed)
        (out / "claims.json").write_text(json.dumps({"seed": args.seed, "folders": [f.name for f in folders],
                                                     "claims": claims}, ensure_ascii=False, indent=1), "utf-8")
        per = {k: sum(1 for c in claims if c["case"] == k) for k in pools}
        print(f"{len(claims)} claims from {len(pools)} investigations: {per}")
    elif args.cmd == "serve":
        server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(out))
        print(f"review page: http://127.0.0.1:{args.port}/  (Ctrl+C to stop)")
        server.serve_forever()
    else:
        claims = load_json(out / "claims.json", {"claims": []})["claims"]
        print(json.dumps(score(claims, load_json(out / "grades.json", {})), indent=1))


if __name__ == "__main__":
    main()
