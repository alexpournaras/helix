import { useState } from "react";
import { AlertTriangle, Check, Pause, Play, RotateCcw, Square, Trash2 } from "lucide-react";
import { api } from "../../api.js";
import { Card } from "../../components/ui.jsx";
import { DEMO } from "../../components/DemoBar.jsx";
import { ViewSwitch } from "../../components/ViewSwitch.jsx";
import {
  Badge, ErrorLine, Loading, Markdown, OutcomeBadge, PHASES, SAFETY_TONE, StatusBadge, fmtTokens, human, useData,
} from "./common.jsx";
import {
  CaseTab, EvidenceTab, KnowledgeTab, LiteratureTab, LogTab, MatrixTab, OverviewTab, PlanTab, ReportTab,
} from "./tabs.jsx";

const TABS = [
  ["overview", "Overview", OverviewTab], ["case", "Case", CaseTab], ["knowledge", "Knowledge", KnowledgeTab],
  ["plan", "Plan", PlanTab], ["literature", "Literature", LiteratureTab], ["evidence", "Evidence", EvidenceTab],
  ["matrix", "Matrix", MatrixTab], ["report", "Report", ReportTab], ["log", "Log", LogTab],
];

function StageProgress({ stage, status }) {
  const at = PHASES.findIndex((p) => p.stages.includes(stage));
  const finished = status === "complete";
  return (
    <ol className="phases" aria-label="Progress">
      {PHASES.map((p, i) => {
        const state = finished || i < at ? "done" : i === at ? "current" : "todo";
        return (
          <li key={p.label} className={`phase is-${state}`} aria-current={state === "current" ? "step" : undefined}>
            <span className="phase-mark">{state === "done" ? <Check size={11} strokeWidth={3} /> : i + 1}</span>
            <span className="phase-label">{p.label}</span>
            {state === "current" && !finished && <span className="phase-stage">{human(stage)}</span>}
          </li>
        );
      })}
    </ol>
  );
}

function Banners({ inv }) {
  const out = [];
  if (inv.safety_level === "emergency") {
    // Shown for as long as the case exists, also after you chose to continue the research (decisions.md 2026-12-04).
    out.push(["bad", `Emergency. ${inv.safety?.recommendation || "Some of what you describe can be a sign of a medical emergency. Call your local emergency number now."}`]);
  } else if (inv.safety_level && !["none", "routine_review"].includes(inv.safety_level)) {
    out.push(["bad", `Safety: ${human(inv.safety_level)}. Read the safety review in the Case tab before anything else.`]);
  }
  if (inv.outcome === "safety_stop") out.push(["bad", "The research stopped for safety. The report is withheld; see the safety review."]);
  if (inv.outcome === "insufficient_evidence") out.push(["warn", "Not enough evidence was found to answer the question well."]);
  if (inv.outcome === "incomplete") out.push(["warn", `The run ended before a full report${inv.stop_reason ? `: ${inv.stop_reason}` : "."}`]);
  else if (inv.stop_reason) out.push(["warn", `Research cut short: ${inv.stop_reason}`]);
  const untested = Object.entries(inv.readiness ?? {}).filter(([, l]) => l !== "tested");
  if (untested.length) {
    out.push(["info", `Readiness: ${untested.map(([s, l]) => `${human(s)} (${l})`).join(", ")}. Results in these areas have not been checked against evaluated cases.`]);
  }
  if (inv.special_populations?.length) {
    out.push(["info", `Special populations: ${inv.special_populations.map(human).join(", ")}. Much of the evidence comes from other groups.`]);
  }
  if (inv.error) out.push(["bad", `Failed: ${inv.error}`]);
  if (inv.status === "paused") out.unshift(["warn", "Paused. Nothing runs until you press Resume; it goes on from where it stopped."]);
  if (inv.quota_wait_until && inv.status === "active") {
    const at = new Date(inv.quota_wait_until);
    out.unshift(["warn", `Today's token quota is used up. The research waits and goes on by itself after the reset, at ${at.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" })}.`]);
  }
  return out.map(([tone, text]) => (
    <div key={text} className={`notice notice-${tone} mb`} role={tone === "bad" ? "alert" : undefined}>
      {tone !== "info" && <AlertTriangle size={15} />}<span>{text}</span>
    </div>
  ));
}

