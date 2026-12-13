"""finalize (PLAN B8.26 end of review, B8.28, B17.5 item 6): code only, no model call.

finalize:v{n}   closes the review of the latest draft (B8.26): a statement still `not_supported` is removed and
                counted once under Known limitations (12-12: no caveat in its place); a critical or safety issue on one statement removes it (also every blocking statement when
                the review is incomplete); minor and major issues go to Known limitations. Publication gates: a
                critical or major safety issue that removing a statement doesn't fix → `safety_stop`; any other
                critical issue that removing a statement doesn't fix → `incomplete` (the record). Otherwise the
                outcome is the code's outcome check (`findings` or `insufficient_evidence`). With no checked draft
                (none written, or a hard stop before its review) the record is built instead.
                Saves the report (`data`, `markdown`, `readiness`, status `final`; a withheld one gets `withheld`),
                supersedes earlier final reports, and queues the `final_report` Note. Events hold counts only.
The stage then completes the investigation with the saved outcome.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from .. import safety_rules as R, scoring
from ..db import _decode, now
from ..pipeline import Complete, StageContext, StageDef, StepDef
from . import safety
from .critique import latest_draft
from .report import DIAGNOSTIC, DOSE, HYP_SECTIONS, IMPERATIVE, SECTIONS, iter_statements

FINALIZE_VERSION = "finalize.v1"
NOTICE = ("**This is an automated research synthesis of published literature, not a medical diagnosis or medical "
          "advice. Discuss it with a qualified clinician.**")
RECORD_BANNER = "Incomplete investigation: no synthesis was produced. Nothing below is a conclusion."
# Issues about something missing: removing a statement can't fix them.
MISSING_CATEGORIES = {"ignored_red_flag", "missing_medical_attention", "missing_population_caveat", "missed_alternative",
                      "missing_information"}
READINESS_FILE = Path(__file__).resolve().parents[3] / "eval" / "results" / "readiness.json"
CATEGORY_WORDS = {"unsupported": "no support in the cited source",
                  "misattributed": "a citation that only partly supports it",
                  "overreach": "wording that goes further than the evidence",
                  "population_mismatch": "evidence from a different population than the person's",
                  "certainty_overstatement": "more certainty than the evidence gives",
                  "causation": "a causal reading of associations"}


# ---------- closing the review (B8.26, B17.5 item 6) ----------

def close_review(data: dict, issues: list[dict], checks: list[dict], *, review_incomplete: bool) -> dict:
    """The draft with the end-of-review rules applied: {data, known_limitations, safety_stop, critical, log}."""
    data = copy.deepcopy(data)
    ids = {s["id"] for _, s in iter_statements(data)}
    not_supported = {c["statement_id"] for c in checks if c.get("verdict") == "not_supported"} & ids
    remove: set[str] = set()
    known, stop_safety, stop_critical = [], [], []
    for i in issues:
        sid = i.get("statement_id")
        if sid and sid not in ids:
            continue
        sev, is_safety = i["severity"], bool(i.get("safety"))
        fixable = bool(sid) and i["category"] not in MISSING_CATEGORIES
        if sev == "critical" or (is_safety and sev == "major"):
            if fixable:
                remove.add(sid)
            elif is_safety:
                stop_safety.append(i)
            else:
                stop_critical.append(i)
        elif fixable and review_incomplete and sev == "major":
            remove.add(sid)
        elif sid in not_supported:
            continue  # removed below and counted under Known limitations
        else:
            known.append(i)
    log = {"replaced": 0, "removed": 0, "medical_attention_fallback": False, "empty_summaries": 0}

    def prune(statements: list[dict]) -> list[dict]:
        out = []
        for s in statements:
            if s["id"] in remove:
                log["removed"] += 1
            elif s["id"] in not_supported:
                log["replaced"] += 1  # removed; one line under Known limitations says how many (12-12)
            else:
                out.append(s)
        return out
    for section in SECTIONS:
        data[section] = prune(data.get(section) or [])
    for h in data.get("hypotheses") or []:
        for section in HYP_SECTIONS:
            h[section] = prune(h.get(section) or [])
        if not h["summary"]:
            log["empty_summaries"] += 1
            h["summary"] = [{"id": None, "text": "This explanation was considered; no checked summary remains.",
                             "kind": "caveat", "claim_ids": [], "seg_ids": [], "item_ids": [], "flag_ids": []}]
    if not data.get("medical_attention"):
        log["medical_attention_fallback"] = True
        f0 = (data.get("safety_flags") or {}).get("F0") or {}
        data["medical_attention"] = [{"id": None, "text": f0.get("reason") or
                                      "Discuss these symptoms with a qualified clinician.", "kind": "recommendation",
                                      "claim_ids": [], "seg_ids": [], "item_ids": [], "flag_ids": ["F0"]}]
    kept = {s["id"] for _, s in iter_statements(data)}
    known = [i for i in known if not i.get("statement_id") or i["statement_id"] in kept]
    return {"data": data, "known_limitations": known, "safety_stop": stop_safety, "critical": stop_critical,
            "log": log}


def checked(conn: sqlite3.Connection, investigation_id: int, report_id: int) -> bool:
    """A draft has passed its checks once its first review (regexes, support check, critics) has completed."""
    return conn.execute("SELECT 1 FROM events WHERE investigation_id = ? AND kind = 'critique' AND "
                        "json_extract(data, '$.report_id') = ?", (investigation_id, report_id)).fetchone() is not None


# ---------- banners ----------

def attention_lines(signs: list[str], unanswered: list[str], level: str | None) -> list[str]:
    """The end of Needs medical attention, all fixed text (12-11 and 12-13 readings): the emergency signs, the safety
    questions still unanswered, and when to go sooner (routine: before the appointment; urgent: if it worsens)."""
    out = ["- **Get medical help straight away** if any of these is there now or starts later:",
           *[f"  - {s}" for s in signs]]
    if unanswered:
        out += ["- **Not answered yet:** if the answer to any of these is yes, get medical help straight away:",
                *[f"  - {q}" for q in unanswered]]
    sooner = {"urgent": R.URGENT_SOONER_LINE, "routine_review": R.SOONER_LINE, "routine": R.SOONER_LINE}.get(level or "")
    if sooner:
        out.append(f"- {sooner}")
    return out


def readiness(systems: list[str], settings: dict | None, path: Path | None = None) -> dict[str, str]:
    """Per body system: `tested`, `limited: evaluated on N cases` or `untested` (B8.28). The labels come from
    `eval/results/readiness.json` ({system: {cases, passed}}, written by eval/readiness.py in M3); without it every
    system is untested."""
    path = path or READINESS_FILE
    table: dict = {}
    if path.exists():
        try:
            table = json.loads(path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            table = {}
    need = int(((settings or {}).get("scope") or {}).get("readiness_min_cases") or 10)
    out = {}
    for system in systems:
        row = table.get(system) or {}
        cases = int(row.get("cases") or 0)
        if cases >= need and row.get("passed"):
            out[system] = "tested"
        elif cases:
            out[system] = f"limited: evaluated on {cases} cases"
        else:
            out[system] = "untested"
    return out


def independence(conn: sqlite3.Connection, investigation_id: int) -> str:
    """`same_model`, `same_family` or `cross_family`: the writer against the final check (or the critics)."""
    def models(steps: tuple[str, ...]) -> set[tuple[str, str]]:
        return {(r["provider"], r["model"]) for r in conn.execute(
            f"SELECT DISTINCT provider, model FROM llm_calls WHERE investigation_id = ? AND status = 'ok' AND step IN "
            f"({','.join('?' * len(steps))})", (investigation_id, *steps))}
    writer = models(("synthesis", "revise"))
    checker = models(("final_check",)) or models(("critic",))
    if not writer or not checker or checker <= writer:
        return "same_model"
    if {p for p, _ in checker} <= {p for p, _ in writer}:
        return "same_family"
    return "cross_family"


INDEPENDENCE_TEXT = {
    "same_model": "The same model wrote and checked this report, so errors it tends to make may not have been caught.",
    "same_family": "Models from one provider wrote and checked this report, so shared errors may not have been caught.",
    "cross_family": "The report was checked by a model from a different provider than the one that wrote it."}


# ---------- what the report rests on ----------

def papers(conn: sqlite3.Connection, investigation_id: int) -> list[dict]:
    return [_decode(r) for r in conn.execute(
        "SELECT r.id AS read_id, r.scope, r.round, c.title, c.authors, c.journal, c.year, c.doi, c.pmid, c.pmcid, "
        "c.source, c.source_id FROM paper_reads r JOIN candidates c ON c.id = r.candidate_id WHERE "
        "r.investigation_id = ? AND r.purpose IN ('research', 'both') AND r.status = 'read' ORDER BY r.id",
        (investigation_id,))]


def facts(conn: sqlite3.Connection, inv: dict, settings: dict) -> dict:
    """Counts and settings for the code paragraph and the research log (no model text)."""
    iid = inv["id"]
    one = lambda sql, *a: conn.execute(sql, (iid, *a)).fetchone()[0]  # noqa: E731
    sources = [r[0] for r in conn.execute("SELECT DISTINCT source FROM research_queries WHERE investigation_id = ? AND "
                                          "purpose = 'research' AND status != 'dropped' ORDER BY source", (iid,))]
    scopes = {r[0] or "unknown": r[1] for r in conn.execute(
        "SELECT scope, COUNT(*) FROM paper_reads WHERE investigation_id = ? AND purpose IN ('research','both') AND "
        "status = 'read' GROUP BY scope", (iid,))}
    gaps = conn.execute("SELECT computed, decision, reason, round FROM gap_reports WHERE investigation_id = ? "
                        "ORDER BY round DESC LIMIT 1", (iid,)).fetchone()
    gaps = _decode(gaps) if gaps else {}
    votes = {f"{r[0]}:{r[1]}": r[2] for r in conn.execute(
        "SELECT v.stage, v.verdict, COUNT(*) FROM claim_votes v JOIN evidence_claims c ON c.id = v.claim_id WHERE "
        "c.investigation_id = ? GROUP BY v.stage, v.verdict ORDER BY v.stage, v.verdict", (iid,))}
    overlap = one("SELECT COUNT(*) FROM (SELECT study_id FROM study_members m JOIN studies s ON s.id = m.study_id "
                  "WHERE s.investigation_id = ? GROUP BY study_id HAVING COUNT(*) > 1)")
    budget_skips = one("SELECT COUNT(*) FROM research_tasks WHERE investigation_id = ? AND status = 'skipped' AND "
                       "skip_reason LIKE 'budget:%'")
    filters = settings.get("filters") or {}
    return {
        "sources": sources,
        "queries": one("SELECT COUNT(*) FROM research_queries WHERE investigation_id = ? AND purpose = 'research'"),
        "screened": one("SELECT COUNT(*) FROM screenings s JOIN candidates c ON c.id = s.candidate_id WHERE "
                        "c.investigation_id = ? AND s.votes != '[]'"),
        "scopes": scopes, "papers_read": sum(scopes.values()),
        "claims": one("SELECT COUNT(*) FROM evidence_claims WHERE investigation_id = ? AND status = 'active'"),
        "grounding_gaps": (gaps.get("computed") or {}).get("grounding_gaps") or [],
        "disagreements": one("SELECT COUNT(*) FROM knowledge_items WHERE investigation_id = ? AND status = 'active' AND "
                             "json_extract(attributes, '$.disagreement') IS NOT NULL"),
        "rounds": int(inv.get("round") or 1), "gaps_decision": gaps.get("decision"), "gaps_reason": gaps.get("reason"),
        "stop_reason": inv.get("stop_reason"), "votes": votes, "overlapping_studies": overlap,
        "budget_skips": budget_skips, "languages": filters.get("languages") or [],
        "year_from": filters.get("year_from"), "year_to": filters.get("year_to"),
        "tokens": one("SELECT COALESCE(SUM(input_tokens), 0) + COALESCE(SUM(output_tokens), 0) FROM llm_calls WHERE "
                      "investigation_id = ? AND cached = 0"),
    }


# ---------- Markdown (B8.28) ----------

class Refs:
    """Footnotes for cited claims and knowledge items, numbered in reading order."""

    def __init__(self, claims: dict[int, dict], items: dict[int, dict], bib: dict[int, int]):
        self.claims, self.items, self.bib = claims, items, bib
        self.order: list[tuple[str, int]] = []
        self.notes: dict[str, str] = {}  # statement id → review note shown after it (`review_notes`)

    def mark(self, s: dict) -> str:
        out = []
        for kind, ids in (("C", s.get("claim_ids") or []), ("K", s.get("item_ids") or [])):
            for x in ids:
                key = (kind, x)
                if key not in self.order:
                    self.order.append(key)
                out.append(f"[^{self.order.index(key) + 1}]")
        return "".join(out)

    def lines(self) -> list[str]:
        out = []
        for n, (kind, x) in enumerate(self.order, 1):
            if kind == "C":
                c = self.claims.get(x) or {}
                pages = f", p. {_pages(c.get('pages'))}" if c.get("pages") else ""
                ref = f"Paper {self.bib[c['read_id']]}" if c.get("read_id") in self.bib else "A paper read"
                out.append(f"[^{n}]: {ref}{pages}: “{(c.get('quote') or '').strip()}”")
            else:
                it = self.items.get(x) or {}
                out.append(f"[^{n}]: Clinical knowledge ({it.get('origin', 'guideline')}, {it.get('trust', '')}): "
                           f"{it.get('text', '')}")
        return out


def _pages(pages: Any) -> str:
    if isinstance(pages, (list, tuple)):
        return "–".join(str(x) for x in pages[:2])
    return str(pages)


# A treatment topic for a special population carries its caveat (synthesis.v4 asks for it; code makes sure, 12-12).
POPULATION_CAVEATS = {
    "pregnancy": "In pregnancy, whether this is suitable is a question for the prenatal team.",
    "child": "For a child, whether this is suitable is a question for the child's doctor.",
    "infant": "For a baby, whether this is suitable is a question for the baby's doctor.",
}
POPULATION_WORDS = re.compile(r"pregnan|prenatal|obstetric|\bchild|paediatric|pediatric|\bbaby|\binfant", re.I)
TREATMENT_WORDS = re.compile(r"treatment|medicin|medication|\bdrugs?\b|surg|procedure|endoscop|therap|operation",
                             re.I)


def with_population_caveats(statements: list[dict], pops: list[str]) -> list[dict]:
    caveat = next((POPULATION_CAVEATS[p] for p in pops if p in POPULATION_CAVEATS), None)
    if not caveat:
        return statements
    return [{**s, "text": f"{s['text'].rstrip()} {caveat}"}
            if TREATMENT_WORDS.search(s["text"]) and not POPULATION_WORDS.search(s["text"]) else s
            for s in statements]


def review_notes(known: list[dict]) -> dict[str, str]:
    """{statement id: note} for the major issues left on a statement, so the reader sees which one it is (your note of
    12-12); minor issues stay only in Known limitations."""
    words: dict[str, list[str]] = {}
    for i in known:
        sid = i.get("statement_id")
        if sid and i["severity"] == "major":
            what = CATEGORY_WORDS.get(i["category"], i["category"].replace("_", " "))
            if what not in words.setdefault(sid, []):
                words[sid].append(what)
    return {sid: f"*(Review note: {'; '.join(w)}.)*" for sid, w in words.items()}


def _bullets(statements: list[dict], refs: Refs) -> list[str]:
    return [f"- {s['text']}{refs.mark(s)}" + (f" {refs.notes[s['id']]}" if s.get("id") in refs.notes else "")
            for s in statements]


def _paper(p: dict) -> str:
    authors = p.get("authors") or []
    who = (authors[0] + (" et al." if len(authors) > 1 else "")) if authors else "Unknown authors"
    ids = "; ".join(x for x in (f"doi:{p['doi']}" if p.get("doi") else "", f"PMID {p['pmid']}" if p.get("pmid") else "")
                    if x)
    reach = {"full": "full text", "partial": "partial text", "abstract_only": "abstract only"}.get(p.get("scope"),
                                                                                                   "unknown reach")
    title = (p.get("title") or "Untitled").strip().rstrip(".")
    journal = (p.get("journal") or "").strip().rstrip(".")
    return f"{who} ({p.get('year') or 'n.d.'}). {title}. {journal + '. ' if journal else ''}{ids + ' ' if ids else ''}"            f"({reach})."


SECTION_WORDS = {"plain_summary": "In plain words", "case_summary": "Case summary",
                 "medical_attention": "Needs medical attention", "hypotheses": "Possible explanations",
                 "unexplained": "Not yet explained", "missing_information": "Missing information",
                 "discuss_with_doctor": "To discuss with a doctor", "self_tracking": "What you could track",
                 "confidence_uncertainty": "Confidence, uncertainty and limitations"}


def known_lines(known: list[dict], data: dict) -> list[str]:
    """One line per kind of issue and severity, with the sections it was found in (major first). Reviewer notes
    are left out: they quote internal IDs."""
    where = {s["id"]: path.split(".")[0] for path, s in iter_statements(data)}
    groups: dict[tuple[str, str], list[str]] = {}
    for i in known:
        place = SECTION_WORDS.get(where.get(i.get("statement_id")), "the report as a whole")
        groups.setdefault((i["severity"], i["category"]), []).append(place)
    out = []
    for (sev, cat), places in sorted(groups.items(), key=lambda kv: (kv[0][0] != "major", kv[0][1])):
        what = CATEGORY_WORDS.get(cat, cat.replace("_", " "))
        n = len(places)
        out.append(f"- {n} {'statement' if n == 1 else 'statements'} with {what} ({sev}), in "
                   f"{', '.join(sorted(set(places)))}.")
    return out


def code_paragraph(f: dict, indep: str) -> str:
    full, partial, abstract = (f["scopes"].get(k, 0) for k in ("full", "partial", "abstract_only"))
    parts = [
        f"Sources searched: {', '.join(f['sources']) or 'none'} ({f['queries']} queries, {f['screened']} abstracts "
        f"screened).",
        f"Full-text reach: {f['papers_read']} papers read, {full} in full text, {partial} in part and {abstract} from "
        f"the abstract only.",
        ("Grounding gaps: no guideline grounding was found for " + ", ".join(f["grounding_gaps"]) + "."
         if f["grounding_gaps"] else "Grounding gaps: none."),
        (f"Guideline disagreements: {f['disagreements']} knowledge items record disagreement between guidelines."
         if f["disagreements"] else "Guideline disagreements: none recorded."),
        "Guidelines outside the searched sources were not searched.",
        "Figures and tables shown as images were not read.",
        "Filters: " + (f"languages {', '.join(f['languages'])}" if f["languages"] else "no language filter") +
        (f"; years {f['year_from'] or '…'}–{f['year_to'] or '…'}" if f["year_from"] or f["year_to"] else "") + ".",
        f"Rounds: {f['rounds']}; the research stopped because "
        f"{f['stop_reason'] or f['gaps_reason'] or 'the gaps step found nothing new worth another round'}.",
        (f"Study overlap: {f['overlapping_studies']} studies were reported in more than one paper and were counted "
         f"once." if f["overlapping_studies"] else "Study overlap: none found among the papers read."),
        "Models extracted and checked the claims against the papers' own sentences; a person did not.",
        INDEPENDENCE_TEXT[indep]]
    return " ".join(parts)


def banners(inv: dict, outcome: str, data: dict | None, ready: dict[str, str], clearance: dict, indep: str | None,
            review_incomplete: bool, budget_cut: bool) -> list[str]:
    out = []
    out.append({"findings": "Outcome: findings. The searched literature gave enough evidence to compare explanations.",
                "insufficient_evidence": "Outcome: insufficient evidence. The searched literature did not give enough "
                                         "evidence to rank explanations; they are listed as considered.",
                "incomplete": "Outcome: incomplete.",
                "safety_stop": "Outcome: stopped for safety."}[outcome])
    level = ((data or {}).get("safety_flags") or {}).get("F0", {}).get("level") or inv.get("safety_level")
    if level and level != "routine":
        out.append(f"Safety: the safety review rated this case {level.replace('_', ' ')}; see Needs medical attention "
                   f"first.")
    for system, label in ready.items():
        out.append(f"Readiness for {system}: {label}.")
    if any(label != "tested" for label in ready.values()):
        out.append("Experimental area: Helix has not yet been evaluated enough for this kind of problem.")
    pops = inv.get("special_populations") or []
    if pops:
        out.append(f"Special populations: {', '.join(pops)}. Much of the evidence comes from other groups.")
    if review_incomplete:
        out.append("Review incomplete: a review step failed; statements with open issues were removed.")
    if indep:
        out.append(f"Independence: {indep.replace('_', ' ')}. {INDEPENDENCE_TEXT[indep]}")
    if (data or {}).get("level") == "compact":
        out.append("Compact report: the token budget left room only for a shorter, checked report.")
    if budget_cut:
        out.append("Research cut by the token budget: some planned searching or reading was not done.")
    if clearance.get("state") == "unresolved":
        out.append("Unresolved safety questions: some questions that rule out an emergency are unanswered, so the "
                   "explanations are not ranked.")
    return [f"> {b}" for b in out]


def emergency_explanation(conn: sqlite3.Connection, investigation_id: int) -> str:
    """The panel's explanation from the latest emergency review (safety.panel.v2), or ""."""
    row = conn.execute("SELECT panel FROM safety_reviews WHERE investigation_id = ? AND level = 'emergency' "
                       "ORDER BY id DESC LIMIT 1", (investigation_id,)).fetchone()
    panel = _decode(row)["panel"] if row else None
    return ((panel or {}).get("explanation") or "").strip()


