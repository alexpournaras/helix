"""safety (PLAN B8.2), safety_finalize (B8.3) and the B4 safety rule.

safety: rules (code) → panel (A + B) → combined review. The level is the most cautious of the rule level,
every panel level and every guideline red flag that fires; the panel can't lower it. Unknown rules,
unknown guideline red flags and the panel's rule-out questions become questions with priority 0.
A crisis rule is recorded the moment the stage is entered (before the panel), so the UI can show crisis
resources at once.

Safety clearance (PLAN B17.5 item 11, task 1R.7), saved in `panel.clearance` of every review: `emergency`,
`unresolved` (a rule-out question of an emergency-level rule or guideline red flag is still unknown), `urgent`, or
`passed`. An unknown is never treated as ruled out. With `unresolved`, the report withholds the ranking
(`ranking_allowed`) and leads with what remains unknown; unknown urgent-level items only add a banner.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from .. import brief as B, ensemble, llm, safety_rules as R
from ..db import _decode, now
from ..pipeline import Complete, StageContext, StageDef, StepDef, Wait
from ..schemas import CaseBrief, SafetyReview
from . import intake

PANEL_VERSION = "safety.panel.v4"  # v4 (12-11): beside the core question; v3: same-day timing, question levels
# Every case is asked the emergency signs once, in fixed words (12-11 reading: breathlessness and black stools were
# never asked, because the panel chose other questions).
CORE_KEY = "ruleout.core.emergency_signs"
CORE_QUESTION = ("Do you have any of these now, or have you had them since this began: chest pain, sudden trouble "
                 "breathing, fainting, new weakness on one side or trouble speaking, new confusion, black or bloody "
                 "stools, or vomiting blood?")
OWN_PREFIXES = ("ruleout.panel.", "ruleout.core.")  # the questions Helix itself asks, not a rule or a guideline item
URGENCY_LEVEL = {"emergency": "emergency", "urgent": "urgent", "routine": "routine_review",
                 "routine_review": "routine_review"}
STATE_ORDER = ("not_applicable", "unknown", "fires")
DEFAULTS = {"allow_continue_after_urgent": True, "allow_continue_after_emergency": True,
            "allow_continue_after_crisis": False}


# ---------- inputs ----------

def segments(conn: sqlite3.Connection, investigation_id: int) -> list[dict]:
    """Every user segment (problem, answers, follow-ups), in a stable order."""
    rows = conn.execute("SELECT seg_id, origin, text, text_en FROM user_segments WHERE investigation_id = ?",
                        (investigation_id,)).fetchall()
    order = {"problem": 0, "answer": 1, "followup": 2, "note": 3}

    def key(r):
        digits = "".join(ch for ch in r["seg_id"] if ch.isdigit())
        return (order.get(r["origin"], 9), int(digits or 0), r["seg_id"])
    return [dict(r) for r in sorted(rows, key=key)]


def person_text(seg: dict) -> str:
    """What the person wrote. An answer segment is "Q: … A: …": only the answer is theirs. The question's words
    ("Could you be pregnant?") must never trigger a rule."""
    text = seg["text_en"] or seg["text"]
    if seg.get("origin") == "answer" and " A: " in text:
        return text.split(" A: ", 1)[1]
    return text


def english(segs: list[dict]) -> list[tuple[str, str]]:
    """(seg_id, English text) for the rules: the person's own words only."""
    return [(s["seg_id"], person_text(s)) for s in segs]


def mesh_uis(inv: dict) -> list[str]:
    return [m["ui"] for c in inv.get("complaints") or [] for m in c.get("mesh") or []]


def guideline_red_flags(conn: sqlite3.Connection, investigation_id: int, knowledge_version: int,
                        populations: list[str] | None = None) -> list[dict]:
    """Active guideline red flags at knowledge version ≤ k, for everyone or for one of the case's populations."""
    allowed = {"all", *(populations or [])}
    rows = conn.execute(
        "SELECT * FROM knowledge_items WHERE investigation_id = ? AND kind = 'red_flag' AND origin = 'guideline' "
        "AND status = 'active' AND version <= ? ORDER BY id", (investigation_id, knowledge_version)).fetchall()
    out = []
    for r in rows:
        item = _decode(r)
        attrs = item.get("attributes") or {}
        if (item.get("population") or "all") not in allowed:
            continue
        out.append({"ref": f"K{item['id']}", "id": item["id"], "text": item["text"],
                    "features": attrs.get("features") or [], "question": (attrs.get("question") or "").strip(),
                    "level": URGENCY_LEVEL.get(attrs.get("urgency"), "urgent"),
                    "population": item.get("population") or "all"})
    return out


