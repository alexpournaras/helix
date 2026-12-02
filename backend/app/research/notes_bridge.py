"""Notes bridge, M1 (PLAN B12): when an investigation is complete, its pending `note_outbox` rows become AI Notes.

The steps queue versioned artifact keys (`brief:v2`, `analysis:r2:h4`, `report:v1`…). M1 writes Notes once, at the
end, from the latest state of each artifact, under the B12 keys: `brief`, `questions`, `safety`, `plan`, `search`,
`paper:{read id}`, `matrix`, `hyp:{hypothesis key}`, `report:v{n}`. The final report Note is pinned and supersedes
earlier report Notes. A Note that already exists for a key is left alone (live upsert is M2). Every pending row is
then marked done; a failure counts an attempt and leaves the rows pending for the next flush.

Logs carry IDs and counts only (B16.4).
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from app import notes

from .db import ResearchDB

log = logging.getLogger("helix.research")

MAX_ATTEMPTS = 5


def _h(value: Any) -> str:
    return "–" if value in (None, "") else str(value).replace("_", " ")


def _cell(value: Any) -> str:
    return _h(value).replace("|", "\\|").replace("\n", " ")


# ---------- renderers: (db, investigation) -> list of (artifact_key, title, markdown, literature_ids, pinned) ----------

Note = tuple[str, str, str, list[int], bool]


def _brief(db: ResearchDB, inv: dict) -> list[Note]:
    row = db.one("SELECT version, data FROM case_briefs WHERE investigation_id = ? ORDER BY version DESC LIMIT 1",
                 (inv["id"],))
    if row is None:
        return []
    b = row["data"] or {}
    lines = [f"# Case brief (version {row['version']})", ""]
    if b.get("chief_complaint"):
        lines += [f"**Chief complaint:** {b['chief_complaint'].get('text')}", ""]
    if b.get("case_features"):
        lines += ["## Case features", ""] + [f"- {f.get('text')}" for f in b["case_features"]] + [""]
    if b.get("stated_negatives"):
        lines += ["## Stated negatives", ""] + [f"- {f.get('text')}" for f in b["stated_negatives"]] + [""]
    demo = {k: v.get("text") for k, v in (b.get("demographics") or {}).items() if isinstance(v, dict) and v.get("text")}
    if demo:
        lines += ["## About the person", ""] + [f"- {_h(k)}: {v}" for k, v in demo.items()] + [""]
    if b.get("unknowns"):
        lines += ["## Not known yet", ""] + [f"- {u.get('text')}" for u in b["unknowns"]] + [""]
    complaints = inv.get("complaints") or []
    if complaints:
        lines += ["## Complaints", ""] + [
            f"- {c.get('text')} ({', '.join(m.get('name', '') for m in c.get('mesh') or []) or 'no MeSH term'})"
            for c in complaints] + [""]
    return [("brief", "Case brief", "\n".join(lines), [], False)]


def _questions(db: ResearchDB, inv: dict) -> list[Note]:
    rows = db.query("SELECT text, status, answer FROM clarifying_questions WHERE investigation_id = ? AND status != "
                    "'open' ORDER BY id", (inv["id"],))
    if not rows:
        return []
    lines = ["# Questions and answers", "", "| Question | Answer |", "|---|---|"]
    lines += [f"| {_cell(r['text'])} | {_cell(r['answer']) if r['status'] == 'answered' else '_skipped_'} |" for r in rows]
    return [("questions", "Questions and answers", "\n".join(lines), [], False)]


def _safety(db: ResearchDB, inv: dict) -> list[Note]:
    row = db.one("SELECT level, recommendation FROM safety_reviews WHERE investigation_id = ? ORDER BY id DESC LIMIT 1",
                 (inv["id"],))
    if row is None:
        return []
    text = f"# Safety review: {_h(row['level'])}\n\n{row['recommendation'] or ''}"
    return [("safety", "Safety review", text, [], row["level"] in ("urgent", "emergency"))]


def _plan(db: ResearchDB, inv: dict) -> list[Note]:
    hyps = db.query("SELECT key, title, kind, prior, status, retired_reason FROM hypotheses WHERE investigation_id = ? "
                    "ORDER BY id", (inv["id"],))
    items = db.query("SELECT kind, text, trust FROM knowledge_items WHERE investigation_id = ? AND status = 'active' "
                     "AND kind IN ('differential', 'red_flag') ORDER BY kind, id", (inv["id"],))
    if not hyps and not items:
        return []
    lines = ["# Research plan", ""]
    if hyps:
        lines += ["## Hypotheses", "", "| Hypothesis | Kind | Prior | Status |", "|---|---|---|---|"]
        lines += [f"| {_cell(h['title'])} | {_cell(h['kind'])} | {_cell(h['prior'])} | "
                  f"{_cell(h['status'] if h['status'] == 'active' else f'retired: {h['retired_reason'] or ''}')} |"
                  for h in hyps]
        lines.append("")
    diff = [i for i in items if i["kind"] == "differential"]
    if diff:
        lines += ["## Knowledge: differential", ""] + [f"- {i['text']} ({i['trust']})" for i in diff] + [""]
    coverage = db.query("SELECT k.text, c.decision, c.reason FROM knowledge_coverage c JOIN knowledge_items k "
                        "ON k.id = c.item_id WHERE c.investigation_id = ? AND c.decision = 'excluded'", (inv["id"],))
    if coverage:
        lines += ["## Excluded from the plan", ""] + [f"- {c['text']}: {c['reason']}" for c in coverage] + [""]
    return [("plan", "Research plan", "\n".join(lines), [], False)]


def _search(db: ResearchDB, inv: dict) -> list[Note]:
    rows = db.query("SELECT round, source, query, hit_count, status FROM research_queries WHERE investigation_id = ? "
                    "ORDER BY id", (inv["id"],))
    if not rows:
        return []
    usage = db.usage(inv["id"])
    lines = ["# Search log", "", f"{len(rows)} queries, {usage['candidates']} candidates, {usage['screened']} screened, "
             f"{usage['papers_read']} papers read.", "", "| Round | Source | Query | Hits | Status |", "|---|---|---|---|---|"]
    lines += [f"| {r['round']} | {_cell(r['source'])} | `{_cell(r['query'])}` | {_cell(r['hit_count'])} | "
              f"{_cell(r['status'])} |" for r in rows]
    return [("search", "Search log", "\n".join(lines), [], False)]


def _papers(db: ResearchDB, inv: dict) -> list[Note]:
    out: list[Note] = []
    reads = db.query("SELECT r.id, r.literature_id, r.scope, r.appraisal, r.applicability, c.title, c.year, c.journal, "
                     "c.doi, c.pmid FROM paper_reads r LEFT JOIN candidates c ON c.id = r.candidate_id "
                     "WHERE r.investigation_id = ? AND r.status = 'read' ORDER BY r.id", (inv["id"],))
    for r in reads:
        claims = db.query("SELECT id, claim, quote, section_title FROM evidence_claims WHERE read_id = ? AND "
                          "status = 'active' ORDER BY id", (r["id"],))
        title = r["title"] or f"Paper {r['id']}"
        lines = [f"# {title}", "", " · ".join(str(x) for x in (r["journal"], r["year"]) if x)]
        if r["doi"]:
            lines.append(f"DOI: [{r['doi']}](https://doi.org/{r['doi']})")
        design = (r["appraisal"] or {}).get("design")
        applic = r["applicability"] or {}
        lines += ["", f"**Design:** {_h(design)} · **Read:** {_h(r['scope'])} · **Applicability:** "
                  f"{_h(applic.get('overall'))}"]
        if applic.get("reason"):
            lines += ["", applic["reason"]]
        if claims:
            lines += ["", "## Claims", ""]
            for c in claims:
                lines += [f"- **C{c['id']}** {c['claim']}", f"  > {c['quote']}" if c["quote"] else ""]
        out.append((f"paper:{r['id']}", f"Paper: {title}"[:200], "\n".join(x for x in lines if x is not None),
                    [r["literature_id"]] if r["literature_id"] else [], False))
    return out


def _matrix(db: ResearchDB, inv: dict) -> list[Note]:
    hyps = db.query("SELECT title, direction, certainty, case_fit FROM hypotheses WHERE investigation_id = ? AND "
                    "status = 'active' AND direction IS NOT NULL ORDER BY rank_key, id", (inv["id"],))
    if not hyps:
        return []
    lines = ["# Evidence matrix", "", "| Hypothesis | Direction | Certainty | Case fit |", "|---|---|---|---|"]
    lines += [f"| {_cell(h['title'])} | {_cell(h['direction'])} | {_cell(h['certainty'])} | {_cell(h['case_fit'])} |"
              for h in hyps]
    return [("matrix", "Evidence matrix", "\n".join(lines), [], False)]


def _analyses(db: ResearchDB, inv: dict) -> list[Note]:
    out: list[Note] = []
    for h in db.query("SELECT id, key, title FROM hypotheses WHERE investigation_id = ? AND status = 'active' "
                      "ORDER BY id", (inv["id"],)):
        row = db.one("SELECT data FROM hypothesis_analyses WHERE investigation_id = ? AND hypothesis_id = ? "
                     "ORDER BY round DESC LIMIT 1", (inv["id"], h["id"]))
        data = (row or {}).get("data") or {}
        if not data.get("statements"):
            continue
        lines = [f"# {h['title']}", ""]
        for s in data["statements"]:
            refs = f" [{', '.join(f'C{c}' for c in s.get('claim_ids') or [])}]" if s.get("claim_ids") else ""
            lines.append(f"- {s.get('text')}{refs}")
        if data.get("open_questions"):
            lines += ["", "## Open questions", ""] + [
                f"- {q if isinstance(q, str) else q.get('text')}" for q in data["open_questions"]]
        out.append((f"hyp:{h['key']}", f"Analysis: {h['title']}"[:200], "\n".join(lines), [], False))
    return out


def _report(db: ResearchDB, inv: dict) -> list[Note]:
    row = db.one("SELECT version, kind, markdown FROM reports WHERE investigation_id = ? AND status = 'final' AND "
                 "markdown IS NOT NULL ORDER BY version DESC LIMIT 1", (inv["id"],))
    if row is None:
        return []
    lits = [r["literature_id"] for r in db.query(
        "SELECT DISTINCT literature_id FROM paper_reads WHERE investigation_id = ? AND status = 'read' AND "
        "literature_id IS NOT NULL ORDER BY literature_id", (inv["id"],))][:notes.MAX_LITERATURE_IDS]
    title = "Safety report" if row["kind"] == "safety" else "Research report"
    return [(f"report:v{row['version']}", f"{title}: {inv.get('title') or f'investigation {inv['id']}'}"[:200],
             row["markdown"], lits, True)]


RENDERERS: dict[str, Callable[[ResearchDB, dict], list[Note]]] = {
    "case_brief": _brief, "clarifications": _questions, "safety_review": _safety, "research_plan": _plan,
    "search_log": _search, "paper_card": _papers, "evidence_matrix": _matrix, "hypothesis_analysis": _analyses,
    "final_report": _report,
}


def _existing(investigation_id: int) -> dict[tuple[str, str], int]:
    rows = notes.list_notes(investigation_id=investigation_id, origin="ai")
    out = {}
    for n in rows:
        n = n if isinstance(n, dict) else n.model_dump()
        out[(n.get("kind"), n.get("artifact_key"))] = n["id"]
    return out


def flush(db: ResearchDB, investigation_id: int) -> dict:
    """Write the Notes of one complete investigation. Returns counts (written, kept, rows)."""
    inv = db.investigation(investigation_id)
    if inv is None or inv["status"] != "complete":
        return {"written": 0, "kept": 0, "rows": 0}
    pending = db.query("SELECT id, kind FROM note_outbox WHERE investigation_id = ? AND status = 'pending' AND "
                       "attempts < ?", (investigation_id, MAX_ATTEMPTS))
    if not pending:
        return {"written": 0, "kept": 0, "rows": 0}
    ids = [r["id"] for r in pending]
    marks = ",".join("?" * len(ids))
    try:
        existing = _existing(investigation_id)
        written = kept = 0
        for kind in sorted({r["kind"] for r in pending}):
            renderer = RENDERERS.get(kind)
            if renderer is None:
                continue
            for key, title, content, lits, pinned in renderer(db, inv):
                if (kind, key) in existing:
                    kept += 1
                    continue
                note = notes.create_research_note(investigation_id=investigation_id, kind=kind, artifact_key=key,
                                                  title=title, content=content[:100_000], literature_ids=lits,
                                                  pinned=pinned)
                written += 1
                if kind == "final_report":
                    for (k, old_key), old_id in existing.items():
                        if k == "final_report" and old_key != key:
                            notes.supersede(old_id, note["id"])
        with db.tx() as conn:
            conn.execute(f"UPDATE note_outbox SET status = 'done', attempts = attempts + 1 WHERE id IN ({marks})", ids)
        log.info("notes bridge: investigation %s, %s notes written, %s kept, %s outbox rows", investigation_id,
                 written, kept, len(ids))
        return {"written": written, "kept": kept, "rows": len(ids)}
    except Exception as exc:  # noqa: BLE001 – a Note failure must never stop the research
        with db.tx() as conn:
            conn.execute(f"UPDATE note_outbox SET attempts = attempts + 1 WHERE id IN ({marks})", ids)
        log.warning("notes bridge: investigation %s failed (%s)", investigation_id, type(exc).__name__)
        return {"written": 0, "kept": 0, "rows": 0, "error": type(exc).__name__}


def flush_completed(db: ResearchDB) -> int:
    """Flush every complete investigation that still has pending outbox rows. Returns how many were flushed."""
    rows = db.query("SELECT DISTINCT o.investigation_id AS id FROM note_outbox o JOIN investigations i ON "
                    "i.id = o.investigation_id WHERE o.status = 'pending' AND o.attempts < ? AND i.status = 'complete'",
                    (MAX_ATTEMPTS,))
    for r in rows:
        flush(db, r["id"])
    return len(rows)