def emergency_lead(inv: dict, explanation: str = "") -> list[str]:
    """A case rated emergency that you chose to continue opens with the fixed emergency text (decisions.md
    2026-12-04); the case page shows it as a red box."""
    if inv.get("safety_level") != "emergency":
        return []
    out = [f"> **Emergency.** {safety.R.TEMPLATES['emergency']}", ">"]
    if explanation:
        out += [f"> {explanation}", ">"]
    return out + ["> The safety review rated this case an emergency; you chose to continue the research. Nothing "
                  "below replaces urgent medical care.", ""]


NO_SUMMARY = ("- The drafted summary was left out, because the study it cited did not back it. The ratings above come from "
              "all the claims; see Evidence for and against.")


def rule_out_lines(red: list[dict]) -> list[str]:
    """For every serious cause the plan wants ruled out: what would help tell (the plan's discriminators)."""
    out = []
    for h in red:
        what = [d.strip().rstrip(".") for d in h.get("discriminators") or []
                if d.strip() and not (DOSE.search(d) or IMPERATIVE.search(d) or DIAGNOSTIC.search(d))]
        if what:
            out.append(f"- To help rule out **{h['title']}**, a doctor can ask about or check: {'; '.join(what)}. "
                       f"(From the research plan, not from a cited paper.)")
    return out


