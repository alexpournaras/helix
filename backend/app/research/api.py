"""Research API (PLAN B13), M1 scope.

Every route refuses requests unless the server is bound to loopback or HELIX_ALLOW_REMOTE=1 (B16.1). Creating an
investigation runs the pre-flight and the privacy gate (B16.3) and checks the day's quota (B17.1); one
investigation may be open at a time (M1). Waiting actions go through `Machine.resolve_wait`, controls through the
Machine's pause / resume / cancel / retry. Data routes are read-only views of the investigation's tables.

Responses carry problem text and answers to the local UI only; nothing here logs them (B16.4).
M2 routes (`PUT /selection`, `/followup`, `privacy/purge`) are not here yet.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, ValidationError

from app import notes

from . import preflight, quota, report_pdf, settings as S
from .knowledge import loader
from .schemas import SYSTEMS
from .service import ResearchService, get_service
from .steps import finalize, intake, plan, questions, safety

log = logging.getLogger("helix.research")

OPEN_STATUSES = ("active", "waiting_user", "paused")
MAX_PROBLEM_CHARS = 20_000
MIN_CASE_TOKENS, MAX_CASE_TOKENS = 1_000_000, 10_000_000  # case token limit range (decisions.md 2026-12-04)
MAX_ANSWER_CHARS = 2_000


def guard() -> None:
    message = preflight.loopback_guard()
    if message:
        raise HTTPException(403, message)


router = APIRouter(prefix="/api", tags=["research"], dependencies=[Depends(guard)])


def service() -> ResearchService:
    return get_service()


def _inv(svc: ResearchService, investigation_id: int) -> dict:
    inv = svc.db.investigation(investigation_id)
    if inv is None:
        raise HTTPException(404, "Investigation not found.")
    return inv


def _summary(inv: dict) -> dict:
    keep = ("id", "title", "status", "outcome", "stage", "waiting_for", "profile", "synthetic", "systems",
            "special_populations", "round", "safety_level", "stop_reason", "created_at", "updated_at")
    out = {k: inv.get(k) for k in keep}
    out["synthetic"] = bool(out["synthetic"])
    return out


# ---------- investigations ----------

class CreateInvestigation(BaseModel):
    problem_text: str = Field(min_length=1, max_length=MAX_PROBLEM_CHARS)
    title: str = Field(default="", max_length=200)
    profile: str | None = None
    autonomy: Literal["review_plan", "autonomous"] | None = None
    overrides: dict[str, Any] | None = None
    synthetic: bool = False
    # Case limits (decisions.md 2026-12-04): tokens are the hard cap, 1M–10M (the profile's default when omitted);
    # papers default to what the tokens fit (settings.case_shape); USD is an extra hard stop for billed projects.
    max_tokens: int | None = Field(default=None, ge=MIN_CASE_TOKENS, le=MAX_CASE_TOKENS)
    max_papers: int | None = Field(default=None, ge=1, le=S.SHAPE["max_papers"])
    max_cost_usd: float | None = Field(default=None, gt=0)


@router.get("/investigations")
def list_investigations(svc: ResearchService = Depends(service)) -> list[dict]:
    return [_summary(r) for r in svc.db.query("SELECT * FROM investigations ORDER BY id DESC")]


@router.post("/investigations", status_code=201)
async def create_investigation(body: CreateInvestigation, svc: ResearchService = Depends(service)) -> dict:
    text = body.problem_text.strip()
    if not text:
        raise HTTPException(422, "The problem text is empty.")
    open_rows = svc.db.query("SELECT id FROM investigations WHERE status IN (?, ?, ?)", OPEN_STATUSES)
    if open_rows:
        raise HTTPException(409, f"Investigation {open_rows[0]['id']} is still open; finish or cancel it first.")
    saved = svc.store.raw()
    overrides = S.deep_merge(saved.get("overrides") or {}, body.overrides or {})
    if body.autonomy:
        overrides = S.deep_merge(overrides, {"autonomy": body.autonomy})
    limits = {key: value for key, value in (("max_tokens", body.max_tokens), ("max_total_papers", body.max_papers),
                                            ("max_cost_usd", body.max_cost_usd)) if value is not None}
    if limits:
        overrides = S.deep_merge(overrides, {"guards": limits})
    try:
        research = S.build(body.profile or saved.get("profile") or "budget", overrides)
    except (ValidationError, ValueError, KeyError) as exc:
        raise HTTPException(422, f"Invalid settings: {exc}")
    pf = preflight.run(research, svc.providers_for(research), svc.probes, synthetic=body.synthetic,
                       require_probes=False)
    if not pf.ok:
        raise HTTPException(422, {"message": "Pre-flight failed.", "preflight": pf.as_dict()})
    for provider in pf.providers:
        ceiling = quota.ceiling_for(research, provider)
        if ceiling is None:
            continue
        status = quota.default_ledger().status(provider, ceiling)
        # A case needs room for its first part today; a bigger one continues after the reset (B17.1).
        if not status.case_can_start(start_need(research)):
            raise HTTPException(429, {"message": f"Not enough of today's {provider} quota left for a case.",
                                      "quota": _quota_dict(status)})
    inv_id = svc.db.create_investigation(text, profile=research.profile,
                                         settings_snapshot=research.model_dump(mode="json"),
                                         synthetic=body.synthetic, title=body.title.strip())
    svc.db.event(inv_id, "created", research.profile, stage="intake",
                 data={"providers": pf.providers, "independence": pf.independence, "warnings": len(pf.warnings)})
    await svc.machine.advance(inv_id)
    return {**_summary(_inv(svc, inv_id)), "preflight": pf.as_dict()}


def _current_brief(svc: ResearchService, inv_id: int) -> dict | None:
    return svc.db.one("SELECT * FROM case_briefs WHERE investigation_id = ? ORDER BY version DESC LIMIT 1", (inv_id,))


@router.get("/investigations/{investigation_id}")
def get_investigation(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    inv = _inv(svc, investigation_id)
    snapshot = inv.get("settings_snapshot") or {}
    systems = inv.get("systems") or []
    calls = svc.db.query("SELECT DISTINCT provider, model FROM llm_calls WHERE investigation_id = ? "
                         "ORDER BY provider, model", (investigation_id,))
    created = svc.db.one("SELECT data FROM events WHERE investigation_id = ? AND kind = 'created' ORDER BY id LIMIT 1",
                         (investigation_id,))
    waiting = svc.db.one("SELECT message, data FROM events WHERE investigation_id = ? AND kind = 'waiting' "
                         "ORDER BY id DESC LIMIT 1", (investigation_id,)) if inv["status"] == "waiting_user" else None
    return {
        **_summary(inv),
        "problem_text": inv["problem_text"], "problem_version": inv["problem_version"],
        "problem_lang": inv.get("problem_lang"), "problem_text_en": inv.get("problem_text_en"),
        "complaints": inv.get("complaints") or [], "knowledge_version": inv["knowledge_version"],
        "review_round": inv["review_round"], "error": inv.get("error"),
        "autonomy": snapshot.get("autonomy"),
        "limits": {"max_tokens": (snapshot.get("guards") or {}).get("max_tokens"),
                   "max_papers": (snapshot.get("guards") or {}).get("max_total_papers"),
                   "max_cost_usd": (snapshot.get("guards") or {}).get("max_cost_usd"),
                   "max_rounds": (snapshot.get("loop") or {}).get("max_rounds")},
        "readiness": finalize.readiness(systems, snapshot),
        "usage": svc.db.usage(investigation_id),
        "providers": calls,
        "independence": ((created or {}).get("data") or {}).get("independence") or {},
        "brief": _current_brief(svc, investigation_id),
        "segments": svc.db.query("SELECT seg_id, origin, ref_id, text, text_en FROM user_segments "
                                 "WHERE investigation_id = ? ORDER BY seg_id", (investigation_id,)),
        "questions": svc.db.query("SELECT * FROM clarifying_questions WHERE investigation_id = ? ORDER BY id",
                                  (investigation_id,)),
        "safety": svc.db.one("SELECT * FROM safety_reviews WHERE investigation_id = ? ORDER BY id DESC LIMIT 1",
                             (investigation_id,)),
        "hypotheses": svc.db.query("SELECT * FROM hypotheses WHERE investigation_id = ? ORDER BY id",
                                   (investigation_id,)),
        "open_tasks": svc.db.open_task_count(investigation_id),
        "waiting_message": ((waiting or {}).get("data") or {}).get("message"),
        # B17.1: tasks held for the daily quota reset (the worker re-queues them with `not_before`)
        "quota_wait_until": (svc.db.one(
            "SELECT MAX(not_before) AS t FROM research_tasks WHERE investigation_id = ? AND status = 'queued' AND "
            "error_kind = 'quota'", (investigation_id,)) or {}).get("t"),
    }


class PatchInvestigation(BaseModel):
    title: str | None = Field(default=None, max_length=200)


@router.patch("/investigations/{investigation_id}")
def patch_investigation(investigation_id: int, body: PatchInvestigation,
                        svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    if body.title is not None:
        svc.db.update_investigation(investigation_id, title=body.title.strip())
    return _summary(_inv(svc, investigation_id))


@router.delete("/investigations/{investigation_id}")
def delete_investigation(investigation_id: int, delete_notes: bool = False,
                         svc: ResearchService = Depends(service)) -> dict:
    """Secure delete (B16.5). Its Notes are deleted (`delete_notes=true`) or detached (B12)."""
    inv = _inv(svc, investigation_id)
    running = svc.db.query("SELECT id FROM research_tasks WHERE investigation_id = ? AND status = 'running'",
                           (investigation_id,))
    if inv["status"] == "active" or running:
        raise HTTPException(409, "The investigation is running; pause or cancel it first.")
    if delete_notes:
        affected = len(notes.delete_investigation_notes(investigation_id))
    else:
        affected = notes.detach_investigation(investigation_id)
    svc.db.delete_investigation(investigation_id)
    return {"deleted": investigation_id, "notes_deleted" if delete_notes else "notes_detached": affected}


# ---------- waiting actions ----------

async def _resolve(svc: ResearchService, investigation_id: int, waiting_for: str, make_apply) -> dict:
    inv = _inv(svc, investigation_id)
    if inv["status"] != "waiting_user" or inv["waiting_for"] != waiting_for:
        raise HTTPException(409, f"The investigation is not waiting for {waiting_for}.")
    try:
        ok = await svc.machine.resolve_wait(investigation_id, waiting_for, make_apply())
    except plan.NeedsConfirmation as exc:
        raise HTTPException(409, {"message": str(exc), "needs_confirmation": True})
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if not ok:
        raise HTTPException(409, f"The investigation is not waiting for {waiting_for}.")
    return _summary(_inv(svc, investigation_id))


class ProblemRewrite(BaseModel):
    problem_text: str = Field(min_length=1, max_length=MAX_PROBLEM_CHARS)


@router.put("/investigations/{investigation_id}/problem")
async def put_problem(investigation_id: int, body: ProblemRewrite, svc: ResearchService = Depends(service)) -> dict:
    return await _resolve(svc, investigation_id, "problem_rewrite", lambda: intake.rewrite(body.problem_text))


class Answers(BaseModel):
    answers: dict[str, str | None] = Field(default_factory=dict)  # question id (or key) → answer; empty = skip


@router.post("/investigations/{investigation_id}/answers")
async def post_answers(investigation_id: int, body: Answers, svc: ResearchService = Depends(service)) -> dict:
    too_long = [k for k, v in body.answers.items() if v and len(v) > MAX_ANSWER_CHARS]
    if too_long:
        raise HTTPException(422, f"Answers longer than {MAX_ANSWER_CHARS} characters: {', '.join(too_long)}")
    return await _resolve(svc, investigation_id, "answers", lambda: questions.answer(body.answers))


@router.post("/investigations/{investigation_id}/safety/acknowledge")
async def post_safety_ack(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    return await _resolve(svc, investigation_id, "safety_ack", safety.acknowledge)


class PlanApproval(BaseModel):
    retire: dict[str, str] = Field(default_factory=dict)  # hypothesis key → reason
    add: list[dict] = Field(default_factory=list)  # Hypothesis dicts; stored with origin `user`
    confirm_no_red_flag: bool = False


@router.put("/investigations/{investigation_id}/plan")
async def put_plan(investigation_id: int, body: PlanApproval, svc: ResearchService = Depends(service)) -> dict:
    def make():
        try:
            # `approve` stores added hypotheses with origin `user` itself (the Hypothesis schema has no origin).
            return plan.approve(retire=body.retire, add=body.add, confirm_no_red_flag=body.confirm_no_red_flag)
        except ValidationError as exc:
            raise ValueError(str(exc))
    return await _resolve(svc, investigation_id, "plan_approval", make)


# ---------- controls ----------

async def _control(svc: ResearchService, investigation_id: int, action: str) -> dict:
    _inv(svc, investigation_id)
    ok = await getattr(svc.machine, action)(investigation_id)
    if not ok:
        raise HTTPException(409, f"Can't {action} the investigation in its current state.")
    return _summary(_inv(svc, investigation_id))


@router.post("/investigations/{investigation_id}/pause")
async def pause(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    return await _control(svc, investigation_id, "pause")


@router.post("/investigations/{investigation_id}/resume")
async def resume(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    return await _control(svc, investigation_id, "resume")


@router.post("/investigations/{investigation_id}/cancel")
async def cancel(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    return await _control(svc, investigation_id, "cancel")


@router.post("/investigations/{investigation_id}/retry")
async def retry(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    return await _control(svc, investigation_id, "retry")


@router.post("/investigations/{investigation_id}/tasks/{task_id}/retry")
async def retry_task(investigation_id: int, task_id: int, svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    if not await svc.machine.retry_task(investigation_id, task_id):
        raise HTTPException(409, "Only a failed or skipped task of this investigation can be retried.")
    return _summary(_inv(svc, investigation_id))


# ---------- data ----------

def _rows(svc: ResearchService, sql: str, params: tuple, limit: int, offset: int) -> dict:
    total = svc.db.one(f"SELECT COUNT(*) AS n FROM ({sql})", params)["n"]
    items = svc.db.query(f"{sql} LIMIT ? OFFSET ?", (*params, limit, offset))
    return {"total": total, "items": items}


Limit = Query(200, ge=1, le=2000)
Offset = Query(0, ge=0)


@router.get("/investigations/{investigation_id}/events")
def events(investigation_id: int, after: int = Query(0, ge=0), limit: int = Limit,
           svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    return _rows(svc, "SELECT * FROM events WHERE investigation_id = ? AND id > ? ORDER BY id",
                 (investigation_id, after), limit, 0)


@router.get("/investigations/{investigation_id}/tasks")
def tasks(investigation_id: int, limit: int = Limit, offset: int = Offset,
          svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    return _rows(svc, "SELECT * FROM research_tasks WHERE investigation_id = ? ORDER BY id DESC",  # newest first
                 (investigation_id,), limit, offset)


@router.get("/investigations/{investigation_id}/knowledge")
def knowledge(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    inv = _inv(svc, investigation_id)
    items = svc.db.query(
        "SELECT k.*, (SELECT COUNT(*) FROM knowledge_attestations a WHERE a.item_id = k.id) AS attestations "
        "FROM knowledge_items k WHERE k.investigation_id = ? ORDER BY k.kind, k.id", (investigation_id,))
    return {"knowledge_version": inv["knowledge_version"], "items": items}


@router.get("/investigations/{investigation_id}/knowledge/{item_id}/attestations")
def attestations(investigation_id: int, item_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    if svc.db.one("SELECT 1 AS ok FROM knowledge_items WHERE id = ? AND investigation_id = ?",
                  (item_id, investigation_id)) is None:
        raise HTTPException(404, "Knowledge item not found.")
    return svc.db.query("SELECT * FROM knowledge_attestations WHERE item_id = ? ORDER BY id", (item_id,))


@router.get("/investigations/{investigation_id}/grounding")
def grounding(investigation_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    return svc.db.query("SELECT * FROM grounding_runs WHERE investigation_id = ? ORDER BY id", (investigation_id,))


@router.get("/investigations/{investigation_id}/queries")
def queries(investigation_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    return svc.db.query("SELECT * FROM research_queries WHERE investigation_id = ? ORDER BY id", (investigation_id,))


@router.get("/investigations/{investigation_id}/candidates")
def candidates(investigation_id: int, limit: int = Limit, offset: int = Offset,
               svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    return _rows(svc,
                 "SELECT c.id, c.round_found, c.purpose, c.sources, c.source, c.source_id, c.pmid, c.pmcid, c.doi, "
                 "c.title, c.journal, c.year, c.pub_types, c.open_access, c.cited_by, c.retracted, c.first_rank, "
                 "c.query_ids, c.found_via, c.literature_id, c.status, s.prefilter_reason, s.votes, s.relevance, "
                 "s.hypothesis_keys, s.design, s.decision, s.reason, s.score, s.score_breakdown, s.selected_round, "
                 "s.selected_reason FROM candidates c LEFT JOIN screenings s ON s.candidate_id = c.id "
                 "WHERE c.investigation_id = ? ORDER BY s.score IS NULL, s.score DESC, c.id",
                 (investigation_id,), limit, offset)


@router.get("/investigations/{investigation_id}/papers")
def papers(investigation_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    return svc.db.query(
        "SELECT r.id, r.candidate_id, r.literature_id, r.round, r.purpose, r.scope, r.fulltext_source, r.parser, "
        "r.coverage, r.skipped_sections, r.appraisal_votes, r.appraisal, r.study_identity, r.applicability, "
        "r.quality_flags, r.reread, r.status, c.title, c.year, c.journal, c.doi, c.pmid "
        "FROM paper_reads r LEFT JOIN candidates c ON c.id = r.candidate_id WHERE r.investigation_id = ? ORDER BY r.id",
        (investigation_id,))


@router.get("/investigations/{investigation_id}/studies")
def studies(investigation_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    rows = svc.db.query("SELECT * FROM studies WHERE investigation_id = ? ORDER BY id", (investigation_id,))
    members = svc.db.query("SELECT m.study_id, m.read_id FROM study_members m JOIN studies s ON s.id = m.study_id "
                           "WHERE s.investigation_id = ?", (investigation_id,))
    by_study: dict[int, list[int]] = {}
    for m in members:
        by_study.setdefault(m["study_id"], []).append(m["read_id"])
    return [{**r, "read_ids": by_study.get(r["id"], [])} for r in rows]


@router.get("/investigations/{investigation_id}/claims")
def claims(investigation_id: int, status: str | None = None, limit: int = Limit, offset: int = Offset,
           svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    sql = "SELECT * FROM evidence_claims WHERE investigation_id = ?"
    params: tuple = (investigation_id,)
    if status:
        sql += " AND status = ?"
        params += (status,)
    page = _rows(svc, sql + " ORDER BY id", params, limit, offset)
    ids = [c["id"] for c in page["items"]]
    links: dict[int, list[dict]] = {}
    if ids:
        marks = ",".join("?" * len(ids))
        for link in svc.db.query(f"SELECT l.*, h.key AS hypothesis_key FROM claim_links l "
                                 f"JOIN hypotheses h ON h.id = l.hypothesis_id WHERE l.claim_id IN ({marks})", ids):
            links.setdefault(link["claim_id"], []).append(link)
    page["items"] = [{**c, "links": links.get(c["id"], [])} for c in page["items"]]
    return page


@router.get("/investigations/{investigation_id}/claims/{claim_id}/votes")
def claim_votes(investigation_id: int, claim_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    if svc.db.one("SELECT 1 AS ok FROM evidence_claims WHERE id = ? AND investigation_id = ?",
                  (claim_id, investigation_id)) is None:
        raise HTTPException(404, "Claim not found.")
    return svc.db.query("SELECT * FROM claim_votes WHERE claim_id = ? ORDER BY id", (claim_id,))


@router.get("/investigations/{investigation_id}/matrix")
def matrix(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    return {
        "hypotheses": svc.db.query("SELECT * FROM hypotheses WHERE investigation_id = ? ORDER BY rank_key, id",
                                   (investigation_id,)),
        "fit": svc.db.query("SELECT * FROM feature_fit WHERE investigation_id = ? ORDER BY round, feature_key",
                            (investigation_id,)),
        "analyses": svc.db.query("SELECT * FROM hypothesis_analyses WHERE investigation_id = ? ORDER BY round, "
                                 "hypothesis_id", (investigation_id,)),
        "gaps": svc.db.query("SELECT * FROM gap_reports WHERE investigation_id = ? ORDER BY round, id",
                             (investigation_id,)),
    }


@router.get("/investigations/{investigation_id}/coverage")
def coverage(investigation_id: int, svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    return {
        "items": svc.db.query(
            "SELECT c.*, k.kind, k.key, k.text, h.key AS hypothesis_key FROM knowledge_coverage c "
            "JOIN knowledge_items k ON k.id = c.item_id LEFT JOIN hypotheses h ON h.id = c.hypothesis_id "
            "WHERE c.investigation_id = ? ORDER BY c.item_id", (investigation_id,)),
        "uncovered": svc.db.query("SELECT * FROM plan_uncovered WHERE investigation_id = ? ORDER BY round, "
                                  "feature_key", (investigation_id,)),
    }


@router.get("/investigations/{investigation_id}/reports")
def reports(investigation_id: int, svc: ResearchService = Depends(service)) -> list[dict]:
    _inv(svc, investigation_id)
    return svc.db.query("SELECT id, version, kind, status, review_incomplete, readiness, final_check, issues "
                        "FROM reports WHERE investigation_id = ? ORDER BY version", (investigation_id,))


def _report(svc: ResearchService, investigation_id: int, version: int) -> dict:
    _inv(svc, investigation_id)
    row = svc.db.one("SELECT * FROM reports WHERE investigation_id = ? AND version = ?", (investigation_id, version))
    if row is None:
        raise HTTPException(404, "Report not found.")
    return row


@router.get("/investigations/{investigation_id}/reports/{version}")
def report(investigation_id: int, version: int, svc: ResearchService = Depends(service)) -> dict:
    return _report(svc, investigation_id, version)


@router.get("/investigations/{investigation_id}/reports/{version}/markdown")
def report_markdown(investigation_id: int, version: int, svc: ResearchService = Depends(service)) -> Response:
    row = _report(svc, investigation_id, version)
    if not row.get("markdown"):
        raise HTTPException(404, "This report version has no Markdown yet.")
    return Response(row["markdown"], media_type="text/markdown; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="helix-investigation-{investigation_id}-v{version}.md"'})


@router.get("/investigations/{investigation_id}/reports/{version}/pdf")
def report_pdf_file(investigation_id: int, version: int, inline: bool = False,
                    svc: ResearchService = Depends(service)) -> Response:
    """The report as a designed PDF, drawn from its Markdown (report_pdf.py)."""
    row = _report(svc, investigation_id, version)
    if not row.get("markdown"):
        raise HTTPException(404, "This report version has no Markdown yet.")
    inv = _inv(svc, investigation_id)
    snapshot = inv.get("settings_snapshot") or {}
    data = row.get("data") if isinstance(row.get("data"), dict) else {}
    usage = svc.db.usage(investigation_id)
    meta = report_pdf.Meta(
        title=inv.get("title") or f"Investigation {investigation_id}", investigation_id=investigation_id,
        version=version, date=report_pdf.nice_date(inv.get("updated_at")), outcome=inv.get("outcome"),
        level=data.get("level"), kind=row.get("kind"), safety_level=inv.get("safety_level"),
        synthetic=bool(inv.get("synthetic")), profile=inv.get("profile"), papers_read=usage["papers_read"],
        tokens=usage["tokens"], max_tokens=(snapshot.get("guards") or {}).get("max_tokens"),
        rounds=inv.get("round"), cost=usage["cost"])
    disposition = "inline" if inline else "attachment"
    return Response(report_pdf.render(row["markdown"], meta), media_type="application/pdf", headers={
        "Content-Disposition": f'{disposition}; filename="helix-investigation-{investigation_id}-v{version}.pdf"'})


@router.get("/investigations/{investigation_id}/llm-calls")
def llm_calls(investigation_id: int, limit: int = Limit, offset: int = Offset,
              svc: ResearchService = Depends(service)) -> dict:
    """Call metadata only: the request excerpt and the response stay out of the list."""
    _inv(svc, investigation_id)
    return _rows(svc, "SELECT id, task_id, step, role, provider, model, prompt_version, cached, attempt_kind, "
                      "input_tokens, cached_input_tokens, output_tokens, latency_ms, cost, status, error_kind, "
                      "created_at FROM llm_calls WHERE investigation_id = ? ORDER BY id",
                 (investigation_id,), limit, offset)


@router.get("/investigations/{investigation_id}/rejected")
def rejected(investigation_id: int, limit: int = Limit, offset: int = Offset,
             svc: ResearchService = Depends(service)) -> dict:
    _inv(svc, investigation_id)
    return _rows(svc, "SELECT * FROM rejected_items WHERE investigation_id = ? ORDER BY id",
                 (investigation_id,), limit, offset)


# ---------- research settings and status ----------

class SettingsBody(BaseModel):
    profile: str = "budget"
    overrides: dict[str, Any] = Field(default_factory=dict)


def _settings_out(svc: ResearchService) -> dict:
    raw = svc.store.raw()
    return {"profile": raw.get("profile", "budget"), "overrides": raw.get("overrides") or {},
            "settings": svc.settings.model_dump(mode="json")}


@router.get("/research/settings")
def get_settings(svc: ResearchService = Depends(service)) -> dict:
    return _settings_out(svc)


@router.put("/research/settings")
def put_settings(body: SettingsBody, svc: ResearchService = Depends(service)) -> dict:
    try:
        svc.store.save(body.profile, body.overrides)
    except (ValidationError, ValueError, KeyError) as exc:
        raise HTTPException(422, f"Invalid settings: {exc}")
    svc.refresh()
    return _settings_out(svc)


@router.post("/research/settings/reset")
def reset_settings(svc: ResearchService = Depends(service)) -> dict:
    svc.store.reset()
    svc.refresh()
    return _settings_out(svc)


@router.get("/research/profiles")
def get_profiles() -> list[dict]:
    return S.profiles()


@router.get("/research/models")
def get_models(svc: ResearchService = Depends(service)) -> dict:
    providers = svc.context.providers
    roles = {name: {"members": [m.model_dump() for m in role.members],
                    "fallback": [m.model_dump() for m in role.fallback]}
             for name, role in svc.settings.roles.items()}
    return {"roles": roles,
            "keys": {family: bool(p.has_key()) for family, p in providers.items()},
            "probes": svc.probes.all()}


@router.post("/research/models/probe")
async def probe_models(svc: ResearchService = Depends(service)) -> dict:
    """Probe every configured model whose provider has a key (a few tokens each)."""
    refs: dict[tuple[str, str], Any] = {}
    for role in svc.settings.roles.values():
        for ref in [*role.members, *role.fallback]:
            refs.setdefault((ref.family, ref.model), ref)
    for ref in svc.settings.strongest.values():
        refs.setdefault((ref.family, ref.model), ref)
    out = []
    for (family, model), ref in sorted(refs.items()):
        provider = svc.context.providers.get(family)
        if provider is None or not provider.has_key():
            out.append({"model": model, "family": family, "status": "skipped", "reason": "no key"})
            continue
        record = await preflight.probe(provider, ref)
        svc.probes.put(model, record)
        out.append({"model": model, "family": family, "status": "ok" if record.get("ok") else "failed",
                    "record": record})
    return {"probes": out}


@router.get("/research/knowledge")
def knowledge_summary(svc: ResearchService = Depends(service)) -> dict:
    floor = loader.floor()
    packs = loader.load_packs()
    return {
        "floor": {"version": floor.version, "rules": len(floor.rules), "review": floor.review.model_dump(mode="json")},
        "packs": [{"complaint": p.complaint, "version": p.version, "mesh": p.mesh,
                   "review": p.review.model_dump(mode="json"), "red_flags": len(p.red_flags),
                   "etiologies": len(p.etiologies)} for p in packs.values()],
        "cache": svc.db.knowledge_cache_stats(),
    }


@router.post("/research/knowledge/cache/clear")
def clear_knowledge_cache(svc: ResearchService = Depends(service)) -> dict:
    """B17.6: drop every cached grounding result (the next case grounds afresh)."""
    return {"removed": svc.db.knowledge_cache_clear()}


@router.get("/research/readiness")
def readiness(svc: ResearchService = Depends(service)) -> dict:
    systems = list(SYSTEMS.__args__)
    labels = finalize.readiness(systems, svc.settings.model_dump(mode="json"))
    return {"systems": [{"system": s, "label": labels[s]} for s in systems]}


def _quota_dict(status: quota.Status) -> dict:
    return {"provider": status.provider, "day_utc": status.day_utc, "used": status.used, "reserved": status.reserved,
            "external": status.external, "ceiling": status.ceiling, "remaining": status.remaining,
            "next_reset": status.next_reset, "case_can_start": status.case_can_start(),
            "daily_quota": status.ceiling is not None}


def start_need(research: S.ResearchSettings) -> int:
    cap = research.guards.max_tokens
    return min(int(cap), quota.CASE_START_NEED) if cap else quota.CASE_START_NEED


@router.get("/research/case-shape")
def case_shape(max_tokens: int = Query(ge=MIN_CASE_TOKENS, le=MAX_CASE_TOKENS),
               max_papers: int | None = Query(default=None, ge=1, le=S.SHAPE["max_papers"])) -> dict:
    """What a `budget` case of this size looks like, for the create form (papers, rounds, USD, quota days)."""
    daily = quota.ceiling_for(S.build("budget"), "openai")
    return {**S.case_shape(max_tokens, max_papers, daily), "daily_quota": daily is not None,
            "daily_ceiling": daily, "start_need": min(max_tokens, quota.CASE_START_NEED)}


@router.get("/research/status")
def research_status(svc: ResearchService = Depends(service)) -> dict:
    quotas = []
    for provider in ("openai", "anthropic"):
        if quota.tracked(svc.settings, provider):  # also with the daily quota off: usage is still shown
            quotas.append(_quota_dict(quota.default_ledger().status(provider, quota.ceiling_for(svc.settings,
                                                                                               provider))))
    counts = {r["status"]: r["n"] for r in svc.db.query("SELECT status, COUNT(*) AS n FROM investigations "
                                                         "GROUP BY status")}
    pf = svc.preflight(synthetic=True)
    return {
        "worker": svc.worker.enabled,
        "profile": svc.settings.profile,
        "privacy": svc.settings.privacy.model_dump(mode="json"),
        "investigations": counts,
        "quota": quotas,
        "preflight": pf.as_dict(),
    }
