"""Demo replay: show a finished investigation again as if it were running, with no model calls and no network.

    npm run demo:save -- 5          copy investigation 5 into backend/data/demo/5/ (git-ignored)
    npm run demo -- 5 --minutes 10  the app on that copy; the research plays from the start in about 10 minutes

How to use it, and how it works: docs/demo.md.

The recording holds the investigation's final rows. `Recording` works out when each row appeared or changed from the
saved task, event and vote times, and `Player` writes them into the demo's own research.sqlite3 in that order; the
normal pages read it. Values that were saved only once (a hypothesis's rating after round 1, the wording of a finding
before its check) show their last value from the first time they were set. The research worker never starts in a demo.

`backend/data/demo/5.wording.json` holds the title, the answers and the removal reasons the demo shows; every save
applies it, and the investigation itself is not changed.

`HELIX_DEMO=1` turns it on (scripts/demo.mjs sets it, with HELIX_DATA_DIR on the demo's folder and the API keys empty).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import shutil
import sqlite3
import sys
from bisect import bisect_right
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import settings
from .research.lock import InstanceLock, LockHeld

RECORDING = "recording.sqlite3"
FOLDER = "demo"  # in the data folder: one folder and one wording file per demo
LOCK = "demo.lock"  # held while the demo plays
DEFAULT_MINUTES = 10.0
MIN_SECONDS = 3.0  # shortest stretch, so that the pages (they poll every 2 s) show every stage
TICK = 0.25
PAUSE_EVENTS = ("quota_wait", "status")  # waits for the quota or a restart: left out of the replay

# Tables with an investigation_id, then the ones that hang off another table.
OWN = ("user_segments", "case_briefs", "grounding_runs", "knowledge_items", "knowledge_coverage",
       "clarifying_questions", "safety_reviews", "hypotheses", "plan_uncovered", "research_queries", "candidates",
       "snowball_edges", "paper_reads", "studies", "evidence_claims", "rejected_items", "feature_fit",
       "hypothesis_analyses", "gap_reports", "reports", "research_tasks", "llm_calls", "events")
CHILDREN = {"knowledge_attestations": ("item_id", "knowledge_items"), "screenings": ("candidate_id", "candidates"),
            "study_members": ("study_id", "studies"), "review_inclusions": ("review_study_id", "studies"),
            "claim_votes": ("claim_id", "evidence_claims"), "claim_links": ("claim_id", "evidence_claims")}
TABLES = ("investigations", *OWN, *CHILDREN)


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn  # foreign keys stay off: rows arrive in time order, not in reference order


def _put(conn: sqlite3.Connection, table: str, row: dict) -> None:
    conn.execute(f"INSERT OR REPLACE INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                 tuple(row.values()))


def _secs(stamp: str) -> float:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()


def _json(value: Any, default: Any) -> Any:
    return json.loads(value) if isinstance(value, str) and value else default


# ---------- saving ----------

def save(investigation_id: int, *, data_dir: Path) -> dict[str, int]:
    """Copy one finished investigation, its library articles and its Notes to `demo/<id>`. The source is only read. An
    earlier copy is replaced only when the new one is complete."""
    out = data_dir / FOLDER / str(investigation_id)
    new, old = out.with_name(f"{out.name}.new"), out.with_name(f"{out.name}.old")
    with closing(sqlite3.connect(f"{(data_dir / 'research.sqlite3').resolve().as_uri()}?mode=ro", uri=True)) as src:
        src.row_factory = sqlite3.Row
        inv = src.execute("SELECT * FROM investigations WHERE id = ?", (investigation_id,)).fetchone()
        if inv is None:
            raise ValueError(f"There is no investigation {investigation_id}.")
        if inv["status"] != "complete":
            raise ValueError(f"Investigation {investigation_id} isn't finished (it is {inv['status']}).")
        if not inv["synthetic"]:
            raise ValueError(f"Investigation {investigation_id} isn't marked as a made-up case, so it can't be a demo.")
        if out.exists():
            lock = InstanceLock(out / LOCK)
            try:
                lock.acquire()
            except LockHeld:
                raise ValueError(f"Demo {investigation_id} is running. Stop it first, then save again.")
            lock.release()
        shutil.rmtree(new, ignore_errors=True)
        try:
            counts = _copy(src, dict(inv), data_dir, new)
        except BaseException:
            shutil.rmtree(new, ignore_errors=True)
            raise
    shutil.rmtree(old, ignore_errors=True)
    if out.exists():
        out.rename(old)
    new.rename(out)
    shutil.rmtree(old, ignore_errors=True)
    return counts


def _copy(src: sqlite3.Connection, inv: dict, data_dir: Path, out: Path) -> dict[str, int]:
    from .research.db import ResearchDB

    out.mkdir(parents=True)
    ResearchDB(out / RECORDING).init()
    counts = {}
    with closing(_connect(out / RECORDING)) as dst:
        dst.execute("BEGIN")
        _put(dst, "investigations", inv)
        for table in OWN:
            rows = [dict(r) for r in src.execute(f"SELECT * FROM {table} WHERE investigation_id = ?", (inv["id"],))]
            for row in rows:
                if table == "llm_calls":  # the pages show call metadata only
                    row.update(request_excerpt=None, response=None, cache_key=None)
                _put(dst, table, row)
            counts[table] = len(rows)
        for table, (column, parent) in CHILDREN.items():
            rows = src.execute(f"SELECT * FROM {table} WHERE {column} IN (SELECT id FROM {parent} "
                               "WHERE investigation_id = ?)", (inv["id"],)).fetchall()
            for row in rows:
                _put(dst, table, dict(row))
            counts[table] = len(rows)
        dst.execute("CREATE TABLE demo_notes (row TEXT NOT NULL)")
        if (data_dir / "notes.sqlite3").exists():
            with closing(_connect(data_dir / "notes.sqlite3")) as notes:
                for row in notes.execute("SELECT * FROM notes WHERE investigation_id = ?", (inv["id"],)):
                    dst.execute("INSERT INTO demo_notes VALUES (?)", (json.dumps(dict(row)),))
        _wording(dst, wording_path(data_dir, inv["id"]))
        dst.execute("COMMIT")
        papers = {r[0] for table in ("candidates", "paper_reads", "evidence_claims") for r in dst.execute(
            f"SELECT DISTINCT literature_id FROM {table} WHERE literature_id IS NOT NULL")}
    if (data_dir / "literature.db").exists():
        with closing(_connect(data_dir / "literature.db")) as source, closing(_connect(out / "literature.db")) as library:
            source.backup(library)
            keep = ",".join(str(int(p)) for p in papers) or "0"
            for table, column in (("literature_tags", "literature_id"), ("literature_details", "literature_id"),
                                  ("literature", "id")):
                library.execute(f"DELETE FROM {table} WHERE {column} NOT IN ({keep})")
            library.execute("DELETE FROM fetch_hits")
            library.execute("DELETE FROM fetch_runs")
            library.execute("VACUUM")
    if (data_dir / "research.json").exists():
        shutil.copyfile(data_dir / "research.json", out / "research.json")
    return counts


def wording_path(data_dir: Path, investigation_id: int) -> Path:
    return data_dir / FOLDER / f"{investigation_id}.wording.json"


def _wording(conn: sqlite3.Connection, path: Path) -> None:
    """Apply the demo's wording file; the first save writes one with the texts as they are, ready to edit."""
    if path.exists():
        try:
            wording = json.loads(path.read_text("utf-8"))
        except ValueError as exc:
            raise ValueError(f"{path.name} isn't valid JSON: {exc}")
        try:
            reword(conn, wording)
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}")
        return
    asked = conn.execute("SELECT key, text, answer FROM clarifying_questions WHERE answer IS NOT NULL ORDER BY id").fetchall()
    removed = conn.execute("SELECT key, retired_reason FROM hypotheses WHERE status = 'retired' ORDER BY id").fetchall()
    path.write_text(json.dumps({
        "title": conn.execute("SELECT title FROM investigations").fetchone()["title"],
        "questions (for reference)": {q["key"]: q["text"] for q in asked},
        "answers": {q["key"]: q["answer"] for q in asked},
        "removed": {h["key"]: re.sub(r"^user:\s*", "", h["retired_reason"] or "") for h in removed},
    }, indent=2, ensure_ascii=False), "utf-8")