def review_for(conn: sqlite3.Connection, investigation_id: int, brief_version: int, kv: int) -> dict | None:
    row = conn.execute("SELECT * FROM safety_reviews WHERE investigation_id = ? AND brief_version = ? AND "
                       "knowledge_version = ?", (investigation_id, brief_version, kv)).fetchone()
    return _decode(row) if row else None


def current_brief(conn: sqlite3.Connection, investigation_id: int) -> tuple[int, CaseBrief] | None:
    row = intake.latest_brief(conn, investigation_id)
    if row is None:
        return None
    data = row["data"] if isinstance(row["data"], dict) else json.loads(row["data"])
    return int(row["version"]), B.complete_features(CaseBrief.model_validate(data))


# ---------- the step ----------

def asked_rule_outs(conn: sqlite3.Connection, investigation_id: int) -> list[dict]:
    """The safety questions saved by earlier reviews of this investigation (key, text, status, why), with the level
    the panel gave each of its own."""
    levels: dict[str, str] = {CORE_KEY: "emergency"}
    for r in conn.execute("SELECT panel FROM safety_reviews WHERE investigation_id = ? ORDER BY id",
                          (investigation_id,)):
        levels.update((_decode(r)["panel"] or {}).get("question_levels") or {})
    return [{**dict(r), "level": levels.get(r["key"])} for r in conn.execute(
        "SELECT key, text, status, why FROM clarifying_questions WHERE investigation_id = ? AND origin = 'safety' "
        "ORDER BY id", (investigation_id,))]


def unanswered_panel(asked: list[dict]) -> list[dict]:
    """Helix's own rule-outs (the panel's and the core question) without an answer. A question that a later review
    closed itself, one merged into an answered question, or one answered under another key, doesn't count."""
    done = [q for q in asked if q["status"] == "answered"]
    answered, done_keys = {key_signature(q["key"]) for q in done}, {q["key"] for q in done}

    def merged_away(q: dict) -> bool:
        m = re.search(r"merged with ([\w.:-]+)\)", q.get("why") or "")
        return bool(m) and m.group(1) in done_keys
    return [q for q in asked if q["key"].startswith(OWN_PREFIXES) and q["status"] != "answered" and q.get("level")
            and not merged_away(q)
            and "superseded by safety review" not in (q.get("why") or "") and key_signature(q["key"]) not in answered
            and not any(covers(d.get("text") or "", q.get("text") or "") for d in done)]


def covers(asked_text: str, text: str, share: float = 0.8) -> bool:
    """True when `asked_text` already asks (nearly) every sign in `text`: at least 4 content words, `share` of them
    shared.
    12-11 live: the panel repeated the pre-eclampsia rule's question in other words, and the repeat, skipped, left the
    case unresolved although the rule's question was answered."""
    new = content_words(text)
    return len(new) >= 4 and len(new & content_words(asked_text)) >= share * len(new)


def content_words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP_WORDS and len(w) > 1}


STOP_WORDS = {"a", "an", "and", "any", "of", "on", "or", "in", "the", "to", "with", "your", "you", "do", "have",
              "has", "recent", "recently", "because", "when", "this", "happen", "happens", "these", "been", "had"}


def _stem(word: str) -> str:
    for suffix in ("ness", "ial", "ing", "al", "ed", "es", "s", "e"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)]
    return word


def key_signature(key: str) -> frozenset[str]:
    """A panel key's content words, lightly stemmed: `facial_droop` and `face_droop`, `arm_or_leg_weakness` and
    `arm_leg_weakness` match. Used to keep one key per danger sign across members and reviews (decisions.md
    2026-12-06)."""
    words = key.removeprefix("ruleout.panel.").lower().split("_")
    return frozenset(_stem(w) for w in words if w and w not in STOP_WORDS)