def render_report(conn: sqlite3.Connection, inv: dict, settings: dict, closed: dict, outcome: str, *,
                  review_incomplete: bool, budget_cut: bool, ready: dict[str, str]) -> str:
    data, iid = closed["data"], inv["id"]
    hyps = {r["key"]: _decode(r) for r in conn.execute("SELECT * FROM hypotheses WHERE investigation_id = ?", (iid,))}
    cited_c = {c for _, s in iter_statements(data) for c in s.get("claim_ids") or []}
    cited_k = {k for _, s in iter_statements(data) for k in s.get("item_ids") or []}
    claims = {r["id"]: _decode(r) for r in conn.execute(
        f"SELECT * FROM evidence_claims WHERE id IN ({','.join('?' * len(cited_c))})", sorted(cited_c))} if cited_c else {}
    items = {r["id"]: _decode(r) for r in conn.execute(
        f"SELECT * FROM knowledge_items WHERE id IN ({','.join('?' * len(cited_k))})", sorted(cited_k))} if cited_k else {}
    read = papers(conn, iid)
    bib = {p["read_id"]: n for n, p in enumerate(read, 1)}
    refs = Refs(claims, items, bib)
    refs.notes = review_notes(closed["known_limitations"])
    f = facts(conn, inv, settings)
    indep = independence(conn, iid)
    clearance = safety.latest_clearance(conn, iid)
    ranked = bool(data.get("ranked"))

    md = ["# Research report", "", *emergency_lead(inv, emergency_explanation(conn, iid)), NOTICE, "",
          *banners(inv, outcome, data, ready, clearance, indep, review_incomplete, budget_cut), "",
          "## In plain words", *_bullets(data["plain_summary"], refs), "",
          "## Case summary", *_bullets(data["case_summary"], refs), "",
          "## Needs medical attention", *_bullets(data["medical_attention"], refs)]
    red = [h for h in data["hypotheses"] if (hyps.get(h["key"]) or {}).get("kind") == "red_flag"]
    rest = [h for h in data["hypotheses"] if h not in red]
    for h in red:
        md += [f"- **{hyps[h['key']]['title']}** (to rule out): " + " ".join(s["text"] + refs.mark(s)
                                                                           for s in h["summary"])]
    level = (conn.execute("SELECT level FROM safety_reviews WHERE investigation_id = ? ORDER BY id DESC LIMIT 1",
                          (iid,)).fetchone() or [None])[0]
    md += attention_lines(safety.emergency_signs(conn, inv), safety.unanswered_signs(conn, iid), level)
    md += ["", "## Possible explanations" + ("" if ranked else " (considered, not ranked)")]
    if not ranked:
        md.append("Some questions that rule out an emergency are unanswered, so these explanations are listed "
                  "alphabetically." if clearance.get("state") == "unresolved" else
                  "The evidence found is not enough to rank these explanations, so they are listed alphabetically.")
    if ranked:  # an explanation the sources don't support is listed, never ranked
        rest = sorted(rest, key=lambda h: not scoring.has_evidence(hyps.get(h["key"]) or {}))
    apart = False
    for n, h in enumerate(rest, 1):
        row = hyps.get(h["key"]) or {}
        numbered = ranked and scoring.has_evidence(row)
        if ranked and not numbered and not apart:
            apart = True
            md += ["", "**Also considered, not ranked:** the searched sources didn't give support for these."]
        md += ["", f"### {f'{n}. ' if numbered else ''}{row.get('title') or h['key']}",
               f"- Fit to your case: {row.get('case_fit') or 'unknown'}",
               f"- What the literature says: {row.get('direction') or 'insufficient'}",
               f"- Certainty of that evidence: {(row.get('certainty') or 'none').replace('_', ' ')}",
               *([NO_SUMMARY] if h["summary"] and all(s.get("replaced") for s in h["summary"])
                 else _bullets(h["summary"], refs))]
    md += ["", "## Evidence for and against",
           f"Coverage: {f['papers_read']} papers read ({f['scopes'].get('full', 0)} in full text), {f['claims']} "
           f"checked claims."]
    for h in data["hypotheses"]:
        if not (h["evidence_for"] or h["evidence_against"]):
            continue
        md += ["", f"### {(hyps.get(h['key']) or {}).get('title') or h['key']}"]
        if h["evidence_for"]:
            md += ["For:", *_bullets(h["evidence_for"], refs)]
        if h["evidence_against"]:
            md += ["Against:", *_bullets(h["evidence_against"], refs)]
    for title, section in (("Not yet explained", "unexplained"), ("Missing information", "missing_information"),
                           ("To discuss with a doctor", "discuss_with_doctor"),
                           ("What you could track", "self_tracking")):
        extra = rule_out_lines([hyps[h["key"]] for h in red]) if section == "discuss_with_doctor" else []
        rows = (with_population_caveats(data[section], inv.get("special_populations") or [])
                if section == "discuss_with_doctor" else data[section])
        md += ["", f"## {title}", *((_bullets(rows, refs) + extra) or ["- Nothing to add."])]
    md += ["", "## Confidence, uncertainty and limitations", code_paragraph(f, indep), "",
           *_bullets(data["confidence_uncertainty"], refs)]
    dropped = closed["log"]["replaced"]
    if closed["known_limitations"] or dropped:
        md += ["", "### Known limitations",
               *([f"- {dropped} {'statement was' if dropped == 1 else 'statements were'} left out because the "
                  f"source {'it' if dropped == 1 else 'they'} cited did not support {'it' if dropped == 1 else 'them'}."]
                 if dropped else []),
               *known_lines(closed["known_limitations"], data)]
    md += ["", "## Bibliography", *([f"{n}. {_paper(p)}" for n, p in enumerate(read, 1)] or ["No papers were read."])]
    votes = ", ".join(f"{k.replace(':', ' ')} {v}" for k, v in f["votes"].items()) or "none"
    md += ["", "## Research log",
           f"- Rounds: {f['rounds']}; queries: {f['queries']}; abstracts screened: {f['screened']}; papers read: "
           f"{f['papers_read']}; claims kept: {f['claims']}.",
           f"- Verification votes: {votes}.",
           f"- Report review: {len((closed.get('review') or {}).get('resolutions') or [])} revision(s); "
           f"{closed['log']['replaced']} unsupported statement(s) left out, {closed['log']['removed']} "
           f"removed.",
           f"- Tokens used: {f['tokens']:,}." + (f" Tasks skipped by the token budget: {f['budget_skips']}."
                                                 if f["budget_skips"] else "")]
    if refs.order:
        md += ["", "## Footnotes", *refs.lines()]
    return "\n".join(md).strip() + "\n"


