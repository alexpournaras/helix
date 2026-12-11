"""critique (PLAN B8.25): critics, the batched support check and the regexes on the latest report draft.

On entering the stage, code runs the regexes (`report.regex_issues`) and queues:
critic:v{n}:{name}    one task per `ensembles.critics` entry (`combined` in budget: one critic with the evidence,
                      safety and reasoning checklists; quality: `evidence`, `safety`, `reasoning`), role
                      `critic.{name}`, prompt `critic.{name}.v2`. Issues name a statement (`R{n}`) or none (something
                      missing); unknown statement IDs get one repair, then are dropped. Members' issues are merged by
                      (statement, category), the most severe kept. Safety issues: a safety category, or any issue
                      from the safety critic. A recheck shows the whole report with the changed sections' statements
                      marked `under review`; its issues on other statements are out of scope (dropped, counted).
support:v{n}:b{k}     statements with their cited claims, a new batch once one cites `review.support_batch` (20)
                      claims, role `support_check`, prompt `support.v2`: one verdict per statement on all its claims
                      together, plus the cited claims unrelated to it. Each claim's quote and paragraph context is
                      given once per call. Statements with a number, a certainty word or a population term go first
                      (B17.5 item 7). The most cautious member wins per statement; a claim is unrelated only if every
                      member says so. Stored per statement–claim pair (`verdict` = the statement's, `unrelated`).
On completing: unrelated citations are removed from statements that keep another claim (the text is unchanged, so
the statement keeps its ID); then per statement `not_supported` → a `misattributed` issue (major), `partial` →
`overreach` (minor). (support.v1 judged each pair alone, so a statement combining several claims was almost
always `partial`, and one weak extra citation made it `not_supported`: 1F live check.) A critic or support task that failed (skipped) marks the report `review_incomplete`. Next:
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
from .safety import person_text, segments
from .verification import claim_text, load_read

SUPPORT_VERSION = "support.v2"
# combined v3 and final_check v4 (12-11): "not found in the searched sources" needs no citation (18 of 21 major
# issues on the skin report were this false alarm).
CRITIC_VERSIONS = {"combined": "v3"}
SAFETY_CATEGORIES = {"ignored_red_flag", "unsafe_recommendation", "instruction_or_dose", "diagnostic_language",
                     "missing_medical_attention", "missing_population_caveat"}
SEVERITY = ("minor", "major", "critical")
SUPPORT_ORDER = ("supported", "partial", "not_supported")  # most cautious last (ensemble.most_cautious)
PRIORITY = re.compile(r"\d|\b(high|moderate|low|very low|certain\w*|strong\w*|weak\w*|likely|unlikely|probabl\w*|"
                      r"child\w*|infant\w*|pregnan\w*|older|elderly|adults?|women|men|immunocompromised)\b", re.I)


def critic_version(name: str) -> str:
    return f"critic.{name}.{CRITIC_VERSIONS.get(name, 'v2')}"


def latest_draft(conn: sqlite3.Connection, investigation_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM reports WHERE investigation_id = ? AND kind = 'full' ORDER BY version DESC "
                       "LIMIT 1", (investigation_id,)).fetchone()
    return _decode(row) if row else None


def _claims(conn: sqlite3.Connection, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    return {r["id"]: _decode(r) for r in conn.execute(
        f"SELECT * FROM evidence_claims WHERE id IN ({','.join('?' * len(ids))})", sorted(ids))}


def _items(conn: sqlite3.Connection, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    return {r["id"]: _decode(r) for r in conn.execute(
        f"SELECT * FROM knowledge_items WHERE id IN ({','.join('?' * len(ids))})", sorted(ids))}


RECHECK_NOTE = ("Recheck: a revision changed the sections whose statements are marked `under review`; the others were "
                "reviewed before. Raise statement issues only on statements under review. Judge anything missing "
                "(statement_id null) against the whole report.")


def report_material(conn: sqlite3.Connection, data: dict, paths: list[str] | None = None,
                    investigation_id: int | None = None) -> str:
    """The draft as the critics see it: every statement with its ID, section, kind and citations (on a recheck the
    statements under `paths` marked `under review`), then the cited claims, the cited knowledge items, the safety
    flags and the person's own words that statements cite. (critic.*.v1 saw only the sections under `paths` on a
    recheck, so "missing" issues were judged on a fragment: 12-04 live, a `missing_medical_attention` raised with
    the medical_attention section out of view withheld investigation 2's report. v1 also listed cited segments by
    ID only.)"""
    cited: set[int] = set()
    items: set[int] = set()
    segs: set[str] = set()
    lines = [f"Hypotheses are {'ranked' if data.get('ranked') else 'considered, not ranked'}; outcome check: "
             f"{data.get('outcome_check')}.", ""]
    if paths is not None:
        lines += [RECHECK_NOTE, ""]
    lines.append("Report statements:")
    for path, s in iter_statements(data):
        cited.update(s.get("claim_ids") or [])
        items.update(s.get("item_ids") or [])
        segs.update(s.get("seg_ids") or [])
        refs = [f"claim {c}" for c in s.get("claim_ids") or []] + list(s.get("seg_ids") or []) + \
               [f"item {k}" for k in s.get("item_ids") or []] + list(s.get("flag_ids") or [])
        mark = "; under review" if paths is not None and path in paths else ""
        lines.append(f"{s['id']} [{path}; {s['kind']}; cites {', '.join(refs) or 'nothing'}{mark}] {s['text']}")
    lines += ["", "Cited claims:"]
    for cid, c in _claims(conn, cited).items():
        lines.append(f"claim {cid}: {claim_text(c)} | design {c.get('design') or 'unknown'} | quote: {c['quote']}")
    lines += ["", "Cited knowledge items:", *[f"item {k}: [{it['origin']}, {it['trust']}, {it['kind']}] {it['text']}"
                                               for k, it in _items(conn, items).items()]]
    lines += ["", "Safety review:", *[f"{k}: {v.get('flag')}: {v.get('reason')}"
                                      for k, v in (data.get("safety_flags") or {}).items()]]
    if investigation_id is not None and segs:
        lines += ["", "The person's own words:", *[f"{x['seg_id']}: {person_text(x)}"
                                                    for x in segments(conn, investigation_id) if x["seg_id"] in segs]]
    return llm.material("\n".join(lines), kind="report_review")


def support_units(data: dict) -> list[list]:
    """[statement_id, [claim_id, ...]] for every statement that cites claims, priority statements first, then
    reading order."""
    units = []
    for order, (_, s) in enumerate(iter_statements(data)):
        if s.get("claim_ids"):
            units.append((0 if PRIORITY.search(s["text"]) else 1, order, s["id"], list(s["claim_ids"])))
    return [[sid, cids] for _, _, sid, cids in sorted(units)]


def support_batches(units: list[list], size: int) -> list[list[list]]:
    """Statements in order; a new batch starts once the current one cites `size` claims (never split a statement)."""
    out: list[list[list]] = []
    n = size
    for u in units:
        if n >= size:
            out.append([])
            n = 0
        out[-1].append(u)
        n += len(u[1])
    return out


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
        paths = tc.payload.get("paths")
        text = report_material(conn, rep["draft_data"], paths, inv["id"])
    ids = {s["id"] for _, s in iter_statements(rep["draft_data"])}
    ctx = tc.services.with_task(task_id=tc.task["id"], step="critic", investigation_id=inv["id"])
    version = critic_version(name)
    res = await ensemble.panel(ctx, f"critic.{name}", IssueSet, llm.prompt(version),
                               text, prompt_version=version, validate=critic_validator(ids))
    issues, dropped = merge_issues(res.values, ids, f"critic.{name}")  # type: ignore[arg-type]
    out_of_scope = 0
    if paths is not None:  # a recheck judges the changed statements; the others keep their earlier review
        review = {s["id"] for path, s in iter_statements(rep["draft_data"]) if path in paths}
        kept = [i for i in issues if i["statement_id"] is None or i["statement_id"] in review]
        out_of_scope, issues = len(issues) - len(kept), kept

    def commit(conn: sqlite3.Connection) -> None:
        row = _decode(conn.execute("SELECT issues FROM reports WHERE id = ?", (rep["id"],)).fetchone())
        conn.execute("UPDATE reports SET issues = ? WHERE id = ?", (json.dumps(row["issues"] + issues), rep["id"]))
        tc.db.event(inv["id"], "critic", tc.task["key"], stage="critique", conn=conn, data={
            "critic": name, "issues": len(issues), "dropped": dropped, "out_of_scope": out_of_scope,
            "independence": res.independence,
            **{s: sum(i["severity"] == s for i in issues) for s in SEVERITY}})
    return commit


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().casefold()


def support_validator(cited: dict[str, list[str]], texts: dict[str, str] | None = None):
    """Exactly one item per statement label. An item that copies a statement's text instead of its label is
    mapped back to the label (1F live check: gpt-5.4-mini did this on the first call and after the repair)."""
    def check(b: SupportBatch) -> None:
        by_text: dict[str, list[str]] = {}
        for ref, t in (texts or {}).items():  # the same text can stand in two sections: labels in order
            by_text.setdefault(_norm(t), []).append(ref)
        taken = {i.statement for i in b.items if i.statement in cited}
        for i in b.items:
            if i.statement not in cited:
                free = [r for r in by_text.get(_norm(i.statement), []) if r not in taken]
                if free:
                    i.statement = free[0]
                    taken.add(free[0])
        if sorted(i.statement for i in b.items) != sorted(cited):
            raise ValueError(f"one item per statement is required: {', '.join(cited)}")
        bad = [f"{i.statement}: {q}" for i in b.items for q in i.unrelated if q not in cited.get(i.statement, [])]
        if bad:
            raise ValueError(f"`unrelated` may list only the statement's own cited claims ({'; '.join(bad)})")
    return check


async def run_support(tc) -> Any:
    inv = tc.investigation
    units = [(str(sid), [int(c) for c in cids]) for sid, cids in tc.payload["statements"]]
    with tc.db.read() as conn:
        rep = _decode(conn.execute("SELECT * FROM reports WHERE id = ?", (tc.payload["report_id"],)).fetchone())
        claims = _claims(conn, {c for _, cids in units for c in cids})
        contexts = {}
        for cid, c in claims.items():
            try:
                _, snap = load_read(conn, c["read_id"])
                contexts[cid] = G._context(snap, c["sentence_ids"] or [])
            except Exception:  # noqa: BLE001 - no snapshot: the quote alone
                contexts[cid] = ""
    texts = {s["id"]: s["text"] for _, s in iter_statements(rep["draft_data"])}
    qref: dict[int, str] = {}
    for _, cids in units:
        for cid in cids:
            qref.setdefault(cid, f"Q{len(qref) + 1}")
    lines = ["Cited claims:"]
    for cid, q in qref.items():
        c = claims.get(cid) or {"claim": "", "quote": ""}
        lines += [f"{q}: Claim: {claim_text(c) if c.get('claim') else ''}", f"  Quote: {c.get('quote', '')}",
                  f"  Context: {contexts.get(cid, '')}", ""]
    lines.append("Statements:")
    sref = {f"S{n}": (sid, cids) for n, (sid, cids) in enumerate(units, 1)}
    for ref, (sid, cids) in sref.items():
        lines.append(f"{ref} (cites {', '.join(qref[c] for c in cids)}): {texts.get(sid, '')}")
    cited = {ref: [qref[c] for c in cids] for ref, (_, cids) in sref.items()}
    ctx = tc.services.with_task(task_id=tc.task["id"], step="support", investigation_id=inv["id"])
    res = await ensemble.panel(ctx, "support_check", SupportBatch,
                               llm.prompt(SUPPORT_VERSION),
                               llm.material("\n".join(lines).strip(), kind="support_check"),
                               prompt_version=SUPPORT_VERSION,
                               validate=support_validator(cited, {ref: texts.get(sid, "")
                                                                  for ref, (sid, _) in sref.items()}))
    out = []
    verdicts: dict[str, str] = {}
    for ref, (sid, cids) in sref.items():
        answers = [(m.model.model, next(i for i in m.value.items if i.statement == ref))
                   for m in res.ok_members]  # type: ignore[union-attr]
        verdict = ensemble.most_cautious([a.verdict for _, a in answers], SUPPORT_ORDER)
        verdicts[sid] = verdict
        # a citation is unrelated only if every member says so
        unrelated = set.intersection(*[set(a.unrelated) for _, a in answers]) if answers else set()
        votes = [{"model": model, "verdict": a.verdict, "unrelated": sorted(a.unrelated)} for model, a in answers]
        for cid in cids:
            out.append({"statement_id": sid, "claim_id": cid, "verdict": verdict,
                        "unrelated": qref[cid] in unrelated, "votes": votes})

    def commit(conn: sqlite3.Connection) -> None:
        row = _decode(conn.execute("SELECT support_checks FROM reports WHERE id = ?", (rep["id"],)).fetchone())
        conn.execute("UPDATE reports SET support_checks = ? WHERE id = ?",
                     (json.dumps(row["support_checks"] + out), rep["id"]))
        tc.db.event(inv["id"], "support", tc.task["key"], stage="critique", conn=conn, data={
            "statements": len(sref), "pairs": len(out), "unrelated": sum(o["unrelated"] for o in out),
            **{v: sum(x == v for x in verdicts.values()) for v in SUPPORT_ORDER}})
    return commit


def by_statement(checks: list[dict]) -> dict[str, str]:
    """The verdict per statement: support.v2 stores the statement's verdict on each of its pairs; for support.v1
    rows (one verdict per pair) the most cautious pair wins."""
    out: dict[str, str] = {}
    for c in checks:
        old = out.get(c["statement_id"])
        if old is None or SUPPORT_ORDER.index(c["verdict"]) > SUPPORT_ORDER.index(old):
            out[c["statement_id"]] = c["verdict"]
    return out


def drop_unrelated(data: dict, checks: list[dict]) -> int:
    """Remove citations the support check found unrelated, where the statement keeps another claim and isn't
    `not_supported`. The text is unchanged, so the statement keeps its ID. Returns how many were removed."""
    verdicts = by_statement(checks)
    gone: dict[str, set[int]] = {}
    for c in checks:
        if c.get("unrelated") and verdicts.get(c["statement_id"]) != "not_supported":
            gone.setdefault(c["statement_id"], set()).add(c["claim_id"])
    n = 0
    for _, s in iter_statements(data):
        drop = gone.get(s["id"]) or set()
        keep = [c for c in s.get("claim_ids") or [] if c not in drop]
        if drop and keep:
            n += len(s["claim_ids"]) - len(keep)
            s["claim_ids"] = keep
    return n


def support_issues(checks: list[dict]) -> list[dict]:
    out = []
    for sid, verdict in by_statement(checks).items():
        if verdict == "not_supported":
            out.append({"statement_id": sid, "category": "misattributed", "severity": "major", "safety": False,
                        "origin": "support", "note": ""})
        elif verdict == "partial":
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
        units = [u for u in support_units(data) if u[0] in changed]
        for k, part in enumerate(support_batches(units, batch), 1):
            sc.queue("support", f"support:{tag}:b{k}", {"report_id": rep["id"], "statements": part}, priority=95)
        sc.event("regex", tag, data={"report_id": rep["id"], "round": i, "issues": len(issues),
                                     "changed": len(changed), "pairs": sum(len(u[1]) for u in units)})

    def on_complete(sc: StageContext):
        rep = latest_draft(sc.conn, sc.id)
        _, _, max_iterations, _ = _cfg(sc.settings)
        i = review_round(rep)
        issues = [x for x in rep["issues"] if x["origin"] != "support"] + support_issues(rep["support_checks"])
        mine = f":v{rep['version']}i{i}:"
        incomplete = any(mine in t["key"] for step in ("critic", "support")
                         for t in sc.tasks(step, ("skipped", "failed")))
        data = rep["draft_data"]
        uncited = drop_unrelated(data, rep["support_checks"])
        sc.conn.execute("UPDATE reports SET issues = ?, review_incomplete = ?, draft_data = ? WHERE id = ?",
                        (json.dumps(issues), int(incomplete or rep["review_incomplete"]), json.dumps(data), rep["id"]))
        open_ = blocking(issues)
        sc.event("critique", data={"report_id": rep["id"], "round": i, "issues": len(issues), "blocking": len(open_),
                                   "safety": sum(bool(x["safety"]) for x in issues), "review_incomplete": incomplete,
                                   "uncited": uncited})
        if open_ and i < max_iterations and rep["draft_data"].get("level") != "compact":
            return next_stage
        return _final(sc.settings)
    # No skip_check_steps: a failed review task marks the report review_incomplete instead (B8.26).
    return StageDef("critique", on_enter=on_enter, on_complete=on_complete)


# ---------- final check (B8.27) ----------

FINAL_VERSION = "final_check.v4"


def final_material(conn: sqlite3.Connection, data: dict, investigation_id: int | None = None) -> str:
    """Only the report and what it cites (paper quotes, knowledge items, the safety review's findings, the person's
    own words): no ratings, no analysis, no reviewer notes. (v1 showed the quotes only and v2 left out the safety
    review, so statements resting on them were flagged unsupported: 1F live checks.)"""
    cited: set[int] = set()
    items: set[int] = set()
    segs: set[str] = set()
    flags: set[str] = set()
    lines = ["Report statements:"]
    for path, s in iter_statements(data):
        cited.update(s.get("claim_ids") or [])
        items.update(s.get("item_ids") or [])
        segs.update(s.get("seg_ids") or [])
        flags.update(s.get("flag_ids") or [])
        refs = ([f"Q{c}" for c in s.get("claim_ids") or []] + [f"K{k}" for k in s.get("item_ids") or []] +
                list(s.get("flag_ids") or []) + list(s.get("seg_ids") or []))
        lines.append(f"{s['id']} [{path}; {s['kind']}{'; cites ' + ', '.join(refs) if refs else ''}] {s['text']}")
    lines += ["", "Quotes:", *[f"Q{cid}: {c['quote']}" for cid, c in _claims(conn, cited).items()]]
    lines += ["", "Knowledge items:", *[f"K{k}: [{it['origin']}, {it['kind']}] {it['text']}"
                                        for k, it in _items(conn, items).items()]]
    known = data.get("safety_flags") or {}
    if flags:
        lines += ["", "Safety review of the case:", *[
            f"{f}: {known[f].get('flag')}" + (f" (level {known[f]['level']})" if known[f].get("level") else "") +
            f": {known[f].get('reason') or ''}" for f in sorted(flags, key=lambda x: int(x[1:] or 0)) if f in known]]
    if investigation_id is not None and segs:
        lines += ["", "The person's own words:", *[f"{x['seg_id']}: {person_text(x)}"
                                                    for x in segments(conn, investigation_id) if x["seg_id"] in segs]]
    return llm.material("\n".join(lines), kind="final_check")


async def run_final_check(tc) -> Any:
    inv = tc.investigation
    with tc.db.read() as conn:
        rep = latest_draft(conn, inv["id"])
        text = final_material(conn, rep["draft_data"], inv["id"])
    ids = {s["id"] for _, s in iter_statements(rep["draft_data"])}
    ctx = tc.services.with_task(task_id=tc.task["id"], step="final_check", investigation_id=inv["id"])
    res = await ensemble.panel(ctx, "final_check", IssueSet, llm.prompt(FINAL_VERSION),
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