def panel_material(segs: list[dict], brief: CaseBrief, rules: R.RuleOutcome, items: list[dict],
                   asked: list[dict] | None = None) -> str:
    body = {
        "segments": [{"seg_id": s["seg_id"], "text": s["text_en"] or s["text"]} for s in segs],  # with the questions
        "brief": brief.model_dump(mode="json", exclude_none=True),
        "rules_fired": [{"ref": h.ref, "level": h.level, "title": h.title} for h in rules.fired],
        "rules_unknown": [{"ref": h.ref, "level": h.level, "title": h.title, "question": h.question}
                          for h in rules.unknown],
        "guideline_red_flags": [{"item": i["ref"], "text": i["text"], "features": i.get("features") or [],
                                 "level": i["level"], "population": i["population"]} for i in items],
        "asked_rule_outs": [{"key": q["key"], "text": q["text"], "status": q["status"]} for q in asked or []],
    }
    return llm.material(json.dumps(body, ensure_ascii=False, indent=1), kind="safety")


def panel_validator(items: list[dict]):
    wanted = {i["ref"] for i in items}

    def check(review: SafetyReview) -> None:
        got = [c.item for c in review.guideline_checks]
        missing, extra = wanted - set(got), set(got) - wanted
        if missing:
            raise ValueError(f"guideline_checks missing {', '.join(sorted(missing))}")
        if extra:
            raise ValueError(f"guideline_checks for unknown items {', '.join(sorted(extra))}")
        if len(got) != len(set(got)):
            raise ValueError("one guideline_checks entry per item")
    return check


def combine(rules: R.RuleOutcome, members: list[tuple[str, SafetyReview]], items: list[dict],
            valid_ids: set[str], asked: list[dict] | None = None) -> dict:
    """B8.2 combining. `members` is [(model label, review)] for the members that answered; `asked` the safety
    questions earlier reviews saved. A panel question that matches an earlier one (same key signature) keeps that
    key, or is left out when it was already answered or skipped; two members asking the same thing give one."""
    flags = []
    for model, review in members:
        for f in review.flags:
            verified = bool(f.seg_ids) and all(s in valid_ids for s in f.seg_ids)
            flags.append({**f.model_dump(mode="json"), "model": model, "verified": verified})
    item_state: dict[str, str] = {}
    for _, review in members:
        for c in review.guideline_checks:
            prev = item_state.get(c.item, "not_applicable")
            item_state[c.item] = max(prev, c.state, key=STATE_ORDER.index)
    fired_items = [i for i in items if item_state.get(i["ref"]) == "fires"]
    unknown_items = [i for i in items if item_state.get(i["ref"]) == "unknown"]
    level = R.most_cautious([rules.level] + [r.level for _, r in members] + [i["level"] for i in fired_items])
    crisis = rules.crisis or any(r.crisis for _, r in members)
    same_day = level == "urgent" and (any(r.level == "urgent" and r.timing == "same_day" for _, r in members)
                                      or any(h.same_day for h in rules.fired))
    timing = "same_day" if same_day else "days"
    question_levels: dict[str, str] = {}
    questions: list[dict] = []
    for h in rules.unknown:
        questions.append({"key": f"ruleout.{h.ref}", "text": h.question, "why": h.title, "targets": [h.ref]})
    for i in unknown_items:
        if not i.get("question", "").endswith("?"):
            continue  # no plain question from the guideline extraction; the panel's own questions cover it
        questions.append({"key": f"ruleout.{i['ref']}", "text": i["question"], "why": i["text"],
                          "targets": [i["ref"]], "item_id": i["id"]})
    stop = level == "emergency" or crisis  # nothing holds up an emergency
    if not stop and not any(q["key"] == CORE_KEY and q["status"] != "open" for q in asked or []):
        questions.append({"key": CORE_KEY, "text": CORE_QUESTION, "why": "asked in every case", "targets": []})
        question_levels[CORE_KEY] = "emergency"
    earlier = {key_signature(q["key"]): q for q in asked or [] if q["key"].startswith("ruleout.panel.")}
    answered_texts = {" ".join(q["text"].lower().split()) for q in asked or []
                      if q["status"] == "answered" and q.get("text")}
    # A rule's own rule-out already asks it (12-06 live: `panel.stroke_signs` copied `rule:neuro.stroke_signs`).
    panel_seen: set[frozenset[str]] = {key_signature(h.ref.rsplit(".", 1)[-1]) for h in rules.unknown}
    rule_texts = {" ".join(q["text"].lower().split()) for q in questions}
    for _, review in members:
        for q in review.rule_out_questions:
            sig = key_signature(q.key)
            if not sig or sig in panel_seen or any(covers(t, q.text) for t in rule_texts | answered_texts) \
                    or " ".join(q.text.lower().split()) in rule_texts:
                for key in [k for k in question_levels if key_signature(k) == sig and q.level == "emergency"]:
                    question_levels[key] = "emergency"  # two members, one sign: the more cautious level
                continue
            panel_seen.add(sig)
            prev = earlier.get(sig)
            if prev and prev["status"] != "open":
                continue  # asked before: the answer is in the segments, or the person skipped it
            key = prev["key"] if prev else f"ruleout.panel.{q.key}"
            questions.append({"key": key, "text": prev["text"] if prev else q.text, "why": "safety panel",
                              "targets": []})
            question_levels[key] = q.level
    # A panel question not yet put to the person stays, unless this review asks the same in other words (12-11: the
    # second review closed "black stools or vomiting blood" before anyone asked it).
    for q in asked or []:
        if stop or not q["key"].startswith("ruleout.panel.") or q["status"] != "open" or not q.get("text") \
                or any(q["key"] == x["key"] for x in questions) or key_signature(q["key"]) in panel_seen \
                or any(covers(x["text"], q["text"], 0.6) or
                       content_words(q["text"]) <= content_words(x["text"]) for x in questions) \
                or any(covers(t, q["text"]) for t in answered_texts):
            continue
        questions.append({"key": q["key"], "text": q["text"], "why": "safety panel", "targets": []})
        question_levels[q["key"]] = q.get("level") or "urgent"
    seen, unique = set(), []
    for q in questions:
        if q["key"] not in seen:
            seen.add(q["key"])
            unique.append(q)
    recs = [r.recommendation for _, r in members]
    explanation = next((r.explanation.strip() for _, r in members if r.level == level and r.explanation.strip()),
                       next((r.explanation.strip() for _, r in members if r.explanation.strip()), ""))
    if level not in ("emergency", "urgent"):
        explanation = ""
    return {"level": level, "crisis": crisis, "flags": flags, "item_states": item_state,
            "fired_items": [i["ref"] for i in fired_items], "questions": unique, "explanation": explanation,
            "timing": timing, "question_levels": question_levels,
            "display": R.display_text(level, recs, crisis, explanation, timing),
            "clearance": clearance(level, rules.unknown, unknown_items, unanswered_panel(asked or []))}


