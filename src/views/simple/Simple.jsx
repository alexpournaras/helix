import { useState } from "react";
import { AlertTriangle, ArrowLeft, Download, FileText, Plus } from "lucide-react";
import { api } from "../../api.js";
import { Logo } from "../../components/Logo.jsx";
import { ErrorLine, Loading, Markdown, useData } from "../research/common.jsx";

// The simple view: describe a problem, answer what Helix asks, read safety first, then the report.
// Everything technical (tokens, profiles, plan editing, evidence, logs) lives in the Advanced view.

const STEPS = [
  { label: "Understanding your problem", stages: ["intake", "safety", "safety_finalize", "grounding", "questions", "brief_update"] },
  { label: "Planning the search", stages: ["planning", "querying"] },
  { label: "Finding and reading studies", stages: ["searching", "prefiltering", "screening", "selecting", "fetching", "reading",
                                                  "verifying", "mapping", "grouping", "confirming", "matrix", "fitting", "analyzing", "gaps"] },
  { label: "Writing your report", stages: ["synthesis", "critique", "revising", "final_check", "finalizing"] },
];

const stepOf = (stage) => Math.max(0, STEPS.findIndex((s) => s.stages.includes(stage)));

// One plain sentence for where a case stands.
function standing(inv) {
  if (inv.status === "waiting_user") return { tone: "turn", text: "Helix needs something from you" };
  if (inv.status === "complete") {
    if (inv.outcome === "safety_stop") return { tone: "alert", text: "Stopped for your safety" };
    if (inv.outcome === "findings") return { tone: "done", text: "Your report is ready" };
    return { tone: "done", text: "Finished with a shorter report" };
  }
  if (inv.status === "failed") return { tone: "alert", text: "Something went wrong" };
  if (inv.status === "cancelled") return { tone: "quiet", text: "Stopped" };
  if (inv.status === "paused") return { tone: "quiet", text: "Paused" };
  if (inv.quota_wait_until) return { tone: "quiet", text: "Waiting for today's limit to reset" };
  return { tone: "busy", text: STEPS[stepOf(inv.stage)].label };
}