function Controls({ inv, onDone, navigate }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const act = async (fn) => {
    setBusy(true);
    setError(null);
    try { await fn(); onDone(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const remove = () => {
    const keep = window.confirm("Delete this investigation and everything it found? Its Notes are kept unless you choose otherwise next.");
    if (!keep) return;
    const delNotes = window.confirm("Also delete its Notes? (Cancel keeps them, unlinked.)");
    act(async () => { await api.research.remove(inv.id, delNotes); navigate("/investigations"); });
  };
  if (DEMO) return null;  // the demo bar plays and pauses; nothing can be cancelled or deleted there
  const s = inv.status;
  return (
    <div className="inv-controls">
      {s === "active" && <button className="btn btn-sm" disabled={busy} onClick={() => act(() => api.research.control(inv.id, "pause"))}><Pause size={14} /> Pause</button>}
      {s === "paused" && <button className="btn btn-sm" disabled={busy} onClick={() => act(() => api.research.control(inv.id, "resume"))}><Play size={14} /> Resume</button>}
      {s === "failed" && <button className="btn btn-sm" disabled={busy} onClick={() => act(() => api.research.control(inv.id, "retry"))}><RotateCcw size={14} /> Retry</button>}
      {["active", "paused", "waiting_user", "failed"].includes(s) && (
        <button className="btn btn-sm" disabled={busy} onClick={() => window.confirm("Cancel this investigation? It can't be resumed.") && act(() => api.research.control(inv.id, "cancel"))}>
          <Square size={13} /> Cancel
        </button>
      )}
      {s !== "active" && <button className="btn btn-sm btn-danger" disabled={busy} onClick={remove}><Trash2 size={14} /> Delete</button>}
      <ErrorLine error={error} />
    </div>
  );
}

// ---------- waiting panel ----------

function RewritePanel({ inv, onDone }) {
  const [text, setText] = useState(inv.problem_text);
  const [state, setState] = useState({ busy: false, error: null });
  const send = async () => {
    setState({ busy: true, error: null });
    try { await api.research.rewrite(inv.id, text); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  return (
    <>
      <textarea className="input textarea tall-text" value={text} onChange={(e) => setText(e.target.value)} maxLength={20000} />
      <div className="panel-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy || !text.trim()} onClick={send}>Send the new text</button>
      </div>
    </>
  );
}

function AnswersPanel({ inv, onDone }) {
  // Asked now (B4): open, put to the person (qround > 0), this research round; qround 0 waits for a later round.
  const open = (inv.questions ?? []).filter((q) => q.status === "open" && q.qround > 0 && q.research_round === inv.round);
  const [answers, setAnswers] = useState(inv.demo?.answers ?? {});
  const [notes, setNotes] = useState({});
  const [state, setState] = useState({ busy: false, error: null });
  const send = async () => {
    setState({ busy: true, error: null });
    try { await api.research.answer(inv.id, withNotes(answers, notes)); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  const set = (id, v) => setAnswers({ ...answers, [id]: v });
  const note = (q) => (
    <input className="input mt-s" value={notes[q.id] ?? ""} maxLength={1000} aria-label={`Note for: ${q.text}`}
           placeholder="Anything to add? (optional)" onChange={(e) => setNotes({ ...notes, [q.id]: e.target.value })} />
  );
  return (
    <>
      <ol className="questions">
        {open.map((q) => (
          <li key={q.id}>
            <label htmlFor={`q-${q.id}`} className="q-text">{q.text}</label>
            {q.why && <p className="muted small">{q.why}</p>}
            {q.answer_type === "yes_no" ? (
              <div className="q-choices">
                {["Yes", "No", "Not sure"].map((v) => (
                  <label key={v} className="check"><input type="radio" name={`q-${q.id}`} checked={answers[q.id] === v} onChange={() => set(q.id, v)} /> {v}</label>
                ))}
              </div>
            ) : q.options?.length ? (
              <select id={`q-${q.id}`} className="input select" value={answers[q.id] ?? ""} onChange={(e) => set(q.id, e.target.value)}>
                <option value="">Skip</option>
                {q.options.map((o) => <option key={o} value={o}>{o}</option>)}
              </select>
            ) : null}
            {(q.answer_type === "yes_no" || q.options?.length) ? note(q) : (
              <input id={`q-${q.id}`} className="input" value={answers[q.id] ?? ""} maxLength={2000} onChange={(e) => set(q.id, e.target.value)} placeholder="Leave empty to skip" />
            )}
          </li>
        ))}
      </ol>
      <div className="panel-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy} onClick={send}>Send answers</button>
      </div>
    </>
  );
}

function SafetyPanel({ inv, onDone }) {
  const [state, setState] = useState({ busy: false, error: null });
  const emergency = inv.safety_level === "emergency";
  const run = async (fn) => {
    setState({ busy: true, error: null });
    try { await fn(); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  const stop = () => window.confirm("Stop this investigation here? It can't be resumed.") &&
    run(() => api.research.control(inv.id, "cancel"));
  return (
    <>
      {emergency ? (
        <div className="notice notice-bad mb" role="alert">
          <AlertTriangle size={15} />
          <span>
            {(inv.safety?.recommendation || "").split(/\n\s*\n/).map((p, i) => (
              <span key={i} className={i ? "mt-s" : undefined} style={{ display: "block" }}>
                {i === 0 && <strong>Emergency. </strong>}{p}
              </span>
            ))}
          </span>
        </div>
      ) : inv.safety && <Markdown>{inv.safety.recommendation}</Markdown>}
      {emergency && (
        <p className="muted small">
          You can stop here, or continue the research. If you continue, the report opens with this emergency notice.
          Research doesn't replace urgent care.
        </p>
      )}
      <div className="panel-actions">
        <ErrorLine error={state.error} />
        {emergency && <button className="btn" disabled={state.busy} onClick={stop}>Stop here</button>}
        <button className="btn btn-primary" disabled={state.busy} onClick={() => run(() => api.research.acknowledge(inv.id))}>
          {emergency ? "I understand – continue the research" : "I have read this"}
        </button>
      </div>
    </>
  );
}

const slug = (text) => text.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 50) || "user_hypothesis";

// A hypothesis the user adds (B8.6 checks run in the API: unique key, known case features, plan size).
function AddHypothesis({ features, taken, onAdd, onCancel }) {
  const [h, setH] = useState({ title: "", description: "", kind: "common", prior: "moderate", features_explained: [] });
  const set = (key) => (e) => setH({ ...h, [key]: e.target.value });
  const toggle = (key) => setH({ ...h, features_explained: h.features_explained.includes(key)
    ? h.features_explained.filter((k) => k !== key) : [...h.features_explained, key] });
  const add = () => {
    let key = slug(h.title);
    for (let n = 2; taken.has(key); n += 1) key = `${slug(h.title).slice(0, 46)}_${n}`;
    onAdd({ ...h, key, title: h.title.trim(), description: h.description.trim() });
  };
  return (
    <div className="hyp-add">
      <input className="input" value={h.title} onChange={set("title")} maxLength={200} placeholder="Hypothesis, e.g. Iron deficiency anaemia" aria-label="New hypothesis title" autoFocus />
      <textarea className="input textarea" value={h.description} onChange={set("description")} maxLength={1000} placeholder="Why it could explain the case (optional)" aria-label="New hypothesis description" />
      <div className="hyp-add-row">
        <label className="small">Kind{" "}
          <select className="input select select-sm" value={h.kind} onChange={set("kind")}>
            <option value="common">common</option><option value="less_common">less common</option><option value="red_flag">must rule out (red flag)</option>
          </select>
        </label>
        <label className="small">Prior{" "}
          <select className="input select select-sm" value={h.prior} onChange={set("prior")}>
            <option value="high">high</option><option value="moderate">moderate</option><option value="low">low</option>
          </select>
        </label>
      </div>
      {!!features.length && (
        <fieldset className="hyp-add-features">
          <legend className="small muted">Which case features would it explain?</legend>
          {features.map((f) => (
            <label key={f.key} className="check small"><input type="checkbox" checked={h.features_explained.includes(f.key)} onChange={() => toggle(f.key)} /> {f.text}</label>
          ))}
        </fieldset>
      )}
      <div className="panel-actions">
        <button type="button" className="btn btn-sm" onClick={onCancel}>Cancel</button>
        <button type="button" className="btn btn-sm btn-primary" disabled={!h.title.trim()} onClick={add}>Add to the plan</button>
      </div>
    </div>
  );
}

function PlanPanel({ inv, onDone }) {
  const active = (inv.hypotheses ?? []).filter((h) => h.status === "active");
  const features = inv.brief?.data?.case_features ?? [];
  const [retire, setRetire] = useState(inv.demo?.retire ?? {});
  const [added, setAdded] = useState([]);
  const [adding, setAdding] = useState(false);
  const [confirmNoRedFlag, setConfirm] = useState(false);
  const [state, setState] = useState({ busy: false, error: null, needsConfirm: false });
  const taken = new Set([...(inv.hypotheses ?? []).map((h) => h.key), ...added.map((h) => h.key)]);
  const send = async () => {
    setState({ busy: true, error: null, needsConfirm: false });
    try {
      await api.research.approvePlan(inv.id, { retire, add: added, confirm_no_red_flag: confirmNoRedFlag });
      onDone();
    } catch (e) {
      setState({ busy: false, error: e.message, needsConfirm: /red.flag/i.test(e.message) });
    }
  };
  const toggle = (key) => {
    const next = { ...retire };
    if (key in next) delete next[key]; else next[key] = "Retired by the user";
    setRetire(next);
  };
  const changes = [Object.keys(retire).length && `${Object.keys(retire).length} retired`, added.length && `${added.length} added`].filter(Boolean);
  return (
    <>
      <ul className="hyp-pick">
        {active.map((h) => (
          <li key={h.key}>
            <label className="check">
              <input type="checkbox" checked={!(h.key in retire)} onChange={() => toggle(h.key)} />
              <span><strong>{h.title}</strong> {h.kind === "red_flag" && <Badge tone="badge-bad">must rule out</Badge>}
                <span className="muted small block">{h.description}</span></span>
            </label>
            {h.key in retire && (
              <input className="input mt-s" value={retire[h.key]} maxLength={300} aria-label={`Why retire ${h.title}`}
                     onChange={(e) => setRetire({ ...retire, [h.key]: e.target.value })} />
            )}
          </li>
        ))}
        {added.map((h) => (
          <li key={h.key} className="hyp-new">
            <span><strong>{h.title}</strong> <Badge tone="badge-cyan">yours</Badge>{h.kind === "red_flag" && <> <Badge tone="badge-bad">must rule out</Badge></>}
              <span className="muted small block">{h.description || "No description"} · prior {h.prior}</span></span>
            <button type="button" className="btn btn-sm" onClick={() => setAdded(added.filter((x) => x.key !== h.key))}>Remove</button>
          </li>
        ))}
      </ul>
      {adding ? (
        <AddHypothesis features={features} taken={taken} onCancel={() => setAdding(false)}
                       onAdd={(h) => { setAdded([...added, h]); setAdding(false); }} />
      ) : (
        <button type="button" className="btn btn-sm" onClick={() => setAdding(true)}>+ Add a hypothesis</button>
      )}
      {state.needsConfirm && (
        <label className="check mt"><input type="checkbox" checked={confirmNoRedFlag} onChange={(e) => setConfirm(e.target.checked)} />
          Yes, research without any hypothesis that must be ruled out</label>
      )}
      <div className="panel-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy || adding} onClick={send}>
          {changes.length ? `Approve (${changes.join(", ")})` : "Approve the plan"}
        </button>
      </div>
    </>
  );
}

const PANELS = {
  problem_rewrite: ["Please rewrite the problem", RewritePanel],
  answers: ["A few questions", AnswersPanel],
  safety_ack: ["Safety first", SafetyPanel],
  plan_approval: ["Review the research plan", PlanPanel],
};

function WaitingPanel({ inv, onDone }) {
  const entry = PANELS[inv.waiting_for];
  if (inv.status !== "waiting_user" || !entry) return null;
  const [title, Panel] = entry;
  return (
    <Card title={title} description={inv.waiting_message} className="mb waiting-card">
      <Panel key={`${inv.waiting_for}-${inv.updated_at}`} inv={inv} onDone={onDone} />
    </Card>
  );
}

export function Investigation({ id, link, navigate }) {
  const [tab, setTab] = useState("overview");
  const [poll, setPoll] = useState(1500);
  const { data: inv, error, reload } = useData(async () => {
    const d = await api.research.get(id);
    setPoll(d.status === "active" ? 1500 : 10000);  // B14: 1.5 s while active, otherwise 10 s
    return d;
  }, [id], poll);

  if (!inv) return error ? <ErrorLine error={error} /> : <Loading />;
  const Tab = TABS.find(([key]) => key === tab)[2];
  return (
    <>
      <header className="inv-head">
        <div className="inv-head-main">
          <h2 className="inv-name">{inv.title || `Investigation ${inv.id}`}</h2>
          <div className="inv-meta">
            <StatusBadge status={inv.status} /><OutcomeBadge outcome={inv.outcome} />
            {inv.safety_level && <Badge tone={SAFETY_TONE[inv.safety_level]}>safety: {human(inv.safety_level)}</Badge>}
            {inv.synthetic && <Badge>synthetic</Badge>}
            <span className="muted small">{inv.profile} · round {inv.round} · {fmtTokens(inv.usage?.tokens)}{inv.limits?.max_tokens ? ` of ${fmtTokens(inv.limits.max_tokens)}` : ""} tokens</span>
          </div>
        </div>
        <div className="page-actions"><ViewSwitch small /><Controls inv={inv} onDone={reload} navigate={navigate} /></div>
      </header>
      <StageProgress stage={inv.stage} status={inv.status} />
      <Banners inv={inv} />
      <WaitingPanel inv={inv} onDone={reload} />
      <div className="tabs mb" role="tablist" aria-label="Investigation sections">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key}
                  className={`tab${tab === key ? " is-active" : ""}`} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      <div role="tabpanel" className="tab-panel">
        <Tab inv={inv} link={link} reloadInv={reload} />
      </div>
    </>
  );
}