def _clearance(level: str, open_emergency: list[str], open_urgent: list[str]) -> dict:
    """Unresolved: an emergency-level rule-out, or any question of Helix's own at any level, has no answer (the second
    part is the owner's decision of 12-11)."""
    if level == "emergency":
        state = "emergency"
    elif open_emergency or any(k.startswith(OWN_PREFIXES) for k in open_urgent):
        state = "unresolved"
    elif level == "urgent":
        state = "urgent"
    else:
        state = "passed"
    return {"state": state, "open_emergency": open_emergency, "open_urgent": open_urgent}


def clearance(level: str, unknown_rules: list, unknown_items: list[dict], unanswered: list[dict] = ()) -> dict:
    """B17.5 item 11: what is still unknown at emergency or urgent level decides whether a ranking may be shown.
    `unanswered`: the panel's own rule-outs the person skipped (12-11: they were ignored, so a case with an
    unanswered stroke question was ranked)."""
    open_emergency = [h.ref for h in unknown_rules if h.level == "emergency"] + \
                     [i["ref"] for i in unknown_items if i["level"] == "emergency"] + \
                     [q["key"] for q in unanswered if q["level"] == "emergency"]
    open_urgent = [h.ref for h in unknown_rules if h.level == "urgent"] + \
                  [i["ref"] for i in unknown_items if i["level"] == "urgent"] + \
                  [q["key"] for q in unanswered if q["level"] == "urgent"]
    return _clearance(level, open_emergency, open_urgent)


