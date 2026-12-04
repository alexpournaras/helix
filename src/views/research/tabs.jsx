import { useRef, useState } from "react";
import { Download, FileText, RotateCcw } from "lucide-react";
import { api } from "../../api.js";
import { Card } from "../../components/ui.jsx";
import {
  Badge, Cited, ErrorLine, Json, Loading, Markdown, SAFETY_TONE, TRUST_TONE, Table, fmtInt, fmtSeconds, fmtTime,
  fmtTokens, fmtUsd, human, useData,
} from "./common.jsx";

// Reload a tab's data while the investigation is moving (every 5 s when active, else once).
const pollFor = (inv) => (inv.status === "active" ? 5000 : null);

function Section({ title, description, actions, children, flush = true }) {
  return <Card title={title} description={description} actions={actions} className="mb" flush={flush}>{children}</Card>;
}

function Kv({ rows }) {
  return (
    <dl className="kv">
      {rows.filter(Boolean).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
    </dl>
  );
}

// ---------- Overview: timeline, events, usage, providers, independence ----------

export function OverviewTab({ inv }) {
  const events = useData(() => api.research.data(inv.id, "events", { limit: 2000 }), [inv.id], pollFor(inv));
  const u = inv.usage ?? {};
  const lim = inv.limits ?? {};
  const timeline = (events.data?.items ?? []).filter((e) => ["stage", "waiting", "resolved", "complete", "failed", "status", "guard", "round", "created"].includes(e.kind));
  return (
    <div className="split">
      <Section title="Timeline" description="Stage changes, waits and the end.">
        {events.loading && !events.data ? <Loading /> : (
          <ol className="timeline">
            {timeline.map((e) => (
              <li key={e.id} className={`tl-${e.level}`}>
                <time className="muted small">{fmtTime(e.at)}</time>
                <span><strong>{human(e.kind)}</strong> {human(e.message)}</span>
              </li>
            ))}
          </ol>
        )}
      </Section>
      <div>
        <Section title="Usage">
          <Kv rows={[
            ["Tokens", `${fmtTokens(u.tokens)}${lim.max_tokens ? ` of ${fmtTokens(lim.max_tokens)}` : ""} (${fmtTokens(u.input_tokens)} in, ${fmtTokens(u.output_tokens)} out)`],
            ["Cached input", fmtTokens(u.cached_input_tokens)],
            ["Model calls", `${fmtInt(u.calls)} (${fmtInt(u.cached_calls)} from cache)`],
            ["Cost at list price", `${fmtUsd(u.cost)}${lim.max_cost_usd ? ` of ${fmtUsd(lim.max_cost_usd)} limit` : ""}`],
            ["Candidates / screened", `${fmtInt(u.candidates)} / ${fmtInt(u.screened)}`],
            ["Papers read", `${fmtInt(u.papers_read)}${lim.max_papers ? ` of ${fmtInt(lim.max_papers)} max` : ""}${lim.max_rounds ? ` · up to ${lim.max_rounds} round${lim.max_rounds === 1 ? "" : "s"}` : ""}`],
            ["Active time", fmtSeconds(u.active_seconds)],
          ]} />
        </Section>
        <Section title="Providers" description="Who received this investigation's text.">
          <Table rows={u.by_model ?? []} rowKey={(r) => `${r.provider}/${r.model}`} cols={[
            { key: "provider", label: "Provider" }, { key: "model", label: "Model", className: "mono" },
            { key: "calls", label: "Calls" }, { key: "t", label: "Tokens", render: (r) => fmtTokens(r.input_tokens + r.output_tokens) },
          ]} empty="No model calls yet." />
        </Section>
        <Section title="Independence" description="How independent each check is (B6).">
          <Kv rows={Object.entries(inv.independence ?? {}).filter(([, v]) => v !== "single").map(([role, v]) => [role, human(v)])} />
          {!Object.values(inv.independence ?? {}).some((v) => v !== "single") && <p className="muted pad">Every role runs a single model.</p>}
        </Section>
      </div>
    </div>
  );
}

// ---------- Case: brief, segments, complaints, populations, unknowns, Q&A, safety ----------

function Fact({ label, fact, segments }) {
  if (!fact) return null;
  return (
    <div className="fact">
      <span className="fact-label">{label}</span>
      <span>{fact.text}{fact.implied && <Badge tone="badge-warn">implied</Badge>} <Cited segIds={fact.seg_ids} segments={segments} /></span>
    </div>
  );
}

export function CaseTab({ inv }) {
  const b = inv.brief?.data ?? {};
  const segs = inv.segments ?? [];
  const check = inv.brief?.check_results;
  const answered = (inv.questions ?? []).filter((q) => q.status !== "open");
  return (
    <>
      <Section title="The problem" description={`As the person wrote it · version ${inv.problem_version}${inv.problem_lang && inv.problem_lang !== "en" ? ` · ${inv.problem_lang}` : ""}`} flush={false}>
        <p className="problem-text">{inv.problem_text}</p>
        {inv.problem_text_en && inv.problem_text_en !== inv.problem_text && (
          <><h3 className="sub">In English</h3><p className="problem-text">{inv.problem_text_en}</p></>
        )}
      </Section>
      <div className="split">
        <Section title="Case brief" description={`Version ${inv.brief?.version ?? "–"} · problem version ${inv.problem_version}`} flush={false}>
          <Fact label="Chief complaint" fact={b.chief_complaint} segments={segs} />
          {(b.symptoms ?? []).map((s, i) => (
            <div key={i} className="symptom">
              <Fact label="Symptom" fact={s.name} segments={segs} />
              {["body_site", "laterality", "onset", "duration", "frequency", "pattern", "character", "severity", "triggers", "relievers"].map((k) =>
                <Fact key={k} label={human(k)} fact={s[k]} segments={segs} />)}
            </div>
          ))}
          {["associated_symptoms", "stated_negatives", "chronic_conditions", "medications", "allergies", "family_history", "travel", "recent_infections", "vitals_and_tests"].map((k) =>
            (b[k] ?? []).map((f, i) => <Fact key={k + i} label={human(k)} fact={f} segments={segs} />))}
          {Object.entries(b.demographics ?? {}).map(([k, f]) => <Fact key={k} label={human(k)} fact={f} segments={segs} />)}
          <h3 className="sub">Case features</h3>
          {(b.case_features ?? []).map((f) => <Fact key={f.key} label={f.key} fact={f} segments={segs} />)}
          <h3 className="sub">Unknowns</h3>
          <ul className="plain">{(b.unknowns ?? []).map((u) => <li key={u.key}>{u.text} <span className="muted small">priority {u.priority}</span></li>)}</ul>
        </Section>
        <div>
          <Section title="Complaints" flush={false}>
            {(inv.complaints ?? []).map((c) => (
              <div key={c.key} className="complaint">
                <strong>{c.text}</strong> <Cited segIds={c.seg_ids} segments={segs} />
                <div className="tags-row">{(c.mesh ?? []).map((m) => <Badge key={m.ui} tone="badge-cyan" title={m.tree_numbers?.join(", ")}>{m.name} · {m.ui}</Badge>)}</div>
              </div>
            ))}
            <p className="mt"><span className="muted">Body systems:</span> {(inv.systems ?? []).map(human).join(", ") || "–"}</p>
            <p><span className="muted">Special populations:</span> {(inv.special_populations ?? []).map(human).join(", ") || "none"}</p>
          </Section>
          <Section title="Safety review" actions={inv.safety && <Badge tone={SAFETY_TONE[inv.safety.level]}>{human(inv.safety.level)}</Badge>} flush={false}>
            {inv.safety ? <Markdown>{inv.safety.recommendation}</Markdown> : <p className="muted">Not reviewed yet.</p>}
            {inv.safety?.acknowledged_at && <p className="muted small mt">Acknowledged {fmtTime(inv.safety.acknowledged_at)}</p>}
          </Section>
          {check && (
            <Section title="Brief check" description={`${check.model ?? ""}: ${Object.entries(check.counts ?? {}).map(([k, v]) => `${v} ${human(k)}`).join(", ")}`}>
              <Table rows={(check.items ?? []).filter((x) => x.verdict !== "stated")} rowKey={(r) => r.path} empty="Every fact is stated by the person." cols={[
                { key: "path", label: "Fact", className: "mono" }, { key: "verdict", label: "Verdict", render: (r) => human(r.verdict) }, { key: "reason", label: "Reason" },
              ]} />
            </Section>
          )}
        </div>
      </div>
      <Section title="Questions and answers">
        <Table rows={answered} cols={[
          { key: "text", label: "Question" }, { key: "origin", label: "From", render: (r) => human(r.origin) },
          { key: "answer", label: "Answer", render: (r) => (r.status === "skipped" ? <span className="muted">skipped</span> : r.answer) },
        ]} empty="No questions answered yet." />
      </Section>
      <Section title="The person's words" description="Original sentences and their English text.">
        <Table rows={segs} rowKey={(r) => r.seg_id} cols={[
          { key: "seg_id", label: "ID", className: "mono" }, { key: "origin", label: "From", render: (r) => human(r.origin) },
          { key: "text", label: "Original" }, { key: "text_en", label: "English", render: (r) => r.text_en || <span className="muted">same</span> },
        ]} />
      </Section>
    </>
  );
}

// ---------- Knowledge: items with trust and sources, grounding gaps ----------

function Attestations({ inv, item }) {
  const { data, loading } = useData(() => api.research.attestations(inv.id, item.id), [item.id]);
  if (loading && !data) return <Loading />;
  if (!data?.length) return <p className="muted small">No source quotes (from a curated pack or the floor).</p>;
  return (
    <ul className="quotes">
      {data.map((a) => (
        <li key={a.id}>
          <blockquote>{a.quote}</blockquote>
          <span className="muted small">Paper {a.literature_id ?? "–"} · {human(a.verdict)}</span>
        </li>
      ))}
    </ul>
  );
}

const KNOWLEDGE_KINDS = ["red_flag", "differential", "history_item", "evaluation", "management_topic", "disagreement"];

export function KnowledgeTab({ inv }) {
  const items = useData(() => api.research.data(inv.id, "knowledge"), [inv.id], pollFor(inv));
  const grounding = useData(() => api.research.data(inv.id, "grounding"), [inv.id], pollFor(inv));
  const [open, setOpen] = useState(null);
  const all = (items.data?.items ?? []).filter((k) => k.status === "active");
  const kinds = [...KNOWLEDGE_KINDS, ...new Set(all.map((k) => k.kind).filter((k) => !KNOWLEDGE_KINDS.includes(k)))];
  return (
    <>
      <Section title="Grounding" description="Guidelines and reviews found for each complaint; reused results come from the cache.">
        <Table rows={grounding.data ?? []} cols={[
          { key: "complaint_key", label: "Complaint", className: "mono" }, { key: "population", label: "Population", render: (r) => human(r.population) },
          { key: "status", label: "Status", render: (r) => <Badge tone={r.status === "ok" ? "badge-ok" : "badge-warn"}>{r.status}</Badge> },
          { key: "gap_reason", label: "Gap", render: (r) => r.gap_reason || "–" },
          { key: "reused_from", label: "Reused", render: (r) => (r.reused_from ? "from cache" : "new") },
        ]} empty="Not grounded yet." />
      </Section>
      {items.loading && !items.data ? <Loading /> : kinds.map((kind) => {
        const rows = all.filter((k) => k.kind === kind);
        if (!rows.length) return null;
        return (
          <Section key={kind} title={human(kind)} description={`${rows.length} items`}>
            <ul className="k-list">
              {rows.map((k) => (
                <li key={k.id}>
                  <button type="button" className="k-row" onClick={() => setOpen(open === k.id ? null : k.id)} aria-expanded={open === k.id}>
                    <span>{k.text}</span>
                    <span className="k-meta">
                      <Badge tone={TRUST_TONE[k.trust]}>{k.trust}</Badge>
                      <span className="muted small">{human(k.origin)} · {k.attestations} source{k.attestations === 1 ? "" : "s"}</span>
                    </span>
                  </button>
                  {open === k.id && (
                    <div className="k-detail">
                      <Json value={k.attributes} />
                      <Attestations inv={inv} item={k} />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </Section>
        );
      })}
    </>
  );
}

// ---------- Plan: hypotheses, coverage, uncovered features, queries ----------

export function PlanTab({ inv }) {
  const coverage = useData(() => api.research.data(inv.id, "coverage"), [inv.id], pollFor(inv));
  const queries = useData(() => api.research.data(inv.id, "queries"), [inv.id], pollFor(inv));
  const hyps = inv.hypotheses ?? [];
  return (
    <>
      <Section title="Hypotheses">
        <Table rows={hyps} cols={[
          { key: "title", label: "Hypothesis", render: (h) => <><strong>{h.title}</strong><span className="muted small block">{h.description}</span></> },
          { key: "kind", label: "Kind", render: (h) => <Badge tone={h.kind === "red_flag" ? "badge-bad" : ""}>{human(h.kind)}</Badge> },
          { key: "prior", label: "Prior", render: (h) => human(h.prior) },
          { key: "explains", label: "Explains", render: (h) => (h.features_explained ?? []).join(", ") || "–" },
          { key: "status", label: "Status", render: (h) => (h.status === "active" ? human(h.origin) : `${h.status}: ${h.retired_reason ?? ""}`) },
        ]} empty="No plan yet." />
      </Section>
      <Section title="Coverage" description="Each differential item from the knowledge: a hypothesis, or excluded and why.">
        <Table rows={coverage.data?.items ?? []} rowKey={(r) => r.item_id} cols={[
          { key: "text", label: "Item" }, { key: "decision", label: "Decision", render: (r) => <Badge tone={r.decision === "excluded" ? "badge-warn" : "badge-ok"}>{r.decision}</Badge> },
          { key: "hypothesis_key", label: "Hypothesis", className: "mono" }, { key: "reason", label: "Reason" },
        ]} empty="No coverage decisions yet." />
        {!!coverage.data?.uncovered?.length && (
          <div className="pad">
            <h3 className="sub">Features no hypothesis explains</h3>
            <ul className="plain">{coverage.data.uncovered.map((u) => <li key={u.feature_key}><code>{u.feature_key}</code> {u.reason}</li>)}</ul>
          </div>
        )}
      </Section>
      <Section title="Queries" description={`${queries.data?.length ?? 0} searches`}>
        <Table rows={queries.data ?? []} cols={[
          { key: "round", label: "Round" }, { key: "source", label: "Source" }, { key: "query", label: "Query", className: "mono wrap" },
          { key: "hit_count", label: "Hits" }, { key: "status", label: "Status" },
        ]} empty="No queries yet." />
      </Section>
    </>
  );
}

// ---------- Literature: candidates with votes, provenance and score ----------

function Breakdown({ value }) {
  if (!value) return "–";
  return (
    <span className="breakdown" title={Object.entries(value).map(([k, v]) => `${k}: ${v}`).join("\n")}>
      {Object.entries(value).filter(([, v]) => v).map(([k, v]) => (
        <span key={k} style={{ flexGrow: v }} className={`bd-${k}`} />
      ))}
    </span>
  );
}

export function LiteratureTab({ inv, link }) {
  const [page, setPage] = useState(0);
  const size = 100;
  const cands = useData(() => api.research.data(inv.id, "candidates", { limit: size, offset: page * size }), [inv.id, page], pollFor(inv));
  const papers = useData(() => api.research.data(inv.id, "papers"), [inv.id], pollFor(inv));
  const [open, setOpen] = useState(null);
  const total = cands.data?.total ?? 0;
  return (
    <>
      <Section title="Papers read" description={`${papers.data?.length ?? 0} papers`}>
        <Table rows={papers.data ?? []} cols={[
          { key: "title", label: "Paper", render: (p) => (p.literature_id ? <a className="link" {...link(`/literature?open=${p.literature_id}`)}>{p.title}</a> : p.title) },
          { key: "year", label: "Year" }, { key: "round", label: "Round" }, { key: "scope", label: "Read", render: (p) => human(p.scope) },
          { key: "fulltext_source", label: "Full text", render: (p) => p.fulltext_source || <span className="muted">abstract</span> },
          { key: "status", label: "Status" },
        ]} empty="No papers read yet." />
      </Section>
      <Section title="Candidates" description={`${fmtInt(total)} found; ranked by score`}
               actions={total > size && (
                 <div className="pager">
                   <button className="btn btn-sm" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
                   <span className="muted small">{page * size + 1}–{Math.min(total, (page + 1) * size)}</span>
                   <button className="btn btn-sm" disabled={(page + 1) * size >= total} onClick={() => setPage(page + 1)}>Next</button>
                 </div>
               )}>
        <Table rows={cands.data?.items ?? []} onRow={(r) => setOpen(open === r.id ? null : r.id)} cols={[
          { key: "title", label: "Title", render: (c) => (
            <>
              {c.title}
              {open === c.id && (
                <div className="cand-detail">
                  {(c.votes ?? []).map((v, i) => (
                    <p key={i} className="small"><strong>{v.model}</strong>: {human(v.decision)}, relevance {v.relevance} – {v.reason}</p>
                  ))}
                  {c.reason && <p className="small muted">{c.reason}</p>}
                  <Json value={c.score_breakdown} />
                </div>
              )}
            </>
          ) },
          { key: "year", label: "Year" },
          { key: "found_via", label: "Found via", render: (c) => human(c.found_via) },
          { key: "decision", label: "Screening", render: (c) => (c.decision ? <Badge tone={c.decision === "include" ? "badge-ok" : ""}>{c.decision}</Badge> : c.prefilter_reason ? <span className="muted small">{human(c.prefilter_reason)}</span> : "–") },
          { key: "score", label: "Score", render: (c) => (c.score == null ? "–" : <span className="score">{c.score.toFixed(2)} <Breakdown value={c.score_breakdown} /></span>) },
          { key: "selected_round", label: "Selected", render: (c) => (c.selected_round ? `round ${c.selected_round}` : "–") },
        ]} empty="No candidates yet." />
      </Section>
    </>
  );
}

// ---------- Evidence: claims, agreement, votes, quotes ----------

function Votes({ inv, claim }) {
  const { data, loading } = useData(() => api.research.votes(inv.id, claim.id), [claim.id]);
  if (loading && !data) return <Loading />;
  return (
    <Table rows={data ?? []} cols={[
      { key: "stage", label: "Stage" }, { key: "model", label: "Model", className: "mono" },
      { key: "verdict", label: "Verdict", render: (v) => human(v.verdict) }, { key: "reason", label: "Reason" },
    ]} empty="No votes." />
  );
}

export function EvidenceTab({ inv }) {
  const [status, setStatus] = useState("active");
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState(null);
  const size = 100;
  const claims = useData(() => api.research.data(inv.id, "claims", { status, limit: size, offset: page * size }), [inv.id, status, page], pollFor(inv));
  const total = claims.data?.total ?? 0;
  return (
    <Section title="Claims" description={`${fmtInt(total)} ${status} claims, each with its quote`}
             actions={(
               <div className="pager">
                 <select className="input select select-sm" value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }} aria-label="Claim status">
                   {["active", "rejected", "superseded", "pending"].map((s) => <option key={s} value={s}>{s}</option>)}
                 </select>
                 {total > size && <>
                   <button className="btn btn-sm" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
                   <button className="btn btn-sm" disabled={(page + 1) * size >= total} onClick={() => setPage(page + 1)}>Next</button>
                 </>}
               </div>
             )}>
      {claims.loading && !claims.data ? <Loading /> : !claims.data?.items?.length ? <p className="muted pad">No claims.</p> : (
        <ul className="claims">
          {claims.data.items.map((c) => (
            <li key={c.id}>
              <button type="button" className="claim-row" onClick={() => setOpen(open === c.id ? null : c.id)} aria-expanded={open === c.id}>
                <span className="mono muted">C{c.id}</span>
                <span className="claim-text">{c.claim}</span>
                <span className="claim-meta">
                  <Badge tone={c.verification === "supported" ? "badge-ok" : c.verification === "partial" ? "badge-warn" : ""}>{human(c.verification)}</Badge>
                  {c.escalated ? <Badge tone="badge-warn">escalated</Badge> : null}
                  {c.adjudicated ? <Badge>adjudicated</Badge> : null}
                </span>
              </button>
              {open === c.id && (
                <div className="claim-detail">
                  <blockquote>{c.quote}</blockquote>
                  <p className="muted small">
                    Paper {c.literature_id} · {c.section_title || "no section"}{c.pages ? ` · p. ${c.pages}` : ""} · {human(c.evidence_type)}
                    {c.design ? ` · ${human(c.design)}` : ""}{c.n ? ` · n = ${c.n}` : ""} · agreement {human(c.agreement)}
                  </p>
                  {!!c.links?.length && (
                    <p className="small">{c.links.map((l) => <Badge key={l.hypothesis_id} tone={l.direction === "supports" ? "badge-ok" : l.direction === "contradicts" ? "badge-bad" : ""}>{human(l.direction)} {l.hypothesis_key}</Badge>)}</p>
                  )}
                  <Votes inv={inv} claim={c} />
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

// ---------- Matrix: three ratings with reasons, studies, fit grid ----------

const FIT_TONE = { explains: "fit-yes", compatible: "fit-ok", against: "fit-no", unknown: "fit-unknown" };

export function MatrixTab({ inv }) {
  const m = useData(() => api.research.data(inv.id, "matrix"), [inv.id], pollFor(inv));
  const studies = useData(() => api.research.data(inv.id, "studies"), [inv.id], pollFor(inv));
  if (m.loading && !m.data) return <Loading />;
  const hyps = (m.data?.hypotheses ?? []).filter((h) => h.status === "active");
  const fit = m.data?.fit ?? [];
  const lastRound = Math.max(0, ...fit.map((f) => f.round));
  const current = fit.filter((f) => f.round === lastRound);
  const features = [...new Set(current.map((f) => f.feature_key))];
  const cell = (feature, hid) => current.find((f) => f.feature_key === feature && f.hypothesis_id === hid);
  const analysis = (hid) => (m.data?.analyses ?? []).filter((a) => a.hypothesis_id === hid).at(-1)?.data;
  return (
    <>
      <Section title="Ratings" description="Direction of the evidence, its certainty, and how well the case fits.">
        <Table rows={hyps} cols={[
          { key: "title", label: "Hypothesis", render: (h) => <><strong>{h.title}</strong>{h.kind === "red_flag" && <> <Badge tone="badge-bad">must rule out</Badge></>}</> },
          { key: "direction", label: "Direction", render: (h) => human(h.direction) },
          { key: "certainty", label: "Certainty", render: (h) => <span title={(h.ratings?.downgrades ?? []).map((d) => (typeof d === "string" ? d : d.reason ?? JSON.stringify(d))).join("\n")}>{human(h.certainty)}{h.ratings?.start ? <span className="muted small"> (from {h.ratings.start})</span> : null}</span> },
          { key: "case_fit", label: "Case fit", render: (h) => human(h.case_fit) },
          { key: "units", label: "Studies", render: (h) => `${h.ratings?.units?.supports?.length ?? 0} for · ${h.ratings?.units?.contradicts?.length ?? 0} against` },
        ]} empty="The matrix isn't built yet." />
      </Section>
      {!!features.length && (
        <Section title="Fit grid" description={`Each case feature against each hypothesis (round ${lastRound}). Hover a cell for the reason.`}>
          <div className="data-table-wrap tall">
            <table className="data-table fit-grid">
              <thead><tr><th>Feature</th>{hyps.map((h) => <th key={h.id} title={h.title}>{h.key}</th>)}</tr></thead>
              <tbody>
                {features.map((f) => (
                  <tr key={f}>
                    <td className="mono">{f}</td>
                    {hyps.map((h) => {
                      const c = cell(f, h.id);
                      return <td key={h.id} className={FIT_TONE[c?.fit] ?? ""} title={c ? `${c.reason}${c.claim_ids?.length ? `\nClaims: ${c.claim_ids.join(", ")}` : ""}` : ""}>{c ? human(c.fit) : "–"}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}
      {hyps.map((h) => {
        const a = analysis(h.id);
        if (!a) return null;
        return (
          <Section key={h.id} title={h.title} description="Analysis" flush={false}>
            <ul className="plain">
              {(a.statements ?? []).map((s, i) => (
                <li key={i}>{s.text} {!!s.claim_ids?.length && <span className="muted small">[{s.claim_ids.map((c) => `C${c}`).join(", ")}]</span>}</li>
              ))}
            </ul>
            {!!a.open_questions?.length && <><h3 className="sub">Open questions</h3><ul className="plain">{a.open_questions.map((q, i) => <li key={i}>{typeof q === "string" ? q : q.text}</li>)}</ul></>}
          </Section>
        );
      })}
      <Section title="Studies" description="Papers grouped by the study they report (so one study counts once).">
        <Table rows={studies.data ?? []} cols={[
          { key: "label", label: "Study" }, { key: "kind", label: "Kind", render: (s) => human(s.kind) },
          { key: "read_ids", label: "Papers", render: (s) => s.read_ids.length }, { key: "round", label: "Round" },
        ]} empty="No studies yet." />
      </Section>
      {!!m.data?.gaps?.length && (
        <Section title="Gaps" description="After each round: go on with a second round, or stop.">
          <Table rows={m.data.gaps} cols={[
            { key: "round", label: "Round" }, { key: "decision", label: "Decision", render: (g) => human(g.decision) }, { key: "reason", label: "Reason" },
          ]} />
        </Section>
      )}
    </>
  );
}

// ---------- Report: versions, rendered Markdown, issues, final check, support, download ----------

// PDF through the browser's print dialog ("Save as PDF"): the rendered report in a clean print layout, in a hidden
// frame. The HTML is react-markdown's output (no raw HTML from the report), so it is safe to copy.
const PRINT_CSS = `
  @page { margin: 18mm 16mm; }
  body { font: 11pt/1.5 Georgia, "Times New Roman", serif; color: #111; background: #fff; margin: 0; }
  h1 { font-size: 20pt; margin: 0 0 8pt; } h2 { font-size: 14pt; margin: 16pt 0 6pt; border-bottom: 1px solid #ccc; }
  h3 { font-size: 12pt; margin: 12pt 0 4pt; } h2, h3 { break-after: avoid; }
  p, li { orphans: 3; widows: 3; } a { color: #111; text-decoration: none; }
  blockquote { margin: 8pt 0; padding: 6pt 10pt; border-left: 3pt solid #999; background: #f5f5f5; }
  blockquote:first-of-type:has(strong:first-child) { border-left-color: #c00; background: #fdecec; }
  table { border-collapse: collapse; width: 100%; font-size: 9.5pt; } th, td { border: 1px solid #ccc; padding: 3pt 5pt; }
  code { font-size: 9.5pt; } sup { font-size: 7pt; }`;

const escapeHtml = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

function printReport(html, title) {
  const frame = document.createElement("iframe");
  Object.assign(frame.style, { position: "fixed", right: "0", bottom: "0", width: "0", height: "0", border: "0" });
  document.body.appendChild(frame);
  const doc = frame.contentDocument;
  doc.open();
  doc.write(`<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>` +
            `<style>${PRINT_CSS}</style></head><body>${html}</body></html>`);
  doc.close();
  const win = frame.contentWindow;
  win.addEventListener("afterprint", () => setTimeout(() => frame.remove(), 0));
  setTimeout(() => { win.focus(); win.print(); }, 50);
}

export function ReportTab({ inv }) {
  const list = useData(() => api.research.data(inv.id, "reports"), [inv.id], pollFor(inv));
  const versions = list.data ?? [];
  const [chosen, setChosen] = useState(null);
  const reportRef = useRef(null);
  const version = chosen ?? versions.at(-1)?.version;
  const report = useData(() => (version ? api.research.report(inv.id, version) : Promise.resolve(null)), [inv.id, version]);
  if (list.loading && !list.data) return <Loading />;
  if (!versions.length) return <p className="muted pad">No report yet. It is written after the evidence stages.</p>;
  const r = report.data;
  const issues = r?.issues ?? [];
  const support = r?.support_checks ?? [];
  const supportCounts = support.reduce((acc, s) => ({ ...acc, [s.verdict]: (acc[s.verdict] ?? 0) + 1 }), {});
  return (
    <>
      <div className="report-bar mb">
        <select className="input select select-sm" value={version} onChange={(e) => setChosen(Number(e.target.value))} aria-label="Report version">
          {versions.map((v) => <option key={v.version} value={v.version}>Version {v.version} · {human(v.kind)} · {human(v.status)}</option>)}
        </select>
        {r?.markdown && <a className="btn btn-sm" href={api.research.markdownUrl(inv.id, version)} download><Download size={14} /> Download Markdown</a>}
        {r?.markdown && (
          <button className="btn btn-sm" onClick={() => printReport(reportRef.current?.innerHTML ?? "",
            `Helix report – ${inv.title || `investigation ${inv.id}`} – v${version}`)}>
            <FileText size={14} /> Download PDF
          </button>
        )}
      </div>
      <div className="split">
        <Card className="mb report-card">
          {report.loading && !r ? <Loading /> : r?.markdown ? <div ref={reportRef}><Markdown>{r.markdown}</Markdown></div> : <p className="muted">This version has no Markdown yet.</p>}
        </Card>
        <div>
          <Section title="Final check" flush={false}>{r?.final_check ? <Json value={r.final_check} /> : <p className="muted">Not run.</p>}</Section>
          <Section title="Support check" description="Does each statement's evidence back it?" flush={false}>
            {support.length ? <p>{Object.entries(supportCounts).map(([k, n]) => `${n} ${human(k)}`).join(" · ")}</p> : <p className="muted">Not run.</p>}
          </Section>
          <Section title="Issues" description={`${issues.length} found by the critics and checks`}>
            <Table rows={issues} rowKey={(i) => `${i.statement_id}-${i.category}-${i.origin}-${i.note}`} cols={[
              { key: "statement_id", label: "Statement", className: "mono" },
              { key: "severity", label: "Severity", render: (i) => <Badge tone={i.severity === "critical" ? "badge-bad" : i.severity === "major" ? "badge-warn" : ""}>{i.severity}</Badge> },
              { key: "category", label: "Kind", render: (i) => human(i.category) }, { key: "note", label: "Note" },
            ]} empty="No issues." />
          </Section>
        </div>
      </div>
    </>
  );
}

// ---------- Log: events, model calls, tasks with Retry, rejected ----------

export function LogTab({ inv, reloadInv }) {
  const [view, setView] = useState("events");
  const events = useData(() => api.research.data(inv.id, "events", { limit: 2000 }), [inv.id], view === "events" ? pollFor(inv) : null);
  const calls = useData(() => (view === "calls" ? api.research.data(inv.id, "llm-calls", { limit: 2000 }) : Promise.resolve(null)), [inv.id, view]);
  const tasks = useData(() => (view === "tasks" ? api.research.data(inv.id, "tasks", { limit: 2000 }) : Promise.resolve(null)), [inv.id, view], view === "tasks" ? pollFor(inv) : null);
  const rejected = useData(() => (view === "rejected" ? api.research.data(inv.id, "rejected", { limit: 2000 }) : Promise.resolve(null)), [inv.id, view]);
  const [error, setError] = useState(null);
  const retry = async (t) => {
    setError(null);
    try { await api.research.retryTask(inv.id, t.id); tasks.reload(); reloadInv(); } catch (e) { setError(e.message); }
  };
  return (
    <>
      <div className="tabs mb" role="tablist" aria-label="Log">
        {[["events", "Events"], ["calls", "Model calls"], ["tasks", "Tasks"], ["rejected", "Rejected"]].map(([k, l]) => (
          <button key={k} type="button" role="tab" aria-selected={view === k} className={`tab${view === k ? " is-active" : ""}`} onClick={() => setView(k)}>{l}</button>
        ))}
      </div>
      <ErrorLine error={error} />
      <Card flush>
        {view === "events" && <Table rows={[...(events.data?.items ?? [])].reverse()} cols={[
          { key: "at", label: "Time", render: (e) => fmtTime(e.at), className: "nowrap" }, { key: "stage", label: "Stage", render: (e) => human(e.stage) },
          { key: "kind", label: "Event", render: (e) => <span className={e.level === "error" ? "bad" : e.level === "warning" ? "warn" : ""}>{human(e.kind)}</span> },
          { key: "message", label: "Message", className: "wrap" }, { key: "data", label: "Data", render: (e) => (e.data ? <code className="small">{JSON.stringify(e.data).slice(0, 160)}</code> : "") },
        ]} />}
        {view === "calls" && <Table rows={calls.data?.items ?? []} cols={[
          { key: "id", label: "#" }, { key: "step", label: "Step" }, { key: "role", label: "Role" }, { key: "model", label: "Model", className: "mono" },
          { key: "attempt_kind", label: "Attempt", render: (c) => human(c.attempt_kind) }, { key: "cached", label: "Cache", render: (c) => (c.cached ? "hit" : "") },
          { key: "tokens", label: "Tokens", render: (c) => `${fmtTokens(c.input_tokens)} / ${fmtTokens(c.output_tokens)}` },
          { key: "latency_ms", label: "Time", render: (c) => (c.latency_ms ? `${(c.latency_ms / 1000).toFixed(1)} s` : "–") },
          { key: "status", label: "Status", render: (c) => <span className={c.status === "ok" ? "" : "bad"}>{c.status}{c.error_kind ? ` (${c.error_kind})` : ""}</span> },
        ]} />}
        {view === "tasks" && <Table rows={tasks.data?.items ?? []} cols={[
          { key: "id", label: "#" }, { key: "step", label: "Step" }, { key: "key", label: "Key", className: "mono" },
          { key: "status", label: "Status", render: (t) => <span className={t.status === "failed" ? "bad" : ""}>{t.status}</span> },
          { key: "attempts", label: "Attempts" }, { key: "error", label: "Error / skip", render: (t) => t.error || t.skip_reason || "", className: "wrap" },
          { key: "retry", label: "", render: (t) => (["failed", "skipped"].includes(t.status) ? <button className="btn btn-sm" onClick={() => retry(t)}><RotateCcw size={13} /> Retry</button> : null) },
        ]} />}
        {view === "rejected" && <Table rows={rejected.data?.items ?? []} cols={[
          { key: "step", label: "Step" }, { key: "ref", label: "Ref", className: "mono" }, { key: "reason", label: "Reason", className: "wrap" },
          { key: "created_at", label: "Time", render: (r) => fmtTime(r.created_at) },
        ]} empty="Nothing rejected." />}
      </Card>
    </>
  );
}