const dateOf = (iso) => (iso ? new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" }) : "");
const titleOf = (inv) => inv.title || (inv.problem_text || "").replace(/^Synthetic case\.\s*/i, "").split(/(?<=[.!?])\s/)[0].slice(0, 90) || `Research ${inv.id}`;

// ---------- home ----------

function Home({ link }) {
  const { data, error } = useData(() => api.research.list(), [], 10000);
  if (!data) return error ? <ErrorLine error={error} /> : <Loading />;
  if (!data.length) {
    return (
      <section className="s-empty">
        <h1 className="s-title">Research a health problem</h1>
        <p className="s-lead">
          Describe what you feel in your own words. Helix asks a few questions, checks for anything urgent, reads
          published studies and writes a report you can take to your doctor.
        </p>
        <a className="s-btn s-btn-primary" {...link("/investigations/new")}><Plus size={17} /> Start new research</a>
      </section>
    );
  }
  return (
    <>
      <div className="s-head">
        <h1 className="s-title">Your research</h1>
        <a className="s-btn s-btn-primary" {...link("/investigations/new")}><Plus size={17} /> Start new research</a>
      </div>
      <ul className="s-list">
        {data.map((inv) => {
          const s = standing(inv);
          return (
            <li key={inv.id}>
              <a className="s-row" {...link(`/investigations/${inv.id}`)}>
                <span className="s-row-title">{titleOf(inv)}</span>
                <span className={`s-state s-state-${s.tone}`}>{s.text}</span>
                <time className="s-row-date">{dateOf(inv.updated_at)}</time>
              </a>
            </li>
          );
        })}
      </ul>
    </>
  );
}

// ---------- new research ----------

function NewResearch({ link, navigate, setView }) {
  const status = useData(() => api.research.status(), []);
  const [text, setText] = useState("");
  const [synthetic, setSynthetic] = useState(true);
  const [state, setState] = useState({ busy: false, error: null });
  const shares = status.data?.privacy?.openai_project_shares_data;
  const blocked = shares == null && status.data ? "Helix isn't set up yet: the privacy question in Research settings needs an answer."
    : shares && !synthetic ? "This setup can only research made-up test cases. Tick the box below, or ask the person who set up Helix."
    : null;

  const start = async (e) => {
    e.preventDefault();
    setState({ busy: true, error: null });
    try {
      const inv = await api.research.create({ problem_text: text, synthetic, max_tokens: 2_000_000 });
      navigate(`/investigations/${inv.id}`);
    } catch (err) {
      setState({ busy: false, error: err.message });
    }
  };

  return (
    <form onSubmit={start} className="s-form">
      <a className="s-back" {...link("/investigations")}><ArrowLeft size={15} /> Your research</a>
      <h1 className="s-title">What is happening?</h1>
      <p className="s-lead">
        Write it the way you would tell a friend: what you feel, where, since when, and what makes it better or worse.
        Any language is fine.
      </p>
      <label htmlFor="s-text" className="sr-only">Your problem</label>
      <textarea id="s-text" className="s-textarea" value={text} onChange={(e) => setText(e.target.value)} maxLength={20000}
                required placeholder="For two weeks I have had…" autoFocus />
      <label className="s-check">
        <input type="checkbox" checked={synthetic} onChange={(e) => setSynthetic(e.target.checked)} />
        <span>This is a made-up test case, not a real person's health</span>
      </label>
      <p className="s-note">
        Helix is a research tool, not a doctor. If something is severe or came on suddenly, call your local emergency
        number or see a doctor now.
      </p>
      {blocked && shares == null && (
        <p className="s-note">
          <button type="button" className="s-link" onClick={() => setView("advanced")}>Open the Advanced view</button> to answer it.
        </p>
      )}
      <div className="s-actions">
        <ErrorLine error={state.error || blocked} />
        <button type="submit" className="s-btn s-btn-primary" disabled={state.busy || !text.trim() || !!blocked}>
          {state.busy ? "Starting…" : "Start research"}
        </button>
      </div>
    </form>
  );
}

// ---------- one case ----------

function Progress({ inv }) {
  const at = stepOf(inv.stage);
  const finished = inv.status === "complete";
  return (
    <ol className="s-steps" aria-label="Progress">
      {STEPS.map((s, i) => {
        const state = finished || i < at ? "done" : i === at ? "now" : "todo";
        return (
          <li key={s.label} className={`s-step is-${state}`} aria-current={state === "now" ? "step" : undefined}>
            <span className="s-step-bar" aria-hidden="true" />
            <span className="s-step-label">{s.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

const isSerious = (inv) => ["emergency", "urgent", "soon"].includes(inv.safety_level);

// A serious safety review comes before everything; a routine one after what Helix is asking for.
function Safety({ inv, place }) {
  const level = inv.safety_level;
  const text = inv.safety?.recommendation;
  if (!level || !text || inv.waiting_for === "safety_ack") return null;  // the "your turn" card shows it then
  const serious = isSerious(inv);
  if ((place === "first") !== serious) return null;
  return (
    <section className={`s-safety${serious ? " is-serious" : ""}`} role={serious ? "alert" : undefined}>
      <h2 className="s-h2">{level === "emergency" ? "This may be an emergency" : serious ? "See a doctor soon" : "Safety check"}</h2>
      <Markdown>{text}</Markdown>
    </section>
  );
}

function Choice({ name, value, onChange }) {
  return (
    <div className="s-choices" role="radiogroup">
      {["Yes", "No", "Not sure"].map((v) => (
        <label key={v} className={`s-choice${value === v ? " is-on" : ""}`}>
          <input type="radio" name={name} checked={value === v} onChange={() => onChange(v)} />
          {v}
        </label>
      ))}
    </div>
  );
}

function Answers({ inv, onDone }) {
  const open = (inv.questions ?? []).filter((q) => q.status === "open");
  const [answers, setAnswers] = useState({});
  const [state, setState] = useState({ busy: false, error: null });
  const set = (id, v) => setAnswers({ ...answers, [id]: v });
  const send = async () => {
    setState({ busy: true, error: null });
    try { await api.research.answer(inv.id, answers); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  const given = Object.values(answers).filter((v) => String(v).trim()).length;
  return (
    <>
      <p className="s-turn-lead">
        Your answers help Helix rule out anything urgent and search the right studies. Skip any you can't answer.
      </p>
      <ol className="s-questions">
        {open.map((q) => (
          <li key={q.id} className="s-question">
            <label htmlFor={`s-q-${q.id}`} className="s-q-text">{q.text}</label>
            {q.answer_type === "yes_no" ? (
              <Choice name={`s-q-${q.id}`} value={answers[q.id]} onChange={(v) => set(q.id, v)} />
            ) : q.options?.length ? (
              <select id={`s-q-${q.id}`} className="s-input" value={answers[q.id] ?? ""} onChange={(e) => set(q.id, e.target.value)}>
                <option value="">Skip</option>
                {q.options.map((o) => <option key={o} value={o}>{o}</option>)}
              </select>
            ) : (
              <input id={`s-q-${q.id}`} className="s-input" value={answers[q.id] ?? ""} maxLength={2000}
                     onChange={(e) => set(q.id, e.target.value)} placeholder="Your answer" />
            )}
          </li>
        ))}
      </ol>
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <span className="s-count">{given} of {open.length} answered</span>
        <button className="s-btn s-btn-primary" disabled={state.busy} onClick={send}>Send answers</button>
      </div>
    </>
  );
}

function SafetyAck({ inv, onDone }) {
  const [state, setState] = useState({ busy: false, error: null });
  const emergency = inv.safety_level === "emergency";
  const run = async (fn) => {
    setState({ busy: true, error: null });
    try { await fn(); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  return (
    <>
      <div className={`s-safety${emergency || inv.safety_level === "urgent" ? " is-serious" : ""}`}>
        <Markdown>{inv.safety?.recommendation || ""}</Markdown>
      </div>
      {emergency && <p className="s-note">Research doesn't replace urgent care. If you continue, the report opens with this notice.</p>}
      <div className="s-actions">
        <ErrorLine error={state.error} />
        {emergency && (
          <button className="s-btn" disabled={state.busy}
                  onClick={() => window.confirm("Stop this research here? It can't be resumed.") && run(() => api.research.control(inv.id, "cancel"))}>
            Stop here
          </button>
        )}
        <button className="s-btn s-btn-primary" disabled={state.busy} onClick={() => run(() => api.research.acknowledge(inv.id))}>
          {emergency ? "I understand, continue" : "I have read this"}
        </button>
      </div>
    </>
  );
}

function Plan({ inv, onDone }) {
  const active = (inv.hypotheses ?? []).filter((h) => h.status === "active");
  const [state, setState] = useState({ busy: false, error: null });
  const go = async () => {
    setState({ busy: true, error: null });
    try { await api.research.approvePlan(inv.id, { retire: {}, add: [], confirm_no_red_flag: false }); onDone(); }
    catch (e) { setState({ busy: false, error: e.message }); }
  };
  return (
    <>
      <p className="s-turn-lead">Helix will look for studies on these possible explanations:</p>
      <ul className="s-plan">
        {active.map((h) => (
          <li key={h.key}>{h.title}{h.kind === "red_flag" && <span className="s-tag">to rule out</span>}</li>
        ))}
      </ul>
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <button className="s-btn s-btn-primary" disabled={state.busy} onClick={go}>Start the search</button>
      </div>
    </>
  );
}

function Rewrite({ inv, onDone }) {
  const [text, setText] = useState(inv.problem_text);
  const [state, setState] = useState({ busy: false, error: null });
  const send = async () => {
    setState({ busy: true, error: null });
    try { await api.research.rewrite(inv.id, text); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  return (
    <>
      <textarea className="s-textarea" value={text} onChange={(e) => setText(e.target.value)} maxLength={20000} aria-label="Your problem" />
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <button className="s-btn s-btn-primary" disabled={state.busy || !text.trim()} onClick={send}>Send</button>
      </div>
    </>
  );
}

const TURNS = {
  answers: ["A few questions for you", Answers],
  safety_ack: ["Please read this first", SafetyAck],
  plan_approval: ["Ready to search", Plan],
  problem_rewrite: ["Please describe it again", Rewrite],
};

function YourTurn({ inv, onDone }) {
  const entry = TURNS[inv.waiting_for];
  if (inv.status !== "waiting_user" || !entry) return null;
  const [title, Body] = entry;
  return (
    <section className="s-turn" aria-labelledby="s-turn-title">
      <h2 id="s-turn-title" className="s-h2">{title}</h2>
      {inv.waiting_message && inv.waiting_for === "problem_rewrite" && <p className="s-turn-lead">{inv.waiting_message}</p>}
      <Body key={`${inv.waiting_for}-${inv.updated_at}`} inv={inv} onDone={onDone} />
    </section>
  );
}

function Report({ inv }) {
  const list = useData(() => api.research.data(inv.id, "reports"), [inv.id], inv.status === "complete" ? null : 10000);
  const version = (list.data ?? []).filter((v) => v.status === "final").at(-1)?.version ?? (list.data ?? []).at(-1)?.version;
  const report = useData(() => (version ? api.research.report(inv.id, version) : Promise.resolve(null)), [inv.id, version]);
  const md = report.data?.markdown;
  if (!md || inv.status !== "complete") return null;
  return (
    <section className="s-report" aria-labelledby="s-report-title">
      <div className="s-report-head">
        <h2 id="s-report-title" className="s-h2">Your report</h2>
        <div className="s-report-actions">
          <a className="s-btn" href={`${api.research.pdfUrl(inv.id, version)}?inline=true`} target="_blank" rel="noreferrer"><FileText size={16} /> Open PDF</a>
          <a className="s-btn" href={api.research.markdownUrl(inv.id, version)} download><Download size={16} /> Download</a>
        </div>
      </div>
      <div className="s-report-body"><Markdown>{md}</Markdown></div>
    </section>
  );
}

function Case({ id, link, navigate }) {
  const [poll, setPoll] = useState(2000);
  const { data: inv, error, reload } = useData(async () => {
    const d = await api.research.get(id);
    setPoll(d.status === "active" ? 2000 : 10000);
    return d;
  }, [id], poll);
  if (!inv) return error ? <ErrorLine error={error} /> : <Loading />;
  const s = standing(inv);
  const stop = async () => {
    if (!window.confirm("Stop this research? It can't be resumed.")) return;
    await api.research.control(inv.id, "cancel");
    reload();
  };
  const remove = async () => {
    if (!window.confirm("Delete this research and its report?")) return;
    await api.research.remove(inv.id, false);
    navigate("/investigations");
  };
  return (
    <article className="s-case">
      <a className="s-back" {...link("/investigations")}><ArrowLeft size={15} /> Your research</a>
      <h1 className="s-title">{titleOf(inv)}</h1>
      <p className={`s-standing s-state-${s.tone}`}>
        {s.tone === "busy" && <span className="s-pulse" aria-hidden="true" />}
        {s.tone === "alert" && <AlertTriangle size={16} />}
        {s.text}
      </p>
      {inv.status !== "cancelled" && <Progress inv={inv} />}
      <Safety inv={inv} place="first" />
      <YourTurn inv={inv} onDone={reload} />
      <Safety inv={inv} place="after" />
      {inv.status === "active" && !inv.quota_wait_until && (
        <p className="s-note">This takes a while: Helix reads each study itself. You can close this page and come back.</p>
      )}
      {inv.quota_wait_until && ["active", "paused"].includes(inv.status) && (
        <p className="s-note">
          Today's research limit is used up. Helix goes on by itself at{" "}
          {new Date(inv.quota_wait_until).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" })}.
        </p>
      )}
      {inv.status === "failed" && <p className="s-note">Open the Advanced view to see what failed and retry.</p>}
      <Report inv={inv} />
      <details className="s-more">
        <summary>What you wrote</summary>
        <p className="s-quote">{inv.problem_text}</p>
      </details>
      <div className="s-foot">
        {["active", "paused", "waiting_user"].includes(inv.status) && <button className="s-link" onClick={stop}>Stop this research</button>}
        {inv.status !== "active" && <button className="s-link s-link-danger" onClick={remove}>Delete</button>}
      </div>
    </article>
  );
}

// ---------- shell ----------

export function Simple({ path, link, navigate, setView }) {
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "") || "/";
  const caseId = clean.match(/^\/investigations\/(\d+)$/)?.[1];
  let page;
  if (clean === "/investigations/new") page = <NewResearch link={link} navigate={navigate} setView={setView} />;
  else if (caseId) page = <Case key={caseId} id={Number(caseId)} link={link} navigate={navigate} />;
  else page = <Home link={link} />;
  return (
    <div className="simple">
      <a className="skip" href="#s-main">Skip to content</a>
      <header className="s-bar">
        <a className="s-brand" {...link("/investigations")}><Logo size={26} /><span>Helix</span></a>
        <button type="button" className="s-switch" onClick={() => setView("advanced")}>Advanced view</button>
      </header>
      <main id="s-main" className="s-main">{page}</main>
    </div>
  );
}