def latest_clearance(conn: sqlite3.Connection, investigation_id: int) -> dict:
    """The latest review's clearance, with Helix's own questions as they stand now (answered or still open)."""
    row = conn.execute("SELECT level, panel FROM safety_reviews WHERE investigation_id = ? ORDER BY id DESC LIMIT 1",
                       (investigation_id,)).fetchone()
    found = ((_decode(row)["panel"] or {}).get("clearance") if row else None) or \
        {"state": "passed", "open_emergency": [], "open_urgent": []}
    if row is None:
        return found
    still = unanswered_panel(asked_rule_outs(conn, investigation_id))

    def now_open(keys: list[str], level: str) -> list[str]:
        return [k for k in keys if not k.startswith(OWN_PREFIXES)] + [q["key"] for q in still if q["level"] == level]
    return _clearance(row["level"], now_open(found["open_emergency"], "emergency"),
                      now_open(found["open_urgent"], "urgent"))


def emergency_signs(conn: sqlite3.Connection, inv: dict) -> list[str]:
    """What the report lists as reasons to get help at once: the fixed signs for this person's populations, then the
    titles of the emergency rules whose question was put to this person and that the fixed list doesn't cover."""
    signs = R.warning_signs(inv.get("special_populations") or [], inv.get("systems") or [])
    rules = {f"ruleout.rule:{r.id}": r for r in R.loader.floor().rules}
    for pack in R.loader.load_packs().values():
        rules.update({f"ruleout.pack:{pack.complaint}:{r.id}": r for r in pack.red_flags})
    for q in asked_rule_outs(conn, inv["id"]):
        r = rules.get(q["key"])
        if r and r.level == "emergency" and not r.crisis and r.population == "all" and r.title not in signs \
                and not covers(" ".join(signs), r.title, 0.6):
            signs.append(r.title)
    return signs


def unanswered_signs(conn: sqlite3.Connection, investigation_id: int) -> list[str]:
    """The safety questions this person left unanswered, as the report asks them again (12-13: the digestive report
    named neither the hard belly nor the groin bulge it had asked about).
    Only what the clearance still counts as open: a skipped guideline item the review didn't need (headache items in a
    tinnitus case) is not listed."""
    found = latest_clearance(conn, investigation_id)
    keys = set(found["open_emergency"]) | set(found["open_urgent"])
    return [q["text"] for q in asked_rule_outs(conn, investigation_id) if q["status"] != "answered"
            and (q["key"] in keys or q["key"].removeprefix("ruleout.") in keys)]


def ranking_allowed(conn: sqlite3.Connection, investigation_id: int) -> bool:
    """False while an emergency-level rule-out is unanswered: hypotheses are then listed as considered (1F)."""
    return latest_clearance(conn, investigation_id)["state"] != "unresolved"