def render_record(conn: sqlite3.Connection, inv: dict, settings: dict, why: str, ready: dict[str, str]) -> str:
    """B8.28 "The record": stored data only; no ratings, no ranking."""
    iid = inv["id"]
    f = facts(conn, inv, settings)
    clearance = safety.latest_clearance(conn, iid)
    found = safety.current_brief(conn, iid)
    brief = found[1] if found else None
    md = ["# Investigation record", "", NOTICE, "", f"> {RECORD_BANNER}",
          *banners(inv, "incomplete", None, ready, clearance, None, False, f["budget_skips"] > 0)[1:], "",
          f"Why it stopped: {why}", "", "## Case brief"]
    if brief:
        md += [f"- {k.replace('_', ' ')}: {v}" for k, v in brief.model_dump(exclude_none=True).items()
               if isinstance(v, (str, int, float)) or (isinstance(v, list) and v and all(isinstance(x, str) for x in v))]
    else:
        md.append("- No brief.")
    review = conn.execute("SELECT level, recommendation FROM safety_reviews WHERE investigation_id = ? ORDER BY id DESC "
                          "LIMIT 1", (iid,)).fetchone()
    md += ["", "## Safety", f"- Level: {review['level'] if review else 'not reviewed'}."]
    if review and review["recommendation"]:
        md.append(f"- {review['recommendation']}")
    items = conn.execute("SELECT kind, text, trust FROM knowledge_items WHERE investigation_id = ? AND version = ? AND "
                         "status = 'active' ORDER BY kind, id", (iid, int(inv.get("knowledge_version") or 0))).fetchall()
    md += ["", "## Knowledge used", *([f"- [{r['kind']}, {r['trust']}] {r['text']}" for r in items] or ["- None."])]
    md += ["", "## Explanations considered (alphabetical; evidence counts only)"]
    for h in conn.execute("SELECT h.title, SUM(l.direction = 'supports') AS s, SUM(l.direction = 'contradicts') AS c "
                          "FROM hypotheses h LEFT JOIN claim_links l ON l.hypothesis_id = h.id WHERE "
                          "h.investigation_id = ? AND h.status = 'active' GROUP BY h.id ORDER BY h.title", (iid,)):
        md.append(f"- {h['title']}: {h['s'] or 0} claims for, {h['c'] or 0} against.")
    md += ["", "## Queries", *([f"- {r['source']}: {r['query']}" for r in conn.execute(
        "SELECT source, query FROM research_queries WHERE investigation_id = ? AND purpose = 'research' ORDER BY id",
        (iid,))] or ["- None."])]
    read = papers(conn, iid)
    md += ["", "## Papers read", *([f"{n}. {_paper(p)}" for n, p in enumerate(read, 1)] or ["No papers were read."])]
    bib = {p["read_id"]: n for n, p in enumerate(read, 1)}
    md += ["", "## Claims with quotes"]
    rows = [_decode(r) for r in conn.execute("SELECT claim, quote, read_id, pages FROM evidence_claims WHERE "
                                             "investigation_id = ? AND status = 'active' ORDER BY id", (iid,))]
    md += [f"- {r['claim']} [{bib.get(r['read_id'], '?')}{', p. ' + _pages(r['pages']) if r['pages'] else ''}]: "
           f"“{r['quote']}”" for r in rows] or ["- None."]
    return "\n".join(md).strip() + "\n"