def reword(conn: sqlite3.Connection, wording: dict) -> None:
    """Replace the case's title, the person's answers and their reasons for removing an explanation, wherever the
    recording repeats them (the case text, the plan, the Notes)."""
    in_notes: list[tuple[str, str]] = []
    if title := wording.get("title"):
        old = conn.execute("SELECT title FROM investigations").fetchone()["title"]
        conn.execute("UPDATE investigations SET title = ?", (title,))
        if old:
            in_notes.append((old, title))
    for key, text in (wording.get("answers") or {}).items():
        q = conn.execute("SELECT id, text, answer FROM clarifying_questions WHERE key = ? AND answer IS NOT NULL",
                         (key,)).fetchone()
        if q is None:
            raise ValueError(f"there is no answered question {key!r}.")
        conn.execute("UPDATE clarifying_questions SET answer = ? WHERE id = ?", (text, q["id"]))
        conn.execute("UPDATE user_segments SET text = ? WHERE origin = 'answer' AND ref_id = ?",
                     (f"Q: {q['text']} A: {text}", str(q["id"])))
        in_notes.append((f"{q['text']} | {q['answer']} |", f"{q['text']} | {text} |"))
    for key, text in (wording.get("removed") or {}).items():
        h = conn.execute("SELECT id, retired_reason FROM hypotheses WHERE key = ? AND status = 'retired'", (key,)).fetchone()
        if h is None:
            raise ValueError(f"there is no removed explanation {key!r}.")
        old = re.sub(r"^user:\s*", "", h["retired_reason"] or "")
        conn.execute("UPDATE hypotheses SET retired_reason = ? WHERE id = ?", (f"user: {text}", h["id"]))
        if old:
            conn.execute("UPDATE knowledge_coverage SET reason = replace(reason, ?, ?)", (old, text))
            in_notes.append((f"user: {old}", f"user: {text}"))
    for row in conn.execute("SELECT rowid, row FROM demo_notes").fetchall():
        note = json.loads(row["row"])
        for old, new in in_notes:
            note["title"], note["content"] = note["title"].replace(old, new), note["content"].replace(old, new)
        conn.execute("UPDATE demo_notes SET row = ? WHERE rowid = ?", (json.dumps(note), row["rowid"]))