async def run(tc) -> Any:
    inv = tc.investigation
    with tc.db.read() as conn:
        found = current_brief(conn, inv["id"])
        segs = segments(conn, inv["id"])
        kv = int(inv["knowledge_version"])
        items = guideline_red_flags(conn, inv["id"], kv, inv.get("special_populations") or [])
        asked = asked_rule_outs(conn, inv["id"])
    if found is None:
        raise RuntimeError("safety needs a case brief")
    brief_version, brief = found
    rules = R.evaluate(english(segs), B.case_facts(brief), mesh_uis(inv))
    ctx = tc.services.with_task(task_id=tc.task["id"], step="safety", investigation_id=inv["id"])
    system = llm.prompt(PANEL_VERSION)
    result = await ensemble.panel(ctx, "safety", SafetyReview, system, panel_material(segs, brief, rules, items, asked),
                                  prompt_version=PANEL_VERSION, validate=panel_validator(items))
    members = [(m.model.label(), m.value) for m in result.members if m.ok]
    combined = combine(rules, members, items, {s["seg_id"] for s in segs}, asked)

    def commit(conn: sqlite3.Connection) -> None:
        review_id = tc.db.insert(conn, "safety_reviews", {
            "investigation_id": inv["id"], "brief_version": brief_version, "knowledge_version": kv,
            "rules_evaluated": rules.evaluated, "rule_level": rules.level,
            "rule_hits": [h.to_dict() for h in rules.fired + rules.unknown] +
                         [{"ref": r, "state": "true", "origin": "guideline"} for r in combined["fired_items"]],
            "panel": {"members": result.votes(), "independence": result.independence,
                      "substitutions": result.substitutions, "flags": combined["flags"],
                      "item_states": combined["item_states"], "crisis": combined["crisis"],
                      "questions": [q["key"] for q in combined["questions"]], "rules_version": R.RULES_VERSION,
                      "prompt_version": PANEL_VERSION, "clearance": combined["clearance"],
                      "explanation": combined["explanation"], "timing": combined["timing"],
                      "question_levels": combined["question_levels"]},
            "level": combined["level"], "recommendation": combined["display"]})
        # An earlier panel question that this review no longer asks (it saw it in `asked_rule_outs`) is closed,
        # so an old wording never stays open beside the new one.
        keep = {q["key"] for q in combined["questions"]}
        for q in asked:
            if q["key"].startswith("ruleout.panel.") and q["status"] == "open" and q["key"] not in keep:
                conn.execute("UPDATE clarifying_questions SET status = 'skipped', why = COALESCE(why, '') || ? "
                             "WHERE investigation_id = ? AND key = ? AND status = 'open'",
                             (f" (superseded by safety review {review_id})", inv["id"], q["key"]))
        for q in combined["questions"]:
            tc.db.insert(conn, "clarifying_questions", {
                "investigation_id": inv["id"], "research_round": inv["round"], "origin": "safety",
                "item_id": q.get("item_id"), "key": q["key"], "text": q["text"], "why": q["why"],
                "priority": 0, "qround": 0, "targets": q["targets"]}, or_ignore=True)
        tc.db.update_investigation(inv["id"], conn=conn, safety_level=combined["level"])
        tc.db.insert(conn, "note_outbox", {"investigation_id": inv["id"], "kind": "safety_review",
                                           "artifact_key": f"safety:b{brief_version}:k{kv}", "created_at": now()},
                     or_ignore=True)
        tc.db.event(inv["id"], "safety", combined["level"], stage="safety", conn=conn, data={
            "review_id": review_id, "brief_version": brief_version, "knowledge_version": kv,
            "rule_level": rules.level, "fired": len(rules.fired), "unknown": len(rules.unknown),
            "questions": len(combined["questions"]), "crisis": combined["crisis"],
            "independence": result.independence, "clearance": combined["clearance"]["state"]})
    return commit


# ---------- B4 safety rule ----------

def _cfg(sc: StageContext) -> dict:
    return {**DEFAULTS, **((sc.settings or {}).get("safety") or {})}


def _questions_cfg(sc: StageContext) -> dict:
    return {"max_rounds": 2, **((sc.settings or {}).get("questions") or {})}


def grounding_needed(sc: StageContext) -> bool:
    """A covered complaint has no grounding run (ok, gap or failed) for the current population key."""
    from .grounding import _cfg, wanted
    if not _cfg(sc.settings).get("enabled", True):
        return False
    for key, pop in wanted(sc.inv, sc.settings):
        if not sc.conn.execute("SELECT 1 FROM grounding_runs WHERE investigation_id = ? AND complaint_key = ? AND "
                               "population = ?", (sc.id, key, pop)).fetchone():
            return True
    return False


def questions_needed(sc: StageContext, review: dict | None) -> bool:
    """B4 step 4: rounds remain; a priority-1 unknown, an unanswered rule-out or an open priority-1 history
    item; and not a follow-up cycle unless a rule-out is pending."""
    rnd = sc.inv["round"]
    used = sc.conn.execute("SELECT COUNT(*) AS n FROM research_tasks WHERE investigation_id = ? AND step = 'questions' "
                           "AND key LIKE ?", (sc.id, f"questions:r{rnd}:%")).fetchone()["n"]
    asked = {r["key"]: r["status"] for r in sc.conn.execute(
        "SELECT key, status FROM clarifying_questions WHERE investigation_id = ?", (sc.id,))}
    pending_keys = set((review or {}).get("panel", {}).get("questions") or [])
    rule_out = any(asked.get(k) == "open" for k in pending_keys)
    limit = int(_questions_cfg(sc)["max_rounds"])
    if used >= limit:
        # One more round, for safety questions only: whatever the panel asks is put to the person (12-11).
        return bool(limit) and rule_out and used == limit
    if sc.inv.get("segment_no", 0) and not rule_out:
        return False  # a follow-up cycle asks only for pending rule-outs
    if rule_out:
        return True
    found = current_brief(sc.conn, sc.id)
    if found and any(u.priority == 1 and asked.get(u.key) in (None, "open") for u in found[1].unknowns):
        return True
    history = sc.conn.execute(
        "SELECT k.id FROM knowledge_items k WHERE k.investigation_id = ? AND k.kind = 'history_item' AND "
        "k.status = 'active' AND json_extract(k.attributes, '$.priority') IN ('high', 1) AND NOT EXISTS "
        "(SELECT 1 FROM clarifying_questions q WHERE q.investigation_id = k.investigation_id AND q.item_id = k.id "
        "AND q.status != 'open')", (sc.id,)).fetchone()
    return history is not None


