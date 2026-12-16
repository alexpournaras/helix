import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { onDemoSeek } from "../../components/DemoBar.jsx";

// Load once, then reload whenever `deps` change or `every` ms pass (null = no polling).
export function useData(load, deps = [], every = null) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const loadRef = useRef(load);
  loadRef.current = load;
  const reload = useCallback(async () => {
    try {
      const data = await loadRef.current();
      setState({ data, error: null, loading: false });
    } catch (err) {
      setState((s) => ({ ...s, error: err.message, loading: false }));
    }
  }, []);
  useEffect(() => {
    setState((s) => ({ ...s, loading: true }));
    reload();
    if (!every) return undefined;
    const t = setInterval(reload, every);
    return () => clearInterval(t);
  }, [...deps, every]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => onDemoSeek(reload), [reload]);
  return { ...state, reload };
}

// The pipeline's stages (B4), grouped into the phases StageProgress shows.
export const PHASES = [
  { label: "Intake and safety", stages: ["intake", "safety", "safety_finalize", "grounding", "questions", "brief_update"] },
  { label: "Plan", stages: ["planning", "querying"] },
  { label: "Search", stages: ["searching", "prefiltering", "screening", "selecting", "fetching"] },
  { label: "Read", stages: ["reading", "verifying"] },
  { label: "Evidence", stages: ["mapping", "grouping", "confirming", "matrix", "fitting", "analyzing", "gaps"] },
  { label: "Report", stages: ["synthesis", "critique", "revising", "final_check", "finalizing"] },
];

export const human = (s) => (s == null ? "–" : String(s).replace(/_/g, " "));

export const STATUS_TONE = {
  active: "badge-cyan", waiting_user: "badge-warn", paused: "", complete: "badge-ok", cancelled: "", failed: "badge-bad",
};
export const OUTCOME_TONE = { findings: "badge-ok", insufficient_evidence: "badge-warn", incomplete: "badge-warn", safety_stop: "badge-bad" };
export const SAFETY_TONE = { none: "badge-ok", routine_review: "", soon: "badge-warn", urgent: "badge-bad", emergency: "badge-bad" };
export const TRUST_TONE = { curated: "badge-ok", verified: "badge-cyan", partial: "badge-warn", proposed: "" };

export function Badge({ tone = "", children, title }) {
  return <span className={`badge ${tone}`} title={title}>{children}</span>;
}

export function StatusBadge({ status }) {
  return <Badge tone={STATUS_TONE[status] ?? ""}>{status === "waiting_user" ? "waiting for you" : human(status)}</Badge>;
}

export function OutcomeBadge({ outcome }) {
  if (!outcome) return null;
  return <Badge tone={OUTCOME_TONE[outcome] ?? ""}>{human(outcome)}</Badge>;
}

export const fmtInt = (n) => (n == null ? "–" : Number(n).toLocaleString("en-US"));
export const fmtTokens = (n) => (n == null ? "–" : n >= 1e6 ? `${(n / 1e6).toFixed(2)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}k` : String(n));
export const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString() : "–");
export const fmtUsd = (n) => (n == null ? "–" : `$${Number(n).toFixed(2)}`);
export function fmtSeconds(s) {
  if (s == null) return "–";
  const m = Math.floor(s / 60);
  return m ? `${m} min ${Math.round(s % 60)} s` : `${Math.round(s)} s`;
}

export function Markdown({ children }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={{ a: (p) => <a {...p} target="_blank" rel="noreferrer" /> }}>
        {children || ""}
      </ReactMarkdown>
    </div>
  );
}

export function Json({ value }) {
  if (value == null || (Array.isArray(value) && !value.length)) return <span className="muted">–</span>;
  return <pre className="json">{JSON.stringify(value, null, 2)}</pre>;
}

export function Loading({ what = "Loading…" }) {
  return <p className="muted pad">{what}</p>;
}

export function ErrorLine({ error }) {
  return error ? <p className="bad pad" role="alert">{error}</p> : null;
}

// A compact table. `cols`: [{ key, label, render?(row), className? }].
export function Table({ rows, cols, empty = "Nothing yet.", onRow, rowKey = (r) => r.id }) {
  if (!rows?.length) return <p className="muted pad">{empty}</p>;
  return (
    <div className="data-table-wrap tall">
      <table className="data-table">
        <thead>
          <tr>{cols.map((c) => <th key={c.key}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={rowKey(r) ?? i} onClick={onRow ? () => onRow(r) : undefined} className={onRow ? "clickable" : undefined}>
              {cols.map((c) => <td key={c.key} className={c.className}>{c.render ? c.render(r) : r[c.key] ?? "–"}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// Show a sentence ID list (U3, A1…) as the person's own words when they are known.
export function Cited({ segIds, segments }) {
  if (!segIds?.length) return null;
  const byId = Object.fromEntries((segments ?? []).map((s) => [s.seg_id, s]));
  return (
    <span className="cited">
      {segIds.map((id) => (
        <span key={id} className="seg" title={byId[id]?.text_en || byId[id]?.text || id}>{id}</span>
      ))}
    </span>
  );
}

// A question with set answers (yes / no / not sure, or options) can carry an optional note. The API takes one text per
// question, so the note joins the choice ("Yes. Only in the morning"); a note without a choice is sent alone.
export function withNotes(answers, notes) {
  const out = { ...answers };
  for (const [id, raw] of Object.entries(notes)) {
    const note = (raw || "").trim();
    if (!note) continue;
    const choice = (out[id] || "").trim();
    out[id] = choice ? `${choice}${/[.!?]$/.test(choice) ? "" : "."} ${note}` : note;
  }
  return out;
}