# ---------- when each row appeared ----------

@dataclass(frozen=True)
class Change:
    at: float
    table: str
    row: dict


@dataclass(frozen=True)
class Stretch:
    """A part of the run between two stage changes: recorded start and end, and its length in the replay."""
    start: float
    end: float
    seconds: float
    stage: str
    hold: bool  # the run waited for the person here: the replay does too
    round: int = 1  # research round: the gaps stage can start another one


class Recording:
    def __init__(self, path: Path):
        conn = _connect(path)
        self.rows = {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}")] for t in TABLES}
        self.notes = [json.loads(r["row"]) for r in conn.execute("SELECT row FROM demo_notes")]
        conn.close()
        self.investigation = self.rows["investigations"][0]
        self.events = sorted(self.rows["events"], key=lambda e: e["id"])
        self.gaps = self._gaps()
        self.changes = self._timeline()

    def _gaps(self) -> list[tuple[float, float, bool]]:
        """The parts where nothing ran: (start, end, waiting for the person)."""
        gaps, opened = [], None
        for e in self.events:
            at, what = _secs(e["at"]), (e["kind"], e["message"])
            if opened is None and (e["kind"] in ("waiting", "quota_wait") or what == ("status", "paused")):
                opened = (at, e["kind"] == "waiting")
            elif opened and (e["kind"] == "resolved" or what == ("status", "active")):
                gaps.append((opened[0], at, opened[1]))
                opened = None
        return gaps

    def stretches(self, total_seconds: float) -> list[Stretch]:
        """The replay's schedule. Long stages are shortened more than short ones (square root of their time)."""
        marks = [(_secs(e["at"]), e["stage"] or "") for e in self.events
                 if e["kind"] in ("created", "stage", "resolved", "complete")]
        parts = []
        for (start, stage), (end, _) in zip(marks, marks[1:]):
            for gap_start, gap_end, hold in self.gaps:
                if start <= gap_start < end:
                    parts.append((start, gap_start, stage, hold))
                    start = gap_end
            if end > start:
                parts.append((start, end, stage, False))
        shortest = min(MIN_SECONDS, total_seconds / (2 * len(parts)))
        weights = [math.sqrt(end - start) for start, end, _, _ in parts]
        spare = (total_seconds - shortest * len(parts)) / (sum(weights) or 1)
        rounds = [_secs(e["at"]) for e in self.events if e["kind"] == "round"]
        return [Stretch(s, e, shortest + spare * w, stage, hold, 1 + bisect_right(rounds, s))
                for (s, e, stage, hold), w in zip(parts, weights)]

    def _timeline(self) -> list[Change]:
        out: list[Change] = []
        rows, events = self.rows, self.events
        begin, end = _secs(events[0]["at"]), _secs(events[-1]["at"])
        tasks = rows["research_tasks"]
        done: dict[str, float] = {}         # task key → finished
        steps: dict[str, list[float]] = {}  # step → finish times
        for t in tasks:
            if t["finished_at"]:
                done[t["key"]] = _secs(t["finished_at"])
                steps.setdefault(t["step"], []).append(done[t["key"]])
        payload = {t["key"]: _json(t["payload"], {}) for t in tasks}
        told = [(e["kind"], e["message"], _json(e["data"], {}), _secs(e["at"])) for e in events]

        def step_end(step: str, rnd: int | None = None, default: float = end) -> float:
            """When a step finished: its task of round `rnd`, else its last task."""
            return done.get(f"{step}:r{rnd}") or max(steps.get(step, [default]))

        def said(event: str, **data: Any) -> float | None:
            """When the first event of this kind with these values was logged."""
            return next((at for kind, _, d, at in told if kind == event and all(d.get(k) == v for k, v in data.items())),
                        None)

        def add(table: str, row: dict, *versions: tuple[float, dict]) -> None:
            """The row as it was from each time on; a version never comes before the one it follows."""
            at = begin
            for when, values in versions:
                at = max(at, when)
                out.append(Change(at, table, {**row, **values}))

        for e in events:
            if e["kind"] not in PAUSE_EVENTS:
                add("events", e, (_secs(e["at"]), {}))
        blank = {"attempts": 0, "started_at": None, "finished_at": None, "error": None, "error_kind": None,
                 "skip_reason": None, "not_before": None}
        for t in tasks:
            created = _secs(t["created_at"])
            started = _secs(t["started_at"]) if t["started_at"] else created
            if any(not hold and created <= s and e <= started for s, e, hold in self.gaps):
                started = created  # it waited for the quota, which the replay leaves out
            versions = [(created, {**blank, "status": "queued"}),
                        (started, {**blank, "status": "running", "attempts": 1, "started_at": t["started_at"]})]
            if t["finished_at"]:
                versions.append((done[t["key"]], {}))
            add("research_tasks", t, *versions)
        for table in ("case_briefs", "llm_calls", "rejected_items", "claim_votes"):
            for r in rows[table]:
                add(table, r, (_secs(r["created_at"]), {}))

        # ----- understanding the problem -----
        answered = {q["id"]: _secs(q["answered_at"]) for q in rows["clarifying_questions"] if q["answered_at"]}
        intake = step_end("intake", default=begin)
        for r in rows["user_segments"]:
            ref = str(r["ref_id"] or "")
            add("user_segments", r, (answered.get(int(ref), intake) if ref.isdigit() else intake, {}))
        asked = min(steps.get("questions", [end]))
        for q in rows["clarifying_questions"]:
            if q["id"] in answered:
                add("clarifying_questions", q, (asked, {"status": "open", "answer": None, "answered_at": None}),
                    (answered[q["id"]], {}))
            else:
                add("clarifying_questions", q, (asked, {}))
        for r in rows["safety_reviews"]:
            versions = [(said("safety", review_id=r["id"]) or step_end("safety"), {"acknowledged_at": None})]
            if r["acknowledged_at"]:
                versions.append((_secs(r["acknowledged_at"]), {}))
            add("safety_reviews", r, *versions)
        grounded = step_end("ground", default=intake)
        merged = step_end("ground_merge", default=grounded)
        query_at: dict[int, float] = {}   # grounding queries and candidates → when their complaint was grounded
        source_at: dict[int, float] = {}
        for g in rows["grounding_runs"]:
            at = done.get(f"ground:{g['complaint_key']}:{g['population']}", grounded)
            add("grounding_runs", g, (at, {}))
            query_at.update({i: at for i in _json(g["queries"], []) if isinstance(i, int)})
            source_at.update({i: at for i in _json(g["candidate_ids"], [])})
        item_at = {}
        for k in rows["knowledge_items"]:
            item_at[k["id"]] = grounded if k["origin"] == "guideline" else merged
            add("knowledge_items", k, (item_at[k["id"]], {"status": "active"}), (merged, {}))
        for r in rows["knowledge_attestations"]:
            add("knowledge_attestations", r, (item_at[r["item_id"]], {}))

        # ----- the plan -----
        planned = step_end("plan")
        approved = said("plan_approved") or planned
        for r in rows["knowledge_coverage"]:
            add("knowledge_coverage", r, (planned, {}))
        for r in rows["plan_uncovered"]:
            add("plan_uncovered", r, (planned if r["round"] == 1 else step_end("gaps", r["round"] - 1), {}))
        born = {}
        for h in rows["hypotheses"]:
            born[h["id"]] = planned if h["round_added"] == 1 else step_end("gaps", h["round_added"] - 1)
            plain = {"status": "active", "retired_reason": None, "direction": None, "certainty": None, "ratings": None,
                     "case_fit": None, "rank_key": None, "evidence_version": 0}
            if h["status"] == "retired":
                add("hypotheses", h, (born[h["id"]], plain), (approved, {}))
                continue
            rated = step_end("matrix", h["round_added"])
            add("hypotheses", h, (born[h["id"]], plain), (rated, {"case_fit": None, "rank_key": None}),
                (said("fit", hypothesis_id=h["id"]) or rated, {"rank_key": None}), (step_end("synthesis"), {}))

        # ----- searching and choosing -----
        searched = {}
        for q in rows["research_queries"]:
            if q["purpose"] == "grounding":
                add("research_queries", q, (query_at.get(q["id"], grounded), {}))
                continue
            ran = searched[q["id"]] = done.get(f"search:{q['id']}", step_end("search"))
            made = (step_end("gaps", q["round"] - 1) if q["origin"] == "gaps"
                    else said("queries", round=q["round"], hypothesis_id=q["hypothesis_id"]) or step_end("queries"))
            add("research_queries", q, (min(made, ran), {"status": "pending", "hit_count": None}), (ran, {}))
        screened = {cid: done[key] for key, p in payload.items() if key.startswith("screen:") and key in done
                    for cid in p.get("candidate_ids", [])}
        read_at = {d["candidate_id"]: at for kind, _, d, at in told if kind == "read" and "candidate_id" in d}
        picked = {s["candidate_id"]: s["selected_round"] for s in rows["screenings"] if s["selected_round"]}
        found, sorted_at = {}, {}
        for c in rows["candidates"]:
            cid, rnd = c["id"], c["round_found"]
            if c["purpose"] == "grounding":
                found[cid] = sorted_at[cid] = source_at.get(cid, grounded)
                add("candidates", c, (found[cid], {}))
                continue
            hits = [searched[i] for i in _json(c["query_ids"], []) if i in searched]
            found[cid] = (step_end("snowball", rnd) if c["found_via"] == "snowball"
                          else min(hits) if hits and c["found_via"] == "search" else step_end("seed", rnd))
            sorted_at[cid] = step_end("prefilter", rnd)
            versions = [(found[cid], {"status": "new", "literature_id": None})]
            if cid in screened:
                versions.append((screened[cid], {"status": "screened", "literature_id": None}))
                if cid in picked:
                    versions.append((step_end("select", picked[cid]), {"status": "selected", "literature_id": None}))
                    if f"fetch:{cid}" in done:
                        versions.append((done[f"fetch:{cid}"], {"status": "fetched"}))
                versions.append((read_at.get(cid) or versions[-1][0], {}))
            else:
                versions.append((sorted_at[cid], {}))
            add("candidates", c, *versions)
        for s in rows["screenings"]:
            cid = s["candidate_id"]
            if cid not in screened:
                add("screenings", s, (sorted_at.get(cid, end), {}))
                continue
            unpicked = {"selected_round": None, "selected_reason": None}
            scored = min((t for t in steps.get("select", []) if t >= screened[cid]), default=screened[cid])
            versions = [(screened[cid], {**unpicked, "score": None, "score_breakdown": None}), (scored, unpicked)]
            add("screenings", s, *versions, (step_end("select", picked[cid]) if cid in picked else scored, {}))
        for r in rows["snowball_edges"]:
            add("snowball_edges", r, (max(found.get(r["from_candidate"], end), found.get(r["to_candidate"], end)), {}))

        # ----- reading and checking -----
        paper_at = {}
        for p in rows["paper_reads"]:
            read = said("read", read_id=p["id"])
            if p["purpose"] == "research":
                paper_at[p["id"]] = read or step_end("read")
                add("paper_reads", p, (paper_at[p["id"]], {}))
            else:  # a guideline read while grounding; `both` once the research used it too
                first = source_at.get(p["candidate_id"], grounded)
                paper_at[p["id"]] = read or first
                add("paper_reads", p, (first, {"purpose": "grounding"}), (paper_at[p["id"]], {}))
        confirmed: dict[int, float] = {}
        mapped: dict[tuple[int, int], float] = {}
        for key, p in payload.items():
            links = re.fullmatch(r"map:[^:]+:h([\d-]+)", key)
            for cid in p.get("claim_ids", []) if key in done else []:
                if key.startswith("confirm:"):
                    confirmed[cid] = max(done[key], confirmed.get(cid, begin))
                for hid in links.group(1).split("-") if links else []:
                    mapped[cid, int(hid)] = min(done[key], mapped.get((cid, int(hid)), end))
        read_of = {}
        for c in rows["evidence_claims"]:
            read_of[c["id"]] = c["read_id"]
            checked = said("verify", read_id=c["read_id"]) or step_end("verify")
            before = {"confirmation": None, "consequential": 0}
            add("evidence_claims", c,
                (paper_at.get(c["read_id"], end), {**before, "status": "pending", "verification": None, "checks": None}),
                (checked, before), (confirmed.get(c["id"], checked), {}))
        for r in rows["claim_links"]:
            pair = (r["claim_id"], r["hypothesis_id"])
            at = paper_at.get(read_of[pair[0]], end) if r["origin"] == "extract" else mapped.get(pair, step_end("map"))
            add("claim_links", r, (max(at, born.get(pair[1], begin)), {}))

        # ----- weighing: studies are regrouped every round; each shows from the first round that had its papers -----
        papers: dict[int, list[int]] = {}
        for m in rows["study_members"]:
            papers.setdefault(m["study_id"], []).append(m["read_id"])
        groupings = sorted(steps.get("group", [end]))
        study_at = {}
        for s in rows["studies"]:
            ready = max((paper_at.get(i, end) for i in papers.get(s["id"], [])), default=end)
            study_at[s["id"]] = next((g for g in groupings if g >= ready), groupings[-1])
            add("studies", s, (study_at[s["id"]], {}))
        for r in rows["study_members"]:
            add("study_members", r, (study_at[r["study_id"]], {}))
        for r in rows["review_inclusions"]:
            add("review_inclusions", r, (max(study_at[r["review_study_id"]], study_at[r["included_study_id"]]), {}))
        logged = {(kind, message): at for kind, message, _, at in told}
        for table, kind in (("feature_fit", "fit"), ("hypothesis_analyses", "analysis")):
            for r in rows[table]:
                add(table, r, (logged.get((kind, f"r{r['round']}:h{r['hypothesis_id']}"), step_end(kind)), {}))
        for r in rows["gap_reports"]:
            add("gap_reports", r, (step_end("gaps", r["round"]), {}))

        # ----- the report -----
        draft = {"status": "draft", "data": None, "markdown": None, "final_check": None, "readiness": None,
                 "issues": "[]", "support_checks": "[]", "resolutions": "[]", "review_incomplete": 0}
        for r in rows["reports"]:
            if r["kind"] == "full":
                add("reports", r, (step_end("synthesis"), draft), (step_end("finalize"), {}))
            else:
                add("reports", r, (end, {}))
        self._case(add)
        out.sort(key=lambda c: c.at)  # stable: versions of one row keep their order
        return out

    def _case(self, add: Any) -> None:
        """The investigation's own row: one version per event."""
        final = self.investigation
        begin = _secs(self.events[0]["at"])
        state = {"status": "active", "stage": "intake", "waiting_for": None, "outcome": None, "round": 1,
                 "review_round": 0, "knowledge_version": 0, "safety_level": None, "stop_reason": None, "error": None,
                 "return_stage": None, "active_since": None, "complaints": "[]", "systems": "[]",
                 "special_populations": "[]", "problem_lang": None, "problem_text_en": None}
        versions = []
        for e in self.events:
            at, kind, message = _secs(e["at"]), e["kind"], e["message"]
            if kind in PAUSE_EVENTS:
                continue
            if kind == "intake":
                state.update({k: final[k] for k in ("complaints", "systems", "special_populations", "problem_lang",
                                                    "problem_text_en")})
            elif kind == "stage":
                state["stage"] = message
            elif kind == "waiting":
                state.update(status="waiting_user", waiting_for=message)
            elif kind == "resolved":
                state.update(status="active", waiting_for=None, stage=e["stage"])
            elif kind == "round":
                state["round"] = int(message.lstrip("r"))
            elif kind == "knowledge":
                state["knowledge_version"] = int(message.lstrip("k"))
            elif kind == "safety":
                state["safety_level"] = message
            elif kind == "revise":
                state["review_round"] = _json(e["data"], {}).get("iteration", 0)
            worked = at - begin - sum(min(at, stop) - start for start, stop, _ in self.gaps if start < at)
            versions.append((at, {**state, "active_seconds": round(worked, 1), "updated_at": e["at"]}))
        versions.append((_secs(self.events[-1]["at"]), {}))
        add("investigations", final, *versions)