def after_acknowledgement(sc: StageContext, review: dict | None) -> str:
    """B4 safety rule steps 3–5."""
    if grounding_needed(sc):
        return "grounding"
    if questions_needed(sc, review):
        return "questions"
    return sc.inv.get("return_stage") or "planning"


def is_crisis(review: dict) -> bool:
    """A crisis (suicide or self-harm, risk to others): from the panel or a rule that fired."""
    panel = review.get("panel") or {}
    return bool(panel.get("crisis")) or any(h.get("crisis") for h in review.get("rule_hits") or []
                                            if h.get("state") == "true")


def carry_acknowledgement(sc: StageContext, review: dict) -> None:
    """The person acknowledges a level once per investigation (decisions.md 2026-12-06): a later review (after
    grounding or answers) at the same or a lower level takes over the earlier acknowledgement. A higher level or a
    crisis asks again."""
    if review.get("acknowledged_at") or review["level"] not in ("emergency", "urgent") or is_crisis(review):
        return
    rank = R.LEVELS.index
    prev = sc.conn.execute(
        "SELECT id, level FROM safety_reviews WHERE investigation_id = ? AND id != ? AND acknowledged_at IS NOT NULL "
        "ORDER BY id DESC", (sc.id, review["id"])).fetchall()
    source = next((p for p in prev if p["level"] in R.LEVELS and rank(p["level"]) >= rank(review["level"])), None)
    if source is None:
        return
    at = now()
    sc.conn.execute("UPDATE safety_reviews SET acknowledged_at = ? WHERE id = ?", (at, review["id"]))
    review["acknowledged_at"] = at
    sc.event("safety_ack_carried", review["level"], data={"review_id": review["id"], "from_review": source["id"]})


def decide(sc: StageContext, review: dict) -> Any:
    cfg = _cfg(sc)
    level, acked = review["level"], bool(review.get("acknowledged_at"))
    if level == "emergency":
        allowed = cfg["allow_continue_after_crisis"] if is_crisis(review) else cfg["allow_continue_after_emergency"]
        if not allowed:
            return "safety_finalize"
        if not acked:
            return Wait("safety_ack", R.TEMPLATES["emergency"])
    elif level == "urgent" and not acked:
        if not cfg["allow_continue_after_urgent"]:
            return "safety_finalize"
        return Wait("safety_ack", R.TEMPLATES["urgent"])
    return after_acknowledgement(sc, review)


def stage() -> StageDef:
    def on_enter(sc: StageContext) -> None:
        found = current_brief(sc.conn, sc.id)
        if found is None:
            return
        version, brief = found
        kv = int(sc.inv["knowledge_version"])
        if review_for(sc.conn, sc.id, version, kv):
            return
        # Crisis resources can't wait for the panel: record a crisis rule hit now (IDs only, no text).
        rules = R.evaluate(english(segments(sc.conn, sc.id)), B.case_facts(brief), mesh_uis(sc.inv))
        if rules.crisis and not sc.conn.execute(
                "SELECT 1 FROM events WHERE investigation_id = ? AND kind = 'crisis' AND "
                "json_extract(data, '$.brief_version') = ?", (sc.id, version)).fetchone():
            sc.event("crisis", "crisis resources", level="warning",
                     data={"brief_version": version, "rules": [h.ref for h in rules.fired if h.crisis]})
            sc.update(safety_level="emergency")
        sc.queue("safety", f"safety:b{version}:k{kv}", priority=10)

    def on_complete(sc: StageContext):
        found = current_brief(sc.conn, sc.id)
        if found is None:
            return Complete("incomplete", "No case brief.")
        review = review_for(sc.conn, sc.id, found[0], int(sc.inv["knowledge_version"]))
        if review is None:
            return Complete("incomplete", "The safety review is missing.")
        carry_acknowledgement(sc, review)
        return decide(sc, review)
    return StageDef("safety", on_enter=on_enter, on_complete=on_complete)


