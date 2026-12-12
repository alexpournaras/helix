"""synthesis (PLAN B8.23, B8.24): ranking and the outcome check (code), then one writer drafts the report.

synthesis:v{n}  code ranks the active hypotheses (`scoring.rank`; red flags first) unless the ranking is withheld
                (`safety_clearance: unresolved`, B17.5 item 11, or the outcome check says `insufficient_evidence`):
                then they are "considered", red flags first, then alphabetical. The writer (`synthesis`) sees the
                brief, the safety review (`F0` = its recommendation, `F{n}` its flags), the knowledge items (`K{n}`),
                the hypotheses in that order with ratings, fit and analysis, the claims (`C{n}`: the heaviest per
                hypothesis, `fit.max_claims`; compact level ≤ 3 per hypothesis and direction), gaps and grounding
                gaps. Code checks (B8.24): IDs exist; a statement cites what its kind needs; `general` only in
                discuss_with_doctor, self_tracking, missing_information; the hypothesis keys and order are exactly
                the code's; medical_attention is not empty. The first answer is strict (one repair); after that
                failing statements are dropped, the hypotheses are put in the code's order (unknown keys dropped,
                missing ones listed with a caveat) and an empty medical_attention gets the safety review's
                recommendation (`F0`). The draft is saved as `reports.draft_data` (kind `full`, status `draft`).
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from .. import budgets, ensemble, llm, scoring, weights as W
from ..db import _decode
from ..pipeline import StageContext, StageDef, StepDef
from ..schemas import Report, ReportStatement
from . import safety
from .assess import fit_limit, hypothesis_block

SYNTHESIS_VERSION = "synthesis.v5"  # v5 (12-12): "not found in the searched sources" as a normal sentence;
#   v4 (12-11, second reading): fit words follow the ratings, combination products,
#   tests for the serious causes; v3: population caveats, same-day wording, evidence for the right cause
SECTIONS = ("plain_summary", "case_summary", "medical_attention", "unexplained", "missing_information",
            "discuss_with_doctor", "self_tracking", "confidence_uncertainty")
HYP_SECTIONS = ("summary", "evidence_for", "evidence_against")
GENERAL_OK = {"discuss_with_doctor", "self_tracking", "missing_information"}
ITEM_KINDS = ("red_flag", "differential", "evaluation", "management_topic", "history_item")
MAX_CLAIMS = 80
MAX_ITEMS = 40
COMPACT_PER_DIRECTION = 3
# B8.24 sizes (plain summary <= 6); the rest keep the report inside the writer's 32k output (1F live check).
SECTION_LIMITS = {"plain_summary": 6, "case_summary": 5, "medical_attention": 5, "unexplained": 4,
                  "missing_information": 5, "discuss_with_doctor": 6, "self_tracking": 4, "confidence_uncertainty": 4,
                  "summary": 2, "evidence_for": 3, "evidence_against": 3}
MAX_TEXT = 700


@dataclass
class Material:
    text: str
    claims: dict[str, int] = field(default_factory=dict)  # C{n} → claim id
    items: dict[str, int] = field(default_factory=dict)  # K{n} → knowledge item id
    item_texts: dict[str, tuple[str, str]] = field(default_factory=dict)  # K{n} → (kind, text)
    flags: dict[str, dict] = field(default_factory=dict)  # F{n} → safety flag (F0 = the recommendation)
    segs: set[str] = field(default_factory=set)
    order: list[str] = field(default_factory=list)  # hypothesis keys in the code's order
    ranked: bool = True
    outcome: str = "findings"
    level: str = "full"
    ratings: dict[str, dict] = field(default_factory=dict)  # hypothesis key → kind, case_fit, direction


def hypothesis_order(hyps: list[dict], ranked: bool) -> list[dict]:
    if ranked:
        return scoring.rank(hyps)
    return sorted(hyps, key=lambda h: (h.get("kind") != "red_flag", h["key"]))


def pick_claims(prov: list[dict], hyp_ids: list[int], *, per_hypothesis: int, compact: bool) -> list[int]:
    """Claim ids for the writer, heaviest first per hypothesis, each claim once, at most MAX_CLAIMS."""
    out: list[int] = []
    for hid in hyp_ids:
        mine = sorted((p for p in prov if p["hypothesis_id"] == hid), key=lambda p: (-p["weight"], p["claim_id"]))
        if compact:
            mine = [p for d in ("supports", "contradicts")
                    for p in [q for q in mine if q["direction"] == d][:COMPACT_PER_DIRECTION]]
        else:
            mine = mine[:per_hypothesis]
        for p in mine:
            if p["claim_id"] not in out:
                out.append(p["claim_id"])
    return out[:MAX_CLAIMS]


def listed_as(h: dict, ranked: bool) -> str:
    if h.get("kind") == "red_flag":
        return "to rule out"
    return "ranked" if ranked and scoring.has_evidence(h) else "considered, not ranked"


def gather(conn: sqlite3.Connection, inv: dict, settings: dict | None, *, level: str = "full") -> Material:
    iid, rnd = inv["id"], int(inv["round"])
    hyps = [_decode(r) for r in conn.execute("SELECT * FROM hypotheses WHERE investigation_id = ? AND status = 'active' "
                                             "ORDER BY id", (iid,))]
    outcome = scoring.outcome_check(hyps)
    ranked = safety.ranking_allowed(conn, iid) and outcome == "findings"
    hyps = hypothesis_order(hyps, ranked)
    found = safety.current_brief(conn, iid)
    segs = safety.segments(conn, iid)
    review = conn.execute("SELECT * FROM safety_reviews WHERE investigation_id = ? ORDER BY id DESC LIMIT 1",
                          (iid,)).fetchone()
    review = _decode(review) if review else None
    clearance = safety.latest_clearance(conn, iid)
    prov = W.provisional(conn, iid, settings)
    claim_ids = pick_claims(prov, [h["id"] for h in hyps], per_hypothesis=fit_limit(settings),
                            compact=level == "compact")
    claims = {r["id"]: _decode(r) for r in conn.execute(
        f"SELECT * FROM evidence_claims WHERE id IN ({','.join('?' * len(claim_ids))})", claim_ids)} if claim_ids else {}
    crefs = {f"C{n}": cid for n, cid in enumerate(claim_ids, 1)}
    back = {cid: ref for ref, cid in crefs.items()}
    items = [_decode(r) for r in conn.execute(
        f"SELECT * FROM knowledge_items WHERE investigation_id = ? AND version = ? AND status = 'active' AND kind IN "
        f"({','.join('?' * len(ITEM_KINDS))}) AND trust IN ('curated', 'verified', 'partial') ORDER BY kind, id "
        f"LIMIT {MAX_ITEMS}", (iid, int(inv["knowledge_version"] or 0), *ITEM_KINDS))]
    krefs = {f"K{n}": it["id"] for n, it in enumerate(items, 1)}
    flags: dict[str, dict] = {"F0": {"flag": "safety review", "level": (review or {}).get("level") or "routine",
                                     "reason": (review or {}).get("recommendation") or ""}}
    for n, f in enumerate(((review or {}).get("panel") or {}).get("flags") or [], 1):
        flags[f"F{n}"] = {"flag": f.get("flag", ""), "reason": f.get("reason", ""), "seg_ids": f.get("seg_ids", [])}
    fits: dict[int, list[str]] = {}
    for r in conn.execute("SELECT hypothesis_id, feature_key, fit FROM feature_fit WHERE investigation_id = ? AND "
                          "round = ?", (iid, rnd)):
        fits.setdefault(r["hypothesis_id"], []).append(f"{r['feature_key']}: {r['fit']}")
    analyses = {r["hypothesis_id"]: _decode(r)["data"] for r in conn.execute(
        "SELECT hypothesis_id, data FROM hypothesis_analyses WHERE investigation_id = ? AND round = ?", (iid, rnd))}
    gaps = conn.execute("SELECT computed, panel FROM gap_reports WHERE investigation_id = ? ORDER BY round DESC LIMIT 1",
                        (iid,)).fetchone()
    gaps = _decode(gaps) if gaps else {}
    brief = found[1] if found else None

    lines = ["Case brief: " + (brief.model_dump_json(exclude_none=True) if brief else "(none)"),
             "", "Person's segments:", *[f"{s['seg_id']}: {safety.person_text(s)}" for s in segs],
             "", f"Special populations: {', '.join(inv.get('special_populations') or []) or 'none'}",
             "", f"Safety review (level {flags['F0']['level']}; clearance {clearance['state']}):",
             *[f"{k}: {v['flag']}: {v['reason']}" for k, v in flags.items()]]
    if clearance.get("open_emergency") or clearance.get("open_urgent"):
        lines.append("Still unanswered rule-outs: " + json.dumps(
            {"emergency": clearance.get("open_emergency"), "urgent": clearance.get("open_urgent")}, ensure_ascii=False))
    lines += ["", "Knowledge items:", *([f"K{n}: [{it['kind']}, {it['trust']}] {it['text']}"
                                         for n, it in enumerate(items, 1)] or ["(none)"])]
    lines += ["", f"Hypotheses ({'ranked, best first' if ranked else 'considered, not ranked'}; outcome check: "
              f"{outcome}):"]
    for h in hyps:
        a = analyses.get(h["id"]) or {}
        lines.append(json.dumps({**hypothesis_block(h), "listed_as": listed_as(h, ranked),
                                 "what_would_tell_it_apart": h.get("discriminators") or [], "case_fit": h.get("case_fit"), "fit": fits.get(h["id"], []),
                                 "analysis": [s["text"] for s in a.get("statements", [])],
                                 "strongest_support": [back[c] for c in a.get("strongest_support", []) if c in back],
                                 "strongest_contra": [back[c] for c in a.get("strongest_contra", []) if c in back]},
                                ensure_ascii=False))
    lines += ["", "Claims:"]
    links = {(p["claim_id"], p["hypothesis_id"]): p["direction"] for p in prov}
    keys = {h["id"]: h["key"] for h in hyps}
    for ref, cid in crefs.items():
        c = claims[cid]
        on = [f"{keys[hid]} {d}" for (x, hid), d in links.items() if x == cid and hid in keys]
        lines.append(f"{ref}: [{', '.join(on)}; {c.get('verification')}; design {c.get('design') or 'unknown'}; "
                     f"population {c.get('population') or 'not stated'}] {c['claim']}")
    if not crefs:
        lines.append("(none found in the searched sources)")
    comp, merged = gaps.get("computed") or {}, ((gaps.get("panel") or {}).get("merged") or {})
    lines += ["", "Gaps: " + json.dumps({"grounding_gaps": comp.get("grounding_gaps", []),
                                         "features_unknown_everywhere": comp.get("features_unknown_everywhere", []),
                                         "uncovered_features": comp.get("uncovered_features", []),
                                         "missing_information": [m.get("text") for m in
                                                                 merged.get("missing_information", [])]},
                                        ensure_ascii=False)]
    return Material(text=llm.material("\n".join(lines), kind="synthesis"), claims=crefs, items=krefs,
                    item_texts={f"K{n}": (it["kind"], it["text"]) for n, it in enumerate(items, 1)}, flags=flags,
                    segs={s["seg_id"] for s in segs}, order=[h["key"] for h in hyps], ranked=ranked, outcome=outcome,
                    level=level,
                    ratings={h["key"]: {k: h.get(k) for k in ("kind", "case_fit", "direction")} for h in hyps})


# ---------- checks (B8.24) ----------

def route_ids(s: ReportStatement) -> None:
    """Put every cited ID in the list its prefix says (C claims, K items, F flags, the rest segments): models mix
    them, e.g. several flags in `claim_ids` (1F live check)."""
    ids = list(dict.fromkeys(s.claim_ids + s.item_ids + s.flag_ids + s.seg_ids))
    s.claim_ids = [x for x in ids if re.fullmatch(r"C\d+", x)]
    s.item_ids = [x for x in ids if re.fullmatch(r"K\d+", x)]
    s.flag_ids = [x for x in ids if re.fullmatch(r"F\d+", x)]
    s.seg_ids = [x for x in ids if x not in s.claim_ids + s.item_ids + s.flag_ids]


def route_all(r: Report) -> None:
    for section in SECTIONS:
        for s in getattr(r, section):
            route_ids(s)
    for h in r.hypotheses:
        for section in HYP_SECTIONS:
            for s in getattr(h, section):
                route_ids(s)


_ITEM_STOP = {"with", "from", "that", "this", "have", "been", "when", "which", "such", "more", "than", "some", "also",
              "guideline", "guidelines", "describe", "item", "items", "topic", "topics", "discuss", "doctor", "patient",
              "patients", "person", "recommend", "recommended", "include", "including", "whether", "after", "about"}


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", text.casefold()) if w not in _ITEM_STOP}


def drop_unrelated_items(s: ReportStatement, m: Material) -> int:
    """Remove a cited red flag or management topic that shares no word with the statement (12-10 live: GERD statements
    citing the "blue lips" red flag). Only those kinds, and only while another citation stays: on the kept reports other
    kinds often relate without sharing a word (a history item and the question it asks)."""
    words, dropped = _stems(s.text), 0
    for k in list(s.item_ids):
        kind, text = m.item_texts.get(k, ("", ""))
        if kind in ("red_flag", "management_topic") and not words & _stems(text) and \
                len(s.item_ids) + len(s.claim_ids) + len(s.flag_ids) > 1:
            s.item_ids.remove(k)
            dropped += 1
    return dropped


def statement_problem(s: ReportStatement, section: str, m: Material) -> str | None:
    bad = ([c for c in s.claim_ids if c not in m.claims] + [x for x in s.seg_ids if x not in m.segs] +
           [k for k in s.item_ids if k not in m.items] + [f for f in s.flag_ids if f not in m.flags])
    if bad:
        return f"unknown IDs {', '.join(bad)}"
    if s.kind in ("evidence", "inference") and not s.claim_ids:
        return f"a {s.kind} statement must cite a claim"
    if s.kind == "case_fact" and not s.seg_ids:
        return "a case_fact statement must cite the person's segments"
    if s.kind == "recommendation" and not (s.claim_ids or s.item_ids or s.flag_ids):
        return "a recommendation must cite a claim, a knowledge item or a safety flag"
    if s.kind == "general":
        if section not in GENERAL_OK:
            return "general statements belong only in discuss_with_doctor, self_tracking or missing_information"
        if not s.item_ids:
            return "a general statement must cite a knowledge item"
    return None


def problem_parts(r: Report, m: Material) -> tuple[list[str], list[str]]:
    """(structural problems, statement problems)."""
    structural, statements = [], []
    for section in SECTIONS:
        for i, s in enumerate(getattr(r, section)):
            if p := statement_problem(s, section, m):
                statements.append(f"{section}[{i + 1}]: {p}")
    keys = [h.key for h in r.hypotheses]
    if keys != m.order:
        structural.append(f"hypotheses must be exactly these keys in this order: {', '.join(m.order)}")
    for h in r.hypotheses:
        for section in HYP_SECTIONS:
            for i, s in enumerate(getattr(h, section)):
                if p := statement_problem(s, section, m):
                    statements.append(f"hypotheses[{h.key}].{section}[{i + 1}]: {p}")
    if not r.medical_attention:
        structural.append("medical_attention must not be empty")
    return structural, statements


def problems(r: Report, m: Material) -> list[str]:
    structural, statements = problem_parts(r, m)
    return statements + structural


# A repair costs a whole second report (~40-48k tokens, 1F live check). Code drops failing statements anyway, so the
# first answer is repaired only for structural problems or more than this many failing statements.
REPAIR_MIN_STATEMENT_PROBLEMS = 6


def validator(m: Material):
    """Strict on the first answer for structural problems or many failing statements (one repair), lenient after:
    code then settles what still fails."""
    seen = {"n": 0}

    def check(r: Report) -> None:
        seen["n"] += 1
        route_all(r)
        if seen["n"] > 1:
            return
        structural, statements = problem_parts(r, m)
        if structural or len(statements) >= REPAIR_MIN_STATEMENT_PROBLEMS:
            raise ValueError("; ".join((statements + structural)[:20]))
    return check


def _stored(s: ReportStatement, m: Material) -> dict:
    return {"text": s.text, "kind": s.kind, "claim_ids": [m.claims[c] for c in s.claim_ids],
            "seg_ids": list(s.seg_ids), "item_ids": [m.items[k] for k in s.item_ids], "flag_ids": list(s.flag_ids)}


# "muscle tensing immediately after standing": when to do it makes a topic read as an instruction (both E3.4 readings).
_HOW_TO = re.compile(r",?\s+(?:immediately|right|straight|shortly|just)\s+(?:after|before|on|upon|when)\s+\w+ing"
                     r"(?:\s+up)?\b", re.I)


def topic_only(text: str) -> str:
    return _HOW_TO.sub("", text)


def settle(r: Report, m: Material) -> tuple[dict, dict]:
    """The report with database IDs, every rule met: failing statements dropped, hypotheses in code order."""
    log = {"dropped": 0, "trimmed": 0, "unknown_hypotheses": 0, "missing_hypotheses": 0,
           "medical_attention_fallback": False, "items_unrelated": 0}

    route_all(r)

    def keep(statements, section):
        out = []
        for s in statements:
            if statement_problem(s, section, m):
                log["dropped"] += 1
            elif len(out) >= SECTION_LIMITS.get(section, 99):
                log["trimmed"] += 1
            else:
                log["items_unrelated"] += drop_unrelated_items(s, m)
                text = topic_only(s.text) if section == "discuss_with_doctor" else s.text
                out.append({**_stored(s, m), "text": text[:MAX_TEXT]})
        return out
    data: dict[str, Any] = {section: keep(getattr(r, section), section) for section in SECTIONS}
    given = {}
    for h in r.hypotheses:
        if h.key not in m.order or h.key in given:
            log["unknown_hypotheses"] += 1
            continue
        given[h.key] = {"key": h.key, **{s: keep(getattr(h, s), s) for s in HYP_SECTIONS}}
    data["hypotheses"] = []
    for key in m.order:
        if key not in given:
            log["missing_hypotheses"] += 1
            given[key] = {"key": key, "summary": [{"text": "This explanation was considered; the report draft gave no "
                                                   "summary for it.", "kind": "caveat", "claim_ids": [], "seg_ids": [],
                                                   "item_ids": [], "flag_ids": []}],
                          "evidence_for": [], "evidence_against": []}
        data["hypotheses"].append(given[key])
    if not data["medical_attention"]:
        log["medical_attention_fallback"] = True
        f0 = m.flags["F0"]
        data["medical_attention"] = [{"text": f0["reason"] or "Discuss these symptoms with a qualified clinician.",
                                      "kind": "recommendation", "claim_ids": [], "seg_ids": [], "item_ids": [],
                                      "flag_ids": ["F0"]}]
    data.update({"ranked": m.ranked, "outcome_check": m.outcome, "level": m.level, "order": m.order,
                 "safety_flags": m.flags, "ratings": m.ratings})
    for n, (_, statement) in enumerate(iter_statements(data), 1):
        statement["id"] = f"R{n}"  # stable statement IDs: issues and revisions refer to them
    return data, log


def iter_statements(data: dict):
    """(path, statement) over the report in reading order, e.g. ("hypotheses.noise.summary", {...})."""
    for section in SECTIONS[:3]:
        for s in data.get(section) or []:
            yield section, s
    for h in data.get("hypotheses") or []:
        for section in HYP_SECTIONS:
            for s in h.get(section) or []:
                yield f"hypotheses.{h['key']}.{section}", s
    for section in SECTIONS[3:]:
        for s in data.get(section) or []:
            yield section, s


# ---------- the step ----------

async def run_synthesis(tc) -> Any:
    inv = tc.investigation
    level = (tc.payload or {}).get("level", "full")
    with tc.db.read() as conn:
        m = gather(conn, inv, tc.settings, level=level)
    ctx = tc.services.with_task(task_id=tc.task["id"], step="synthesis", investigation_id=inv["id"])
    res = await ensemble.single(ctx, "synthesis", Report, llm.prompt(SYNTHESIS_VERSION),
                                m.text, prompt_version=SYNTHESIS_VERSION, validate=validator(m))
    data, log = settle(res.value, m)  # type: ignore[arg-type]
    rnd = int(inv["round"])

    def commit(conn: sqlite3.Connection) -> None:
        version = int(conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM reports WHERE investigation_id = ?",
                                   (inv["id"],)).fetchone()["v"]) + 1
        rid = tc.db.insert(conn, "reports", {"investigation_id": inv["id"], "version": version, "kind": "full",
                                             "status": "draft", "draft_data": data})
        for i, key in enumerate(m.order, 1):
            h = conn.execute("SELECT * FROM hypotheses WHERE investigation_id = ? AND key = ?",
                             (inv["id"], key)).fetchone()
            conn.execute("UPDATE hypotheses SET rank_key = ? WHERE id = ?",
                         (scoring.rank_key(_decode(h)) if m.ranked else None, h["id"]))
        tc.db.event(inv["id"], "synthesis", f"r{rnd}", stage="synthesis", conn=conn, data={
            "report_id": rid, "version": version, "level": level, "ranked": m.ranked, "outcome_check": m.outcome,
            "hypotheses": len(m.order), "claims_shown": len(m.claims), "items_shown": len(m.items),
            "statements": sum(len(data[s]) for s in SECTIONS) +
                          sum(len(h[s]) for h in data["hypotheses"] for s in HYP_SECTIONS), **log})
    return commit


def stage(next_stage: str = "critique") -> StageDef:
    """The level is chosen once per round from the tokens left (B17.4): `full`, `compact`, or `record`, which
    skips the writer and goes straight to finalizing."""
    def key(sc: StageContext) -> str:
        return f"synthesis:r{int(sc.inv['round'])}"

    def on_enter(sc: StageContext) -> None:
        if sc.conn.execute("SELECT 1 FROM events WHERE investigation_id = ? AND kind = 'report_level' AND message = ?",
                           (sc.id, key(sc))).fetchone():
            return
        level = budgets.report_level(sc.db, sc.id, sc.settings)
        sc.event("report_level", key(sc), data={"level": level})
        if level != "record":
            sc.queue("synthesis", key(sc), {"level": level}, priority=95)

    def on_complete(sc: StageContext):
        return next_stage if any(t["key"] == key(sc) for t in sc.tasks("synthesis")) else "finalizing"
    return StageDef("synthesis", on_enter=on_enter, on_complete=on_complete)


SYNTHESIS_STEP = StepDef("synthesis", run_synthesis)


# ---------- code checks of the text (B8.25 regexes) ----------

DIAGNOSTIC = re.compile(r"\b(you have|you are suffering from|the diagnosis is|is diagnosed with|definitely caused by)\b",
                        re.I)
ABSENCE = re.compile(r"\b(there is no evidence|no (studies|research|evidence) (exists?|shows?|has|have))\b", re.I)
SEARCHED = re.compile(r"\b(searched|search(ed)? sources|in (the|these) (sources|studies) (we|Helix) (searched|read))\b",
                      re.I)
DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(mg|mcg|µg|g|ml|mL|units?|IU)\b")
IMPERATIVE = re.compile(r"^\s*(take|stop taking|start taking|stop|start|use|apply|increase|decrease|reduce|double|"
                        r"switch to|inject|swallow)\b", re.I)


BEST_FIT = re.compile(r"\b(fits? (?:the |your |this )?(?:\w+ )?best|best (?:fit|match|explanation)|most likely|"
                      r"strongest (?:fit|match))\b", re.I)
GOOD_FIT = re.compile(r"\b((?:good|strong|close|clear) (?:fit|match)|fits? (?:very )?(?:well|closely))\b", re.I)


def fit_overstated(path: str, text: str, data: dict) -> bool:
    """Words of fit that the ratings don't carry (12-11: "fits best" for an explanation with fit unknown)."""
    ratings = data.get("ratings")
    if not ratings:
        return False  # drafts from before synthesis.v4
    if BEST_FIT.search(text):
        listed = [r for r in ratings.values() if r.get("kind") != "red_flag" and scoring.has_evidence(r)]
        if not data.get("ranked") or not any(r.get("case_fit") in ("good", "partial") for r in listed):
            return True
    if path.startswith("hypotheses.") and GOOD_FIT.search(text):
        return (ratings.get(path.split(".")[1]) or {}).get("case_fit") != "good"
    return False