# ---------- playing ----------

class Player:
    """Writes the recording into the demo's research database as the replay goes on."""

    def __init__(self, data_dir: Path, *, minutes: float = DEFAULT_MINUTES):
        from .research.db import ResearchDB

        self.running = InstanceLock(data_dir / LOCK)  # two players would write into the same database
        self.running.acquire()
        self.recording = Recording(data_dir / RECORDING)
        self.data_dir = data_dir
        self.path = data_dir / "research.sqlite3"
        self.stretches = self.recording.stretches(minutes * 60)
        self.times = [c.at for c in self.recording.changes]
        ResearchDB(self.path).init()
        self.lock = asyncio.Lock()
        self.speed = 1.0
        self._reset()

    def close(self) -> None:
        self.running.release()

    def _reset(self) -> None:
        self.index, self.offset, self.applied = 0, 0.0, 0
        self.started = self.done = False
        self.playing = True
        conn = _connect(self.path)
        conn.execute("BEGIN IMMEDIATE")
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("COMMIT")
        conn.close()
        self._write_notes([])

    def _write_notes(self, rows: list[dict]) -> None:
        """Notes are written once, at the end of an investigation (PLAN B12)."""
        from . import notes

        with notes.connect():  # creates the table on first use
            pass
        conn = _connect(self.data_dir / "notes.sqlite3")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM notes")
        for row in rows:
            _put(conn, "notes", row)
        conn.execute("COMMIT")
        conn.close()

    @property
    def stretch(self) -> Stretch:
        return self.stretches[self.index]

    @property
    def waiting(self) -> bool:
        return self.started and not self.done and self.stretch.hold and self.offset >= self.stretch.seconds

    def state(self) -> dict:
        inv = self.recording.investigation
        return {"investigation_id": inv["id"], "problem_text": inv["problem_text"], "started": self.started,
                "playing": self.playing, "waiting": self.waiting, "done": self.done, "speed": self.speed,
                "position": round(sum(s.seconds for s in self.stretches[:self.index]) + self.offset, 1),
                "total": round(sum(s.seconds for s in self.stretches), 1),
                "stage": self.stretch.stage, "round": self.stretch.round, "rounds": self.stretches[-1].round,
                "can_go_back": self.started and self._first(self.index) > 0}

    def saved_input(self) -> dict:
        """What the person answered and removed when it was recorded, to fill in the forms."""
        rows = self.recording.rows
        return {"answers": {str(q["id"]): q["answer"] for q in rows["clarifying_questions"] if q["answer"]},
                "retire": {h["key"]: re.sub(r"^user:\s*", "", h["retired_reason"] or "")
                           for h in rows["hypotheses"] if h["status"] == "retired"}}

    def _apply(self) -> None:
        s = self.stretch
        now = s.end if self.offset >= s.seconds else s.start + (s.end - s.start) * self.offset / s.seconds
        upto = bisect_right(self.times, now)
        if upto != self.applied:
            conn = _connect(self.path)
            try:
                conn.execute("BEGIN IMMEDIATE")
                if upto < self.applied:  # going back: build the earlier state again, in one step for the readers
                    for table in TABLES:
                        conn.execute(f"DELETE FROM {table}")
                    self.applied = 0
                for change in self.recording.changes[self.applied:upto]:
                    _put(conn, change.table, change.row)
                conn.execute("COMMIT")
            finally:
                conn.close()
            self.applied = upto
        if self.index == len(self.stretches) - 1 and self.offset >= s.seconds and not self.done:
            self._write_notes(self.recording.notes)
            self.done = True

    async def advance(self, seconds: float) -> None:
        """Move the replay on by `seconds`; it stops where the person has to answer."""
        async with self.lock:
            if not self.started or self.done:
                return
            self.offset += seconds
            while self.offset > self.stretch.seconds and not self.stretch.hold and self.index < len(self.stretches) - 1:
                self.offset -= self.stretch.seconds
                self.index += 1
            self.offset = min(self.offset, self.stretch.seconds)
            await asyncio.to_thread(self._apply)

    async def start(self) -> None:
        async with self.lock:
            if self.started:
                raise HTTPException(409, "The demo is already playing. Restart it from the demo bar.")
            self.started = True
            await asyncio.to_thread(self._apply)

    async def release(self) -> None:
        """The person answered: go on."""
        async with self.lock:
            if not self.waiting:
                raise HTTPException(409, "The investigation is not waiting for this.")
            self.index, self.offset = self.index + 1, 0.0
            await asyncio.to_thread(self._apply)

    def _first(self, index: int) -> int:
        """Where the stage of this stretch begins (a stage cut by a quota wait has two stretches)."""
        while index > 0 and self._same_stage(index - 1, index):
            index -= 1
        return index

    def _same_stage(self, a: int, b: int) -> bool:
        first, second = self.stretches[a], self.stretches[b]
        return (first.stage, first.round) == (second.stage, second.round) and not first.hold

    async def next(self) -> None:
        """Skip to the next stage, to the question this one ends with, or past it."""
        if self.waiting:
            await self.release()
            return
        async with self.lock:
            if not self.started or self.done:
                return
            last = self.index
            while last < len(self.stretches) - 1 and self._same_stage(last, last + 1):
                last += 1
            if self.stretches[last].hold or last == len(self.stretches) - 1:
                self.index, self.offset = last, self.stretches[last].seconds
            else:
                self.index, self.offset = last + 1, 0.0
            await asyncio.to_thread(self._apply)

    async def back(self) -> None:
        """To the beginning of the stage before this one, across rounds too."""
        async with self.lock:
            if not self.started:
                return
            first = self._first(self.index)
            self.index, self.offset = self._first(first - 1) if first else 0, 0.0
            if self.done:
                self.done = False
                await asyncio.to_thread(self._write_notes, [])
            await asyncio.to_thread(self._apply)

    async def finish(self) -> None:
        async with self.lock:
            self.started = True
            self.index = len(self.stretches) - 1
            self.offset = self.stretch.seconds
            await asyncio.to_thread(self._apply)

    async def restart(self) -> None:
        async with self.lock:
            await asyncio.to_thread(self._reset)

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        last = loop.time()
        while True:
            await asyncio.sleep(TICK)
            now = loop.time()
            if self.playing:
                await self.advance((now - last) * self.speed)
            last = now


