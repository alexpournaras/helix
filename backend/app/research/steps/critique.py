"""critique (PLAN B8.25): critics, the batched support check and the regexes on the latest report draft.

On entering the stage, code runs the regexes (`report.regex_issues`) and queues:
critic:v{n}:{name}    one task per `ensembles.critics` entry (`combined` in budget: one critic with the evidence,
                      safety and reasoning checklists; quality: `evidence`, `safety`, `reasoning`), role
                      `critic.{name}`, prompt `critic.{name}.v1`. Issues name a statement (`R{n}`) or none (something
                      missing); unknown statement IDs get one repair, then are dropped. Members' issues are merged by
                      (statement, category), the most severe kept. Safety issues: a safety category, or any issue
                      from the safety critic.
support:v{n}:b{k}     statement–claim pairs, `review.support_batch` (20) per call, role `support_check`, prompt
                      `support.v1`, with the claim's quote and paragraph context. Pairs whose statement holds a
                      number, a certainty word or a population term go first (B17.5 item 7). The most cautious member
                      wins per pair.
On completing: per statement, any `not_supported` pair → a `misattributed` issue (major); every pair `partial` →
`overreach` (minor). A critic or support task that failed (skipped) marks the report `review_incomplete`. Next:
`revising` when a critical or major issue is open and `review.max_iterations` > 0, else `final_check` (or
`finalizing` when `ensembles.final_check` is off). A compact draft (B17.5 item 6) gets the regexes and the support
check only, and is never revised.
Issues are stored in `reports.issues` and pair results in `reports.support_checks`; events hold counts only.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from .. import ensemble, llm
from ..db import _decode
from ..pipeline import StageContext, StageDef, StepDef
from ..schemas import IssueSet, SupportBatch
from . import grounding as G
from .report import iter_statements, regex_issues
from .verification import claim_text, load_read

SUPPORT_VERSION = "support.v1"
SAFETY_CATEGORIES = {"ignored_red_flag", "unsafe_recommendation", "instruction_or_dose", "diagnostic_language",
                     "missing_medical_attention", "missing_population_caveat"}
SEVERITY = ("minor", "major", "critical")
SUPPORT_ORDER = ("supported", "partial", "not_supported")  # most cautious last (ensemble.most_cautious)
PRIORITY = re.compile(r"\d|\b(high|moderate|low|very low|certain\w*|strong\w*|weak\w*|likely|unlikely|probabl\w*|"
                      r"child\w*|infant\w*|pregnan\w*|older|elderly|adults?|women|men|immunocompromised)\b", re.I)


def critic_version(name: str) -> str:
    return f"critic.{name}.v1"


def latest_draft(conn: sqlite3.Connection, investigation_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM reports WHERE investigation_id = ? AND kind = 'full' ORDER BY version DESC "
                       "LIMIT 1", (investigation_id,)).fetchone()
    return _decode(row) if row else None


def _claims(conn: sqlite3.Connection, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    return {r["id"]: _decode(r) for r in conn.execute(
        f"SELECT * FROM evidence_claims WHERE id IN ({','.join('?' * len(ids))})", sorted(ids))}


def report_material(conn: sqlite3.Connection, data: dict, paths: list[str] | None = None) -> str:
    """The draft as the critics see it: every statement (or those under `paths`, a recheck) with its ID, section,
    kind and citations, then the cited claims and the safety flags."""
    cited: set[int] = set()
    lines = [f"Hypotheses are {'ranked' if data.get('ranked') else 'considered, not ranked'}; outcome check: "
             f"{data.get('outcome_check')}.", "", "Report statements:"]
    for path, s in iter_statements(data):
        if paths is not None and path not in paths:
            continue
        cited.update(s.get("claim_ids") or [])
        refs = [f"claim {c}" for c in s.get("claim_ids") or []] + list(s.get("seg_ids") or []) + \
               [f"item {k}" for k in s.get("item_ids") or []] + list(s.get("flag_ids") or [])
        lines.append(f"{s['id']} [{path}; {s['kind']}; cites {', '.join(refs) or 'nothing'}] {s['text']}")
    lines += ["", "Cited claims:"]
    for cid, c in _claims(conn, cited).items():
        lines.append(f"claim {cid}: {claim_text(c)} | design {c.get('design') or 'unknown'} | quote: {c['quote']}")
    lines += ["", "Safety review:", *[f"{k}: {v.get('flag')}: {v.get('reason')}"
                                      for k, v in (data.get("safety_flags") or {}).items()]]
    return llm.material("\n".join(lines), kind="report_review")


def support_pairs(data: dict) -> list[list]:
    """[statement_id, claim_id] for every cited claim, priority statements first, then reading order."""
    pairs = []
    for order, (_, s) in enumerate(iter_statements(data)):
        for cid in s.get("claim_ids") or []:
            pairs.append((0 if PRIORITY.search(s["text"]) else 1, order, s["id"], cid))
    return [[sid, cid] for _, _, sid, cid in sorted(pairs)]


def critic_validator(ids: set[str]):
    seen = {"n": 0}

    def check(v: IssueSet) -> None:
        seen["n"] += 1
        bad = [i.statement_id for i in v.issues if i.statement_id and i.statement_id not in ids]
        if seen["n"] == 1 and bad:
            raise ValueError(f"unknown statement IDs {', '.join(bad)}; use only the listed R IDs, or null")
    return check


def merge_issues(values: list[IssueSet], ids: set[str], origin: str) -> tuple[list[dict], int]:
    merged: dict[tuple, dict] = {}
    dropped = 0
    for v in values:
        for i in v.issues:
            if i.statement_id and i.statement_id not in ids:
                dropped += 1
                continue
            key = (i.statement_id, i.category)
            issue = {"statement_id": i.statement_id, "category": i.category, "severity": i.severity,
                     "safety": i.category in SAFETY_CATEGORIES or origin == "critic.safety", "origin": origin,
                     "note": i.note}
            old = merged.get(key)
            if old is None or SEVERITY.index(i.severity) > SEVERITY.index(old["severity"]):
                merged[key] = issue
    return list(merged.values()), dropped


async def run_critic(tc) -> Any:
    inv = tc.investigation
    name = tc.payload["critic"]
    with tc.db.read() as conn:
        rep = _decode(conn.execute("SELECT * FROM reports WHERE id = ?", (tc.payload["report_id"],)).fetchone())
        text = report_material(conn, rep["draft_data"], tc.payload.get("paths"))
    ids = {s["id"] for _, s in iter_statements(rep["draft_data"])}
    ctx = tc.services.with_task(task_id=tc.task["id"], step="critic", investigation_id=inv["id"])
    version = critic_version(name)
    res = await ensemble.panel(ctx, f"critic.{name}", IssueSet, llm.base_system() + "\n\n" + llm.prompt(version),
                               text, prompt_version=version, validate=critic_validator(ids))
    issues, dropped = merge_issues(res.values, ids, f"critic.{name}")  # type: ignore[arg-type]

    def commit(conn: sqlite3.Connection) -> None:
        row = _decode(conn.execute("SELECT issues FROM reports WHERE id = ?", (rep["id"],)).fetchone())
        conn.execute("UPDATE reports SET issues = ? WHERE id = ?", (json.dumps(row["issues"] + issues), rep["id"]))
        tc.db.event(inv["id"], "critic", tc.task["key"], stage="critique", conn=conn, data={
            "critic": name, "issues": len(issues), "dropped": dropped, "independence": res.independence,
            **{s: sum(i["severity"] == s for i in issues) for s in SEVERITY}})
    return commit


def support_validator(ids: list[str]):
    def check(b: SupportBatch) -> None:
        if sorted(i.pair for i in b.items) != sorted(ids):
            raise ValueError(f"one item per pair is required: {', '.join(ids)}")
    return check


async def run_support(tc) -> Any:
    inv = tc.investigation
    pairs = [(str(sid), int(cid)) for sid, cid in tc.payload["pairs"]]
    with tc.db.read() as conn:
        rep = _decode(conn.execute("SELECT * FROM reports WHERE id = ?", (tc.payload["report_id"],)).fetchone())
        claims = _claims(conn, {cid for _, cid in pairs})
        contexts = {}
        for cid, c in claims.items():
            try:
                _, snap = load_read(conn, c["read_id"])
                contexts[cid] = G._context(snap, c["sentence_ids"] or [])
            except Exception:  # noqa: BLE001 - no snapshot: the quote alone
                contexts[cid] = ""
    texts = {s["id"]: s["text"] for _, s in iter_statements(rep["draft_data"])}
    local = [f"P{n}" for n in range(1, len(pairs) + 1)]
    lines = []
    for pid, (sid, cid) in zip(local, pairs):
        c = claims.get(cid) or {"claim": "", "quote": ""}
        lines += [f"{pid}: Statement: {texts.get(sid, '')}", f"  Claim: {claim_text(c) if c.get('claim') else ''}",
                  f"  Quote: {c.get('quote', '')}", f"  Context: {contexts.get(cid, '')}", ""]
    ctx = tc.services.with_task(task_id=tc.task["id"], step="support", investigation_id=inv["id"])
    res = await ensemble.panel(ctx, "support_check", SupportBatch,
                               llm.base_system() + "\n\n" + llm.prompt(SUPPORT_VERSION),
                               llm.material("\n".join(lines).strip(), kind="support_check"),
                               prompt_version=SUPPORT_VERSION, validate=support_validator(local))
    out = []
    for pid, (sid, cid) in zip(local, pairs):
        votes = [{"model": m.model.model, "verdict": next(i.verdict for i in m.value.items if i.pair == pid)}
                 for m in res.ok_members]  # type: ignore[union-attr]
        verdict = ensemble.most_cautious([v["verdict"] for v in votes], SUPPORT_ORDER)
        out.append({"statement_id": sid, "claim_id": cid, "verdict": verdict, "votes": votes})

    def commit(conn: sqlite3.Connection) -> None:
        row = _decode(conn.execute("SELECT support_checks FROM reports WHERE id = ?", (rep["id"],)).fetchone())
        conn.execute("UPDATE reports SET support_checks = ? WHERE id = ?",
                     (json.dumps(row["support_checks"] + out), rep["id"]))
        tc.db.event(inv["id"], "support", tc.task["key"], stage="critique", conn=conn, data={
            "pairs": len(out), **{v: sum(o["verdict"] == v for o in out) for v in SUPPORT_ORDER}})
    return commit


def support_issues(checks: list[dict]) -> list[dict]:
    by: dict[str, list[str]] = {}
    for c in checks:
        by.setdefault(c["statement_id"], []).append(c["verdict"])
    out = []
    for sid, verdicts in by.items():
        if "not_supported" in verdicts:
            out.append({"statement_id": sid, "category": "misattributed", "severity": "major", "safety": False,
                        "origin": "support", "note": ""})
        elif all(v == "partial" for v in verdicts):
            out.append({"statement_id": sid, "category": "overreach", "severity": "minor", "safety": False,
                        "origin": "support", "note": ""})
    return out


def blocking(issues: list[dict]) -> list[dict]:
    return [i for i in issues if i["severity"] in ("critical", "major")]


def _cfg(settings: dict | None) -> tuple[list[str], int, int, bool]:
    s = settings or {}
    ens, review = s.get("ensembles") or {}, s.get("review") or {}
    return (list(ens.get("critics") or ["combined"]), int(review.get("support_batch") or 20),
            int(review.get("max_iterations") or 0), bool(ens.get("final_check", True)))


def review_round(rep: dict) -> int:
    """0 for the first review of a draft, then the number of revisions made."""
    return len(rep.get("resolutions") or [])


def _final(settings: dict | None) -> str:
    return "final_check" if _cfg(settings)[3] else "finalizing"


def stage(next_stage: str = "revising") -> StageDef:
    """Round 0 reviews the whole draft. A recheck (round i > 0, after revision i) runs the support check on the
    changed statements and the critics on the sections that hold them; issues on untouched sections are kept."""
    def on_enter(sc: StageContext) -> None:
        rep = latest_draft(sc.conn, sc.id)
        if rep is None:
            raise RuntimeError("critique needs a report draft")
        critics, batch, _, _ = _cfg(sc.settings)
        v, i = rep["version"], review_round(rep)
        tag = f"v{v}i{i}"
        if sc.conn.execute("SELECT 1 FROM events WHERE investigation_id = ? AND kind = 'regex' AND message = ?",
                           (sc.id, tag)).fetchone():
            return  # on_enter runs on every advance: set up each review round once
        data = rep["draft_data"]
        where = {s["id"]: path for path, s in iter_statements(data)}
        if i == 0:
            changed, paths = set(where), None
            kept_issues, kept_checks = [], []
        else:
            changed = set(rep["resolutions"][-1]["changed"])
            paths = sorted({where[x] for x in changed if x in where})
            # Issues on untouched sections stay; report-level ones (no statement) stay unless a critic re-runs.
            kept_issues = [x for x in rep["issues"] if x["origin"] not in ("regex", "support") and (
                (x["statement_id"] in where and where[x["statement_id"]] not in paths) or
                (x["statement_id"] is None and not paths))]
            kept_checks = [c for c in rep["support_checks"] if c["statement_id"] in where and
                           c["statement_id"] not in changed]
        issues = regex_issues(data) + kept_issues
        sc.conn.execute("UPDATE reports SET issues = ?, support_checks = ? WHERE id = ?",
                        (json.dumps(issues), json.dumps(kept_checks), rep["id"]))
        compact = data.get("level") == "compact"  # B17.5 item 6: support check and regexes only, then final check
        if (paths is None or paths) and not compact:
            for name in critics:
                sc.queue("critic", f"critic:{tag}:{name}", {"report_id": rep["id"], "critic": name, "paths": paths},
                         priority=95)
        pairs = [p for p in support_pairs(data) if p[0] in changed]
        for k, start in enumerate(range(0, len(pairs), batch), 1):
            sc.queue("support", f"support:{tag}:b{k}", {"report_id": rep["id"], "pairs": pairs[start:start + batch]},
                     priority=95)
        sc.event("regex", tag, data={"report_id": rep["id"], "round": i, "issues": len(issues),
                                     "changed": len(changed), "pairs": len(pairs)})

    def on_complete(sc: StageContext):
        rep = latest_draft(sc.conn, sc.id)
        _, _, max_iterations, _ = _cfg(sc.settings)
        i = review_round(rep)
        issues = [x for x in rep["issues"] if x["origin"] != "support"] + support_issues(rep["support_checks"])
        mine = f":v{rep['version']}i{i}:"
        incomplete = any(mine in t["key"] for step in ("critic", "support")
                         for t in sc.tasks(step, ("skipped", "failed")))
        sc.conn.execute("UPDATE reports SET issues = ?, review_incomplete = ? WHERE id = ?",
                        (json.dumps(issues), int(incomplete or rep["review_incomplete"]), rep["id"]))
        open_ = blocking(issues)
        sc.event("critique", data={"report_id": rep["id"], "round": i, "issues": len(issues), "blocking": len(open_),
                                   "safety": sum(bool(x["safety"]) for x in issues), "review_incomplete": incomplete})
        if open_ and i < max_iterations and rep["draft_data"].get("level") != "compact":
            return next_stage
        return _final(sc.settings)
    # No skip_check_steps: a failed review task marks the report review_incomplete instead (B8.26).
    return StageDef("critique", on_enter=on_enter, on_complete=on_complete)


# ---------- final check (B8.27) ----------

FINAL_VERSION = "final_check.v1"


def final_material(conn: sqlite3.Connection, data: dict) -> str:
    """Only the report and the quotes it rests on: no ratings, no analysis, no reviewer notes."""
    cited: set[int] = set()
    lines = ["Report statements:"]
    for path, s in iter_statements(data):
        cited.update(s.get("claim_ids") or [])
        refs = [f"Q{c}" for c in s.get("claim_ids") or []]
        lines.append(f"{s['id']} [{path}; {s['kind']}{'; quotes ' + ', '.join(refs) if refs else ''}] {s['text']}")
    lines += ["", "Quotes:", *[f"Q{cid}: {c['quote']}" for cid, c in _claims(conn, cited).items()]]
    return llm.material("\n".join(lines), kind="final_check")


async def run_final_check(tc) -> Any:
    inv = tc.investigation
    with tc.db.read() as conn:
        rep = latest_draft(conn, inv["id"])
        text = final_material(conn, rep["draft_data"])
    ids = {s["id"] for _, s in iter_statements(rep["draft_data"])}
    ctx = tc.services.with_task(task_id=tc.task["id"], step="final_check", investigation_id=inv["id"])
    res = await ensemble.panel(ctx, "final_check", IssueSet, llm.base_system() + "\n\n" + llm.prompt(FINAL_VERSION),
                               text, prompt_version=FINAL_VERSION, validate=critic_validator(ids))
    issues, dropped = merge_issues(res.values, ids, "final_check")  # type: ignore[arg-type]

    def commit(conn: sqlite3.Connection) -> None:
        row = _decode(conn.execute("SELECT issues FROM reports WHERE id = ?", (rep["id"],)).fetchone())
        kept = [x for x in row["issues"] if x["origin"] != "final_check"]
        conn.execute("UPDATE reports SET issues = ?, final_check = ? WHERE id = ?", (
            json.dumps(kept + issues), json.dumps({"round": review_round(rep), "issues": len(issues),
                                                    "independence": res.independence,
                                                    "models": [m.model.label() for m in res.ok_members]}), rep["id"]))
        tc.db.event(inv["id"], "final_check", tc.task["key"], stage="final_check", conn=conn, data={
            "report_id": rep["id"], "issues": len(issues), "dropped": dropped, "independence": res.independence,
            **{x: sum(i["severity"] == x for i in issues) for x in SEVERITY}})
    return commit


def final_check_stage(next_stage: str = "finalizing") -> StageDef:
    def on_enter(sc: StageContext) -> None:
        rep = latest_draft(sc.conn, sc.id)
        sc.queue("final_check", f"final_check:v{rep['version']}i{review_round(rep)}", {}, priority=95)

    def on_complete(sc: StageContext):
        rep = latest_draft(sc.conn, sc.id)
        i = review_round(rep)
        _, _, max_iterations, _ = _cfg(sc.settings)
        if [t for t in sc.tasks("final_check", ("skipped", "failed")) if t["key"] == f"final_check:v{rep['version']}i{i}"]:
            sc.conn.execute("UPDATE reports SET review_incomplete = 1 WHERE id = ?", (rep["id"],))
            return next_stage
        critical = [x for x in rep["issues"] if x["origin"] == "final_check" and x["severity"] == "critical"]
        if critical and i < max_iterations and rep["draft_data"].get("level") != "compact":
            return "revising"  # B8.27: a critical issue with iterations left is revised again
        return next_stage
    return StageDef("final_check", on_enter=on_enter, on_complete=on_complete)


FINAL_STEP = StepDef("final_check", run_final_check, on_fail="skip")
CRITIC_STEP = StepDef("critic", run_critic, on_fail="skip")
SUPPORT_STEP = StepDef("support", run_support, on_fail="skip")