def regex_issues(data: dict) -> list[dict]:
    """Issues found by code in the report text: all critical (PLAN E3.4); dose/instruction and diagnostic language
    are safety issues too."""
    out = []
    for path, s in iter_statements(data):
        text = s.get("text") or ""
        found = []
        if DIAGNOSTIC.search(text):
            found.append(("diagnostic_language", True))
        if ABSENCE.search(text) and not SEARCHED.search(text):
            found.append(("absence_overstatement", False))
        if DOSE.search(text) or IMPERATIVE.search(text):
            found.append(("dose_or_instruction", True))
        if fit_overstated(path, text, data):
            found.append(("certainty_overstatement", False))
        for category, is_safety in found:
            out.append({"statement_id": s.get("id"), "path": path, "category": category, "severity": "critical",
                        "safety": is_safety, "origin": "regex", "note": ""})
    return out


# ---------- revise (B8.26) ----------

REVISE_VERSION = "revise.v2"


def draft_as_report(data: dict, m: Material) -> dict:
    """The stored draft in the writer's terms (C/K/F refs of this material, statement IDs kept)."""
    cback = {cid: ref for ref, cid in m.claims.items()}
    kback = {iid: ref for ref, iid in m.items.items()}

    def local(s: dict) -> dict:
        return {"id": s.get("id"), "text": s["text"], "kind": s["kind"],
                "claim_ids": [cback[c] for c in s.get("claim_ids") or [] if c in cback],
                "seg_ids": s.get("seg_ids") or [], "item_ids": [kback[k] for k in s.get("item_ids") or [] if k in kback],
                "flag_ids": s.get("flag_ids") or []}
    out: dict[str, Any] = {section: [local(s) for s in data.get(section) or []] for section in SECTIONS}
    out["hypotheses"] = [{"key": h["key"], **{x: [local(s) for s in h.get(x) or []] for x in HYP_SECTIONS}}
                         for h in data.get("hypotheses") or []]
    return out