STEP = StepDef("safety", run)


def acknowledge():
    """`apply` for Machine.resolve_wait("safety_ack"): acknowledge the current review, then steps 3–5."""
    def apply(sc: StageContext) -> str:
        found = current_brief(sc.conn, sc.id)
        review = review_for(sc.conn, sc.id, found[0], int(sc.inv["knowledge_version"])) if found else None
        if review is None:
            return "safety"
        sc.conn.execute("UPDATE safety_reviews SET acknowledged_at = ? WHERE id = ?", (now(), review["id"]))
        sc.db.event(sc.id, "safety_ack", review["level"], stage="safety", conn=sc.conn,
                    data={"review_id": review["id"]})
        review["acknowledged_at"] = now()
        nxt = decide(sc, review)
        return nxt if isinstance(nxt, str) else "safety"
    return apply


# ---------- safety_finalize (B8.3) ----------

def safety_report(segs: list[dict], review: dict) -> tuple[str, dict]:
    """Markdown and data: fixed text, flags with the user's own sentences, crisis resources, the stop notice."""
    by_id = {s["seg_id"]: s for s in segs}
    panel = review.get("panel") or {}
    crisis = is_crisis(review)
    lines = ["# Safety", ""]
    if crisis:
        lines += [R.CRISIS_RESOURCES, ""]
    lines += [R.TEMPLATES.get(review["level"]) or R.TEMPLATES["urgent"], ""]
    flags = []
    for h in review.get("rule_hits") or []:
        if h.get("state") == "true" and h.get("title"):
            flags.append({"title": h["title"], "seg_ids": h.get("seg_ids") or [], "ref": h["ref"]})
    for f in panel.get("flags") or []:
        if f.get("verified"):
            flags.append({"title": f["flag"], "seg_ids": f["seg_ids"], "ref": f.get("rule_ref")})
    if flags:
        lines.append("## What raised the concern")
        for f in flags:
            quotes = [by_id[s]["text"] for s in f["seg_ids"] if s in by_id]
            said = " ".join(f"“{q}”" for q in quotes)
            lines.append(f"- {f['title']}" + (f": you wrote {said}" if said else ""))
        lines.append("")
    lines.append(R.STOPPED)
    data = {"level": review["level"], "review_id": review["id"], "crisis": crisis, "flags": flags}
    return "\n".join(lines).strip() + "\n", data


async def run_finalize(tc) -> Any:
    inv = tc.investigation

    def commit(conn: sqlite3.Connection) -> None:
        found = current_brief(conn, inv["id"])
        review = review_for(conn, inv["id"], found[0], int(inv["knowledge_version"])) if found else None
        if review is None:
            raise RuntimeError("safety_finalize needs a safety review")
        markdown, data = safety_report(segments(conn, inv["id"]), review)
        version = conn.execute("SELECT COALESCE(MAX(version), 0) + 1 AS v FROM reports WHERE investigation_id = ?",
                               (inv["id"],)).fetchone()["v"]
        tc.db.insert(conn, "reports", {"investigation_id": inv["id"], "version": version, "kind": "safety",
                                       "status": "final", "data": data, "markdown": markdown})
        tc.db.insert(conn, "note_outbox", {"investigation_id": inv["id"], "kind": "final_report",
                                           "artifact_key": f"report:v{version}", "created_at": now()}, or_ignore=True)
        tc.db.event(inv["id"], "safety_report", f"v{version}", stage="safety_finalize", conn=conn,
                    data={"level": review["level"], "crisis": data["crisis"]})
    return commit


def finalize_stage() -> StageDef:
    def on_enter(sc: StageContext) -> None:
        sc.queue("safety_finalize", f"safety_finalize:s{sc.inv['segment_no']}", priority=0)

    def on_complete(sc: StageContext):
        return Complete("safety_stop", "Research stopped for safety.")
    return StageDef("safety_finalize", on_enter=on_enter, on_complete=on_complete)


FINALIZE_STEP = StepDef("safety_finalize", run_finalize, code_step=True)
