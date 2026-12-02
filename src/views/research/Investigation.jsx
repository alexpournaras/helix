import { useState } from "react";
import { AlertTriangle, Check, Pause, Play, RotateCcw, Square, Trash2 } from "lucide-react";
import { api } from "../../api.js";
import { Card } from "../../components/ui.jsx";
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
  if (inv.safety_level && !["none", "routine_review"].includes(inv.safety_level)) {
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
  const open = (inv.questions ?? []).filter((q) => q.status === "open");
  const [answers, setAnswers] = useState({});
  const [state, setState] = useState({ busy: false, error: null });
  const send = async () => {
    setState({ busy: true, error: null });
    try { await api.research.answer(inv.id, answers); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  const set = (id, v) => setAnswers({ ...answers, [id]: v });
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
            ) : (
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
  const ack = async () => {
    setState({ busy: true, error: null });
    try { await api.research.acknowledge(inv.id); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  return (
    <>
      {inv.safety && <Markdown>{inv.safety.recommendation}</Markdown>}
      <div className="panel-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy} onClick={ack}>I have read this</button>
      </div>
    </>
  );
}

function PlanPanel({ inv, onDone }) {
  const active = (inv.hypotheses ?? []).filter((h) => h.status === "active");
  const [retire, setRetire] = useState({});
  const [confirmNoRedFlag, setConfirm] = useState(false);
  const [state, setState] = useState({ busy: false, error: null, needsConfirm: false });
  const send = async () => {
    setState({ busy: true, error: null, needsConfirm: false });
    try {
      await api.research.approvePlan(inv.id, { retire, confirm_no_red_flag: confirmNoRedFlag });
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
      </ul>
      {state.needsConfirm && (
        <label className="check mt"><input type="checkbox" checked={confirmNoRedFlag} onChange={(e) => setConfirm(e.target.checked)} />
          Yes, research without any hypothesis that must be ruled out</label>
      )}
      <div className="panel-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy} onClick={send}>
          {Object.keys(retire).length ? `Approve without ${Object.keys(retire).length}` : "Approve the plan"}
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
            <span className="muted small">{inv.profile} · round {inv.round} · {fmtTokens(inv.usage?.tokens)} tokens</span>
          </div>
        </div>
        <Controls inv={inv} onDone={reload} navigate={navigate} />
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