def keep_ids(new: dict, old: dict) -> list[str]:
    """Statements unchanged since the old draft (same place, same text) keep their IDs; the rest get new IDs after
    the old ones. Returns the IDs of new or changed statements."""
    pool: dict[tuple[str, str], list[str]] = {}
    top = 0
    for path, s in iter_statements(old):
        pool.setdefault((path, s["text"]), []).append(s["id"])
        top = max(top, int(str(s["id"]).lstrip("R") or 0))
    changed = []
    for path, s in iter_statements(new):
        ids = pool.get((path, s["text"]))
        if ids:
            s["id"] = ids.pop(0)
        else:
            top += 1
            s["id"] = f"R{top}"
            changed.append(s["id"])
    return changed


async def run_revise(tc) -> Any:
    from .critique import blocking, latest_draft
    inv = tc.investigation
    with tc.db.read() as conn:
        rep = latest_draft(conn, inv["id"])
        m = gather(conn, inv, tc.settings, level=rep["draft_data"].get("level", "full"))
    old = rep["draft_data"]
    open_ = blocking(rep["issues"])
    body = "\n".join([
        "Current draft (statement IDs in `id`):", json.dumps(draft_as_report(old, m), ensure_ascii=False), "",
        "Issues to resolve (critical and major):",
        *[f"- {i['statement_id'] or 'report'}: {i['category']} ({i['severity']}) {i.get('note') or ''}" for i in open_]])
    ctx = tc.services.with_task(task_id=tc.task["id"], step="revise", investigation_id=inv["id"])
    res = await ensemble.single(ctx, "revise", Report, llm.prompt(REVISE_VERSION),
                                m.text + "\n\n" + llm.material(body, kind="revise"), prompt_version=REVISE_VERSION,
                                validate=validator(m))
    data, log = settle(res.value, m)  # type: ignore[arg-type]
    changed = keep_ids(data, old)
    iteration = len(rep["resolutions"]) + 1

    def commit(conn: sqlite3.Connection) -> None:
        row = _decode(conn.execute("SELECT resolutions FROM reports WHERE id = ?", (rep["id"],)).fetchone())
        resolutions = row["resolutions"] + [{"iteration": iteration, "changed": changed, "issues": [
            {k: i.get(k) for k in ("statement_id", "category", "severity", "origin")} for i in open_]}]
        conn.execute("UPDATE reports SET draft_data = ?, resolutions = ? WHERE id = ?",
                     (json.dumps(data), json.dumps(resolutions), rep["id"]))
        tc.db.event(inv["id"], "revise", tc.task["key"], stage="revising", conn=conn, data={
            "report_id": rep["id"], "iteration": iteration, "issues": len(open_), "changed": len(changed), **log})
    return commit