# ---------- API ----------

class Control(BaseModel):
    action: Literal["play", "pause", "back", "next", "report", "restart"] | None = None
    speed: float | None = Field(default=None, ge=0.25, le=16)


_WRITES = re.compile(r"/api/(demo|investigations|investigations/\d+/(answers|plan|problem|safety/acknowledge))")


def install(app: FastAPI, player: Player) -> None:
    """The demo's routes. Call it before the research router is added: the first match wins."""
    from .research import api as research_api

    router = APIRouter(prefix="/api", tags=["demo"])

    @app.middleware("http")
    async def read_only(request: Request, call_next):
        path = request.url.path
        writes = request.method not in ("GET", "HEAD", "OPTIONS") and not _WRITES.fullmatch(path)
        if path.startswith("/api/") and (writes or path.endswith("/peek")):  # peek asks PubMed
            return JSONResponse({"detail": "This is a demo replay: nothing can be changed here."}, 403)
        return await call_next(request)

    @router.get("/demo")
    async def state() -> dict:
        return player.state()

    @router.post("/demo")
    async def control(body: Control) -> dict:
        if body.speed is not None:
            player.speed = body.speed
        if body.action in ("play", "pause"):
            player.playing = body.action == "play"
        elif body.action == "restart":
            await player.restart()
        elif body.action == "report":
            await player.finish()
        elif body.action == "back":
            await player.back()
        elif body.action == "next":
            await player.next()
        return player.state()

    @router.post("/investigations", status_code=201)
    async def create() -> dict:
        await player.start()
        return {"id": player.recording.investigation["id"]}

    @router.get("/investigations/{investigation_id}")
    def get_investigation(investigation_id: int) -> dict:
        return {**research_api.get_investigation(investigation_id, research_api.service()), "demo": player.saved_input()}

    async def answer(investigation_id: int) -> dict:
        await player.release()
        return {"id": investigation_id}

    for method, path in (("POST", "answers"), ("PUT", "plan"), ("PUT", "problem"), ("POST", "safety/acknowledge")):
        router.add_api_route(f"/investigations/{{investigation_id}}/{path}", answer, methods=[method])
    app.include_router(router)


def from_env() -> Player | None:
    if os.environ.get("HELIX_DEMO") != "1":
        return None
    try:
        return Player(Path(settings.data_dir), minutes=float(os.environ.get("HELIX_DEMO_MINUTES") or DEFAULT_MINUTES))
    except LockHeld:
        raise SystemExit("This demo is already playing in another window. Stop it there first.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="npm run demo:save --", description="Save a finished investigation as a demo.")
    parser.add_argument("investigation", type=int, help="its number, e.g. 5")
    args = parser.parse_args(argv)
    data_dir = Path(settings.data_dir)
    try:
        counts = save(args.investigation, data_dir=data_dir)
    except ValueError as exc:
        print(exc)
        return 1
    print(f"Saved demo {args.investigation}: {counts['research_tasks']} tasks, {counts['events']} events, "
          f"{counts['paper_reads']} papers, {counts['evidence_claims']} findings.\n"
          f"Play it:          npm run demo -- {args.investigation}\n"
          f"Change the texts: edit {wording_path(data_dir, args.investigation)}, then save again.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