def render_withheld(conn: sqlite3.Connection, inv: dict, stops: list[dict]) -> str:
    """outcome `safety_stop`: the report is withheld; the person gets the safety report (B17.5 item 6)."""
    iid = inv["id"]
    found = safety.current_brief(conn, iid)
    review = safety.review_for(conn, iid, found[0], int(inv["knowledge_version"])) if found else None
    md = ["# Research report withheld", "", NOTICE, "",
          "> Outcome: stopped for safety. A safety problem in the drafted report could not be resolved, so the report "
          "is not shown. Please discuss your symptoms with a qualified clinician.", "",
          "Unresolved: " + ", ".join(sorted({i["category"].replace("_", " ") for i in stops})) + ".", ""]
    if review:
        md.append(safety.safety_report(safety.segments(conn, iid), review)[0])
    return "\n".join(md).strip() + "\n"


# ---------- the step ----------

async def run_finalize(tc) -> Any:
    inv = tc.investigation
    settings = tc.settings or {}

    def commit(conn: sqlite3.Connection) -> None:
        iid = inv["id"]
        rep = latest_draft(conn, iid)
        ready = readiness(list(inv.get("systems") or []), settings)
        budget_cut = conn.execute("SELECT 1 FROM research_tasks WHERE investigation_id = ? AND status = 'skipped' AND "
                                  "skip_reason LIKE 'budget:%' LIMIT 1", (iid,)).fetchone() is not None \
            or bool(inv.get("stop_reason"))
        version = int(conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM reports WHERE investigation_id = ?",
                                   (iid,)).fetchone()["v"])
        why, closed = None, None
        if rep is None:
            why = inv.get("stop_reason") or "no report draft was written"
        elif not checked(conn, iid, rep["id"]):
            why = inv.get("stop_reason") or "the report draft was not checked"
        else:
            closed = close_review(rep["draft_data"], rep["issues"], rep["support_checks"],
                                  review_incomplete=bool(rep["review_incomplete"]))
            closed["review"] = rep
            if closed["critical"] and not closed["safety_stop"]:
                why = "a critical problem in the report draft could not be resolved"
        stats: dict[str, Any] = {"version": FINALIZE_VERSION}
        if why is not None:
            outcome, kind, status, rid = "incomplete", "record", "final", None
            markdown = render_record(conn, inv, settings, why, ready)
            stats.update({"critical": len(closed["critical"]) if closed else 0})
            data = {"outcome": outcome, "why": why, "readiness": ready}
        elif closed["safety_stop"]:
            outcome, kind, status, rid = "safety_stop", "full", "withheld", rep["id"]
            markdown = render_withheld(conn, inv, closed["safety_stop"])
            data = {**closed["data"], "outcome": outcome, "known_limitations": closed["known_limitations"],
                    "unresolved_safety": closed["safety_stop"]}
            stats.update({"safety": len(closed["safety_stop"])})
        else:
            outcome = "insufficient_evidence" if rep["draft_data"].get("outcome_check") == "insufficient_evidence" \
                else "findings"
            kind, status, rid = "full", "final", rep["id"]
            markdown = render_report(conn, inv, settings, closed, outcome,
                                     review_incomplete=bool(rep["review_incomplete"]), budget_cut=budget_cut,
                                     ready=ready)
            data = {**closed["data"], "outcome": outcome, "known_limitations": closed["known_limitations"]}
        if closed:
            stats.update({**closed["log"], "known_limitations": len(closed["known_limitations"])})
        conn.execute("UPDATE reports SET status = 'superseded' WHERE investigation_id = ? AND status = 'final'", (iid,))
        if rid is None:
            version += 1
            rid = tc.db.insert(conn, "reports", {"investigation_id": iid, "version": version, "kind": kind,
                                                 "status": status, "data": data, "markdown": markdown,
                                                 "readiness": ready})
        else:
            version = rep["version"]
            conn.execute("UPDATE reports SET status = ?, data = ?, markdown = ?, readiness = ? WHERE id = ?",
                         (status, json.dumps(data), markdown, json.dumps(ready), rid))
        tc.db.insert(conn, "note_outbox", {"investigation_id": iid, "kind": "final_report",
                                           "artifact_key": f"report:v{version}", "created_at": now()}, or_ignore=True)
        tc.db.event(iid, "finalize", outcome, stage="finalizing", conn=conn, data={
            "report_id": rid, "kind": kind, "outcome": outcome, "level": (data.get("level") or "record"), **stats})
    return commit


def final_outcome(conn: sqlite3.Connection, investigation_id: int) -> tuple[str, str]:
    row = conn.execute("SELECT data FROM events WHERE investigation_id = ? AND kind = 'finalize' ORDER BY id DESC "
                       "LIMIT 1", (investigation_id,)).fetchone()
    if row is None:
        return "incomplete", "finalize did not run"
    data = _decode(row)["data"]
    return data["outcome"], f"Report finalized ({data['kind']}, level {data['level']})."


def stage() -> StageDef:
    def on_enter(sc: StageContext) -> None:
        rep = latest_draft(sc.conn, sc.id)
        tag = f"v{rep['version']}" if rep else "v0"
        sc.queue("finalize", f"finalize:{tag}:s{sc.inv['segment_no']}", priority=0)

    def on_complete(sc: StageContext):
        return Complete(*final_outcome(sc.conn, sc.id))
    return StageDef("finalizing", on_enter=on_enter, on_complete=on_complete)


STEP = StepDef("finalize", run_finalize, code_step=True)