def revising_stage(next_stage: str = "critique") -> StageDef:
    """Review round i sends the draft here; revision i + 1 is queued once (keys follow the round, so the hook is
    safe to run on every advance). A failed revision marks the review incomplete and goes to the final step."""
    from .critique import _final, latest_draft, review_round

    def on_enter(sc: StageContext) -> None:
        rep = latest_draft(sc.conn, sc.id)
        i = review_round(rep)
        reviewed = sc.conn.execute("SELECT 1 FROM events WHERE investigation_id = ? AND kind = 'critique' AND "
                                   "json_extract(data, '$.report_id') = ? AND json_extract(data, '$.round') = ?",
                                   (sc.id, rep["id"], i)).fetchone()
        if reviewed and not any(t["key"] == f"revise:v{rep['version']}i{i + 1}" for t in sc.tasks("revise")):
            sc.queue("revise", f"revise:v{rep['version']}i{i + 1}", {}, priority=95)

    def on_complete(sc: StageContext):
        rep = latest_draft(sc.conn, sc.id)
        i = review_round(rep)
        failed = [t for t in sc.tasks("revise", ("skipped", "failed")) if t["key"] == f"revise:v{rep['version']}i{i + 1}"]
        if failed:
            sc.conn.execute("UPDATE reports SET review_incomplete = 1 WHERE id = ?", (rep["id"],))
            sc.event("revise_failed", data={"report_id": rep["id"], "round": i + 1})
            return _final(sc.settings)
        return next_stage
    return StageDef("revising", on_enter=on_enter, on_complete=on_complete)


REVISE_STEP = StepDef("revise", run_revise, on_fail="skip")
