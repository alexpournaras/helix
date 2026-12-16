import { useState } from "react";
import { AlertTriangle, Download, FileText, Microscope, Play, Plus } from "lucide-react";
import { api } from "../../api.js";
import { Card, Empty, PageIntro } from "../../components/ui.jsx";
import { DEMO, useDemoProblem } from "../../components/DemoBar.jsx";
import { ViewSwitch } from "../../components/ViewSwitch.jsx";
import { ErrorLine, Loading, Markdown, useData, withNotes } from "../research/common.jsx";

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
      <>
      <div className="page-head"><span /><div className="page-actions"><ViewSwitch /></div></div>
      <Card>
        <Empty icon={Microscope} title="Research a health problem"
               action={<a className="btn btn-primary" {...link("/investigations/new")}><Plus size={15} /> Start new research</a>}>
          Describe what you feel in your own words. Helix asks a few questions, checks for anything urgent, reads
          published studies and writes a report you can take to your doctor.
        </Empty>
      </Card>
      </>
    );
  }
  return (
    <>
      <div className="page-head">
        <PageIntro>Your research, newest first. Open one to answer what Helix asks or to read the report.</PageIntro>
        <div className="page-actions">
          <ViewSwitch />
          <a className="btn btn-primary" {...link("/investigations/new")}><Plus size={15} /> Start new research</a>
        </div>
      </div>
      <Card flush>
      <ul className="s-list">
        {data.map((inv) => {
          const s = standing(inv);
          return (
            <li key={inv.id}>
              <a className="s-row" {...link(`/investigations/${inv.id}`)}>
                <span className="s-row-title">{titleOf(inv)}</span>
                <span className={`badge s-tone-${s.tone}`}>{s.text}</span>
                <time className="muted small s-row-date">{dateOf(inv.updated_at)}</time>
              </a>
            </li>
          );
        })}
      </ul>
      </Card>
    </>
  );
}

// ---------- new research ----------

function NewResearch({ link, navigate, setView }) {
  const status = useData(() => api.research.status(), []);
  const [text, setText] = useState("");
  useDemoProblem(setText);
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
    <form onSubmit={start}>
      <div className="page-head">
        <PageIntro>Helix asks a few questions, checks for anything urgent, reads studies and writes you a report.</PageIntro>
        <div className="page-actions"><ViewSwitch /></div>
      </div>
      <Card title="What is happening?"
            description="Write it the way you would tell a friend: what you feel, where, since when, and what makes it better or worse. Any language is fine.">
      <label htmlFor="s-text" className="sr-only">Your problem</label>
      <textarea id="s-text" className="input textarea s-text" value={text} onChange={(e) => setText(e.target.value)} maxLength={20000}
                required placeholder="For two weeks I have had…" autoFocus readOnly={DEMO} />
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
        <button type="submit" className="btn btn-primary" disabled={state.busy || !text.trim() || !!blocked}>
          {state.busy ? "Starting…" : "Start research"}
        </button>
      </div>
      </Card>
    </form>
  );
}

// ---------- one case ----------

// What Helix is doing right now, in plain words.
const DOING = {
  intake: "Reading what you wrote", safety: "Checking for anything urgent", safety_finalize: "Checking for anything urgent",
  grounding: "Looking up medical guidelines", questions: "Preparing a few questions", brief_update: "Taking in your answers",
  planning: "Planning what to look for", querying: "Planning the searches",
  searching: "Searching medical databases", prefiltering: "Sorting the studies found", screening: "Choosing the relevant studies",
  selecting: "Choosing the relevant studies", fetching: "Getting the full studies", reading: "Reading the studies",
  verifying: "Checking what the studies say", mapping: "Linking studies to the possible causes",
  grouping: "Linking studies to the possible causes", confirming: "Checking what the studies say",
  matrix: "Weighing the evidence", fitting: "Comparing the evidence with your symptoms", analyzing: "Weighing the evidence",
  gaps: "Looking for what is still missing",
  synthesis: "Writing your report", critique: "Checking the report", revising: "Improving the report",
  final_check: "Final checks on the report", finalizing: "Finishing your report",
};

function Progress({ inv }) {
  const at = stepOf(inv.stage);
  const finished = inv.status === "complete";
  const live = inv.status === "active" && !inv.quota_wait_until;
  return (
    <>
      <ol className={`s-steps${live ? " is-live" : ""}`} aria-label="Progress">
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
      {live && (
        <p className="s-doing" aria-live="polite">
          <span className="s-spinner" aria-hidden="true" />
          <span>{DOING[inv.stage] ?? "Working on it"}<span className="s-dots" aria-hidden="true" /></span>
        </p>
      )}
      {live && <Activity inv={inv} />}
    </>
  );
}

// ---------- live activity: what Helix is working on, from the same data the Advanced view reads ----------

const PHASE = (stage) =>
  ["planning", "querying", "searching"].includes(stage) ? "search"
  : ["prefiltering", "screening", "selecting"].includes(stage) ? "screen"
  : ["fetching", "reading", "verifying", "mapping", "grouping", "confirming"].includes(stage) ? "read"
  : ["matrix", "fitting", "analyzing", "gaps"].includes(stage) ? "weigh"
  : ["synthesis", "critique", "revising", "final_check", "finalizing"].includes(stage) ? "write" : null;

const nice = (title) => (title || "").replace(/\s+/g, " ").replace(/\.$/, "");

function Activity({ inv }) {
  const phase = PHASE(inv.stage);
  const reading = phase === "read";
  const tasks = useData(() => (phase ? api.research.data(inv.id, "tasks", { limit: 500 }) : Promise.resolve(null)), [inv.id, phase], 4000);
  const papers = useData(() => (reading || phase === "weigh" ? api.research.data(inv.id, "papers") : Promise.resolve(null)), [inv.id, phase], 6000);
  const cands = useData(() => (reading ? api.research.data(inv.id, "candidates", { limit: 2000 }) : Promise.resolve(null)), [inv.id, reading], 60000);
  const queries = useData(() => (phase === "search" ? api.research.data(inv.id, "queries") : Promise.resolve(null)), [inv.id, phase], 5000);
  const checking = ["verifying", "mapping", "grouping", "confirming"].includes(inv.stage);
  const claims = useData(() => (checking ? api.research.data(inv.id, "claims", { limit: 2000 }) : Promise.resolve(null)), [inv.id, checking], 10000);
  if (!phase) return null;

  const u = inv.usage ?? {};
  const reads = (tasks.data?.items ?? []).filter((t) => t.step === "read");
  const title = Object.fromEntries((cands.data?.items ?? []).map((c) => [c.id, c.title]));
  for (const p of papers.data ?? []) if (p.candidate_id) title[p.candidate_id] = p.title;
  const cid = (t) => {
    if (t.payload && typeof t.payload === "object") return t.payload.candidate_id;
    try { return JSON.parse(t.payload || "{}").candidate_id; } catch { return null; }
  };
  const verifies = (tasks.data?.items ?? []).filter((t) => t.step === "verify");
  const rid = (t) => (t.payload && typeof t.payload === "object" ? t.payload.read_id : null);
  const readTitle = Object.fromEntries((papers.data ?? []).map((p) => [p.id, p.title]));
  const checkingNow = verifies.filter((t) => t.status === "running").map(rid).filter((id) => readTitle[id]);
  const allClaims = claims.data?.items ?? [];
  const checked = allClaims.filter((c) => c.status !== "pending").length;
  const held = {};
  for (const c of allClaims) if (c.status === "active") for (const l of c.links ?? []) held[l.hypothesis_key] = (held[l.hypothesis_key] ?? 0) + 1;
  const now = checking ? [] : reads.filter((t) => t.status === "running").map(cid).filter((id) => title[id]);
  const next = checking ? [] : reads.filter((t) => t.status === "queued").map(cid).filter((id) => title[id]).slice(-1);
  // The chosen studies only (guidelines read while grounding are not part of the count).
  const readAll = (papers.data ?? []).filter((p) => p.status === "read" && ["research", "both"].includes(p.purpose));
  const done = readAll.slice(-3).reverse();
  const hyps = (inv.hypotheses ?? []).filter((h) => h.status === "active");
  const qs = queries.data ?? [];
  const ran = qs.filter((q) => q.hit_count != null).length;

  const stats = [];
  if (phase === "search" && qs.length) stats.push([`${ran} of ${qs.length}`, "searches run"]);
  if (u.candidates) stats.push([u.candidates, "studies found"]);
  if (u.screened && phase !== "search") stats.push([u.screened, "looked at"]);
  // A study whose text could not be read is skipped; it is not counted as still to read.
  const unreadable = reads.filter((t) => t.status === "skipped").length;
  if (reads.length && phase !== "search" && phase !== "screen") {
    stats.push([`${u.papers_read ?? 0} of ${reads.length - unreadable}`, "chosen studies read"]);
  }
  if (checking && verifies.length) stats.push([`${verifies.filter((t) => t.status === "done").length} of ${verifies.length}`, "studies checked"]);
  if (checking && allClaims.length) stats.push([`${checked} of ${allClaims.length}`, "findings checked"]);

  return (
    <div className="s-activity">
      {!!stats.length && (
        <dl className="s-stats">
          {stats.map(([v, k]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
      {phase === "search" && !!hyps.length && (
        <div className="s-feed">
          <h3>Looking for studies on</h3>
          <ul>{hyps.map((h) => <li key={h.key}>{h.title}</li>)}</ul>
        </div>
      )}
      {checking && !!checkingNow.length && (
        <div className="s-feed">
          <h3>Checking now</h3>
          <ul>
            {checkingNow.slice(0, 3).map((id) => <li key={id} className="is-now"><span className="s-spinner" aria-hidden="true" />{nice(readTitle[id])}</li>)}
            {checkingNow.length > 3 && <li className="s-more-line">and {checkingNow.length - 3} more at the same time</li>}
          </ul>
        </div>
      )}
      {checking && hyps.some((h) => held[h.key]) && (
        <div className="s-feed">
          <h3>Findings that held up so far, by possible explanation (not the result yet)</h3>
          <ul className="s-held">
            {hyps.map((h) => (
              <li key={h.key}><span>{h.title}</span><span className="s-held-n">{held[h.key] ?? 0}</span></li>
            ))}
          </ul>
        </div>
      )}
      {reading && !checking && (now.length || next.length) ? (
        <div className="s-feed">
          <h3>{now.length ? "Reading now" : "Up next"}</h3>
          <ul>
            {(now.length ? now : next).slice(0, 3).map((id) => <li key={id} className="is-now"><span className="s-spinner" aria-hidden="true" />{nice(title[id])}</li>)}
            {now.length > 3 && <li className="s-more-line">and {now.length - 3} more at the same time</li>}
          </ul>
        </div>
      ) : null}
      {(reading || phase === "weigh") && !!done.length && (
        <div className="s-feed">
          <h3>Read so far</h3>
          <ul>
            {done.map((p) => <li key={p.id} className="is-done">{nice(p.title)}{p.year ? <span className="muted"> ({p.year})</span> : null}</li>)}
            {readAll.length > done.length && <li className="s-more-line">and {readAll.length - done.length} more</li>}
          </ul>
        </div>
      )}
      {phase === "weigh" && !!hyps.length && (
        <div className="s-feed">
          <h3>Weighing the evidence for</h3>
          <ul>{hyps.map((h) => <li key={h.key}>{h.title}</li>)}</ul>
        </div>
      )}
    </div>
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
    <Card title={level === "emergency" ? "This may be an emergency" : serious ? "See a doctor soon" : "Safety check"}
          className={`s-card s-safety${serious ? " is-serious" : ""}`}>
      <div role={serious ? "alert" : undefined}><Markdown>{text}</Markdown></div>
    </Card>
  );
}

// Buttons for a short list of answers: yes / no / not sure, or a choice question's options (up to 6).
function Choice({ name, value, onChange, options = ["Yes", "No", "Not sure"] }) {
  return (
    <div className="s-choices" role="radiogroup">
      {options.map((v) => (
        <label key={v} className={`s-choice${value === v ? " is-on" : ""}`}>
          <input type="radio" name={name} checked={value === v} onChange={() => onChange(v)} />
          {v}
        </label>
      ))}
    </div>
  );
}

function Answers({ inv, onDone }) {
  // Asked now (B4): open, put to the person (qround > 0), this research round; qround 0 waits for a later round.
  const open = (inv.questions ?? []).filter((q) => q.status === "open" && q.qround > 0 && q.research_round === inv.round);
  const [answers, setAnswers] = useState(inv.demo?.answers ?? {});
  const [notes, setNotes] = useState({});
  const [state, setState] = useState({ busy: false, error: null });
  const set = (id, v) => setAnswers({ ...answers, [id]: v });
  const final = withNotes(answers, notes);
  const send = async () => {
    setState({ busy: true, error: null });
    try { await api.research.answer(inv.id, final); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  const given = open.filter((q) => String(final[q.id] ?? "").trim()).length;
  const note = (q) => (
    <input className="input s-q-note" value={notes[q.id] ?? ""} maxLength={1000} aria-label={`Note for: ${q.text}`}
           placeholder="Anything to add? (optional)" onChange={(e) => setNotes({ ...notes, [q.id]: e.target.value })} />
  );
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
              <><Choice name={`s-q-${q.id}`} value={answers[q.id]} onChange={(v) => set(q.id, v)} />{note(q)}</>
            ) : q.options?.length && q.options.length <= 6 ? (
              <><Choice name={`s-q-${q.id}`} value={answers[q.id]} onChange={(v) => set(q.id, v)} options={q.options} />{note(q)}</>
            ) : q.options?.length ? (
              <>
                <select id={`s-q-${q.id}`} className="input" value={answers[q.id] ?? ""} onChange={(e) => set(q.id, e.target.value)}>
                  <option value="">Skip</option>
                  {q.options.map((o) => <option key={o} value={o}>{o}</option>)}
                </select>
                {note(q)}
              </>
            ) : (
              <input id={`s-q-${q.id}`} className="input" value={answers[q.id] ?? ""} maxLength={2000}
                     onChange={(e) => set(q.id, e.target.value)} placeholder="Your answer" />
            )}
          </li>
        ))}
      </ol>
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <span className="s-count">{given} of {open.length} answered</span>
        <button className="btn btn-primary" disabled={state.busy} onClick={send}>Send answers</button>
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
      <div className={`s-ack${emergency || inv.safety_level === "urgent" ? " is-serious" : ""}`}>
        <Markdown>{inv.safety?.recommendation || ""}</Markdown>
      </div>
      {emergency && <p className="s-note">Research doesn't replace urgent care. If you continue, the report opens with this notice.</p>}
      <div className="s-actions">
        <ErrorLine error={state.error} />
        {emergency && (
          <button className="btn" disabled={state.busy}
                  onClick={() => window.confirm("Stop this research here? It can't be resumed.") && run(() => api.research.control(inv.id, "cancel"))}>
            Stop here
          </button>
        )}
        <button className="btn btn-primary" disabled={state.busy} onClick={() => run(() => api.research.acknowledge(inv.id))}>
          {emergency ? "I understand, continue" : "I have read this"}
        </button>
      </div>
    </>
  );
}

const slug = (text) => text.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 50) || "user_explanation";

// The plan: keep, remove (with an optional reason) or add an explanation, then start. Same rules as the
// Advanced view (the API checks the plan size and asks before the last "to rule out" goes).
function Plan({ inv, onDone }) {
  const active = (inv.hypotheses ?? []).filter((h) => h.status === "active");
  const [removed, setRemoved] = useState(inv.demo?.retire ?? {});   // key → reason
  const [added, setAdded] = useState([]);
  const [draft, setDraft] = useState(null);     // the "add your own" form
  const [confirm, setConfirm] = useState(false);
  const [state, setState] = useState({ busy: false, error: null, needsConfirm: false });

  const toggle = (key) => {
    const next = { ...removed };
    if (key in next) delete next[key]; else next[key] = "";
    setRemoved(next);
  };
  const add = () => {
    const taken = new Set([...(inv.hypotheses ?? []).map((h) => h.key), ...added.map((h) => h.key)]);
    let key = slug(draft.title);
    for (let n = 2; taken.has(key); n += 1) key = `${slug(draft.title).slice(0, 46)}_${n}`;
    setAdded([...added, { key, title: draft.title.trim(), description: draft.why.trim(),
                          kind: draft.serious ? "red_flag" : "common", prior: "moderate", features_explained: [] }]);
    setDraft(null);
  };
  const go = async () => {
    setState({ busy: true, error: null, needsConfirm: false });
    const retire = Object.fromEntries(Object.entries(removed).map(([k, why]) => [k, why.trim() || "Removed by the user"]));
    try { await api.research.approvePlan(inv.id, { retire, add: added, confirm_no_red_flag: confirm }); onDone(); }
    catch (e) { setState({ busy: false, error: e.message, needsConfirm: /red.flag/i.test(e.message) }); }
  };
  const nRemoved = Object.keys(removed).length;
  const changes = [nRemoved && `${nRemoved} removed`, added.length && `${added.length} added`].filter(Boolean);

  return (
    <>
      <p className="s-turn-lead">
        Helix will look for studies on these possible explanations. Untick any you are sure don't fit, or add one
        you think is missing.
      </p>
      <ul className="hyp-pick">
        {active.map((h) => {
          const off = h.key in removed;
          return (
            <li key={h.key}>
              <label className="check">
                <input type="checkbox" checked={!off} onChange={() => toggle(h.key)} />
                <span><strong>{h.title}</strong> {h.kind === "red_flag" && <span className="badge badge-bad">to rule out</span>}
                  <span className="muted small block">{h.description}</span></span>
              </label>
              {off && (
                <input className="input mt-s" value={removed[h.key]} maxLength={300} autoFocus
                       placeholder="Why remove it? (optional)" aria-label={`Why remove ${h.title}`}
                       onChange={(e) => setRemoved({ ...removed, [h.key]: e.target.value })} />
              )}
            </li>
          );
        })}
        {added.map((h) => (
          <li key={h.key} className="hyp-new">
            <span><strong>{h.title}</strong> <span className="badge badge-cyan">yours</span>
              {h.kind === "red_flag" && <> <span className="badge badge-bad">to rule out</span></>}
              {h.description && <span className="muted small block">{h.description}</span>}</span>
            <button type="button" className="btn btn-sm" onClick={() => setAdded(added.filter((x) => x.key !== h.key))}>Remove</button>
          </li>
        ))}
      </ul>

      {draft ? (
        <div className="s-plan-add">
          <input className="input" value={draft.title} maxLength={200} autoFocus aria-label="Your explanation"
                 placeholder="What else could it be? e.g. Iron deficiency"
                 onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
          <textarea className="input textarea" value={draft.why} maxLength={1000} aria-label="Why you think so"
                    placeholder="Why do you think so? (optional)" onChange={(e) => setDraft({ ...draft, why: e.target.value })} />
          <label className="s-check">
            <input type="checkbox" checked={draft.serious} onChange={(e) => setDraft({ ...draft, serious: e.target.checked })} />
            <span>It is something serious that should be ruled out</span>
          </label>
          <div className="s-actions">
            <button type="button" className="btn btn-sm" onClick={() => setDraft(null)}>Cancel</button>
            <button type="button" className="btn btn-sm btn-primary" disabled={!draft.title.trim()} onClick={add}>Add</button>
          </div>
        </div>
      ) : (
        <button type="button" className="btn btn-sm s-plan-more" onClick={() => setDraft({ title: "", why: "", serious: false })}>
          <Plus size={14} /> Add your own
        </button>
      )}

      {state.needsConfirm && (
        <label className="s-check">
          <input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
          <span>Yes, search without anything to rule out</span>
        </label>
      )}
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy || !!draft} onClick={go}>
          {changes.length ? `Start the search (${changes.join(", ")})` : "Start the search"}
        </button>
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
      <textarea className="input textarea s-text" value={text} onChange={(e) => setText(e.target.value)} maxLength={20000} aria-label="Your problem" />
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy || !text.trim()} onClick={send}>Send</button>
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
  const [first, Body] = entry;
  // A later round of questions says so, so the person knows Helix read the first answers.
  const again = inv.waiting_for === "answers" && (inv.questions ?? []).some((q) => q.answered_at && ["answered", "skipped"].includes(q.status));
  const title = again ? "A few more questions" : first;
  return (
    <Card title={title} description="Helix is waiting for you" className="s-card s-turn">
      {inv.waiting_message && inv.waiting_for === "problem_rewrite" && <p className="s-turn-lead">{inv.waiting_message}</p>}
      <Body key={`${inv.waiting_for}-${inv.updated_at}`} inv={inv} onDone={onDone} />
    </Card>
  );
}

function Report({ inv }) {
  const list = useData(() => api.research.data(inv.id, "reports"), [inv.id], inv.status === "complete" ? null : 10000);
  const version = (list.data ?? []).filter((v) => v.status === "final").at(-1)?.version ?? (list.data ?? []).at(-1)?.version;
  const report = useData(() => (version ? api.research.report(inv.id, version) : Promise.resolve(null)), [inv.id, version, inv.status]);  // the draft has the same version as the finished report
  const md = report.data?.markdown;
  if (!md || inv.status !== "complete") return null;
  return (
    <Card title="Your report" className="s-card s-report"
          actions={<>
            <a className="btn btn-sm" href={`${api.research.pdfUrl(inv.id, version)}?inline=true`} target="_blank" rel="noreferrer"><FileText size={14} /> Open PDF</a>
            <a className="btn btn-sm" href={api.research.markdownUrl(inv.id, version)} download><Download size={14} /> Download</a>
          </>}>
      <div className="s-report-body"><Markdown>{md}</Markdown></div>
    </Card>
  );
}

function Paused({ inv, onDone }) {
  const [state, setState] = useState({ busy: false, error: null });
  const go = async () => {
    setState({ busy: true, error: null });
    try { await api.research.control(inv.id, "resume"); onDone(); } catch (e) { setState({ busy: false, error: e.message }); }
  };
  return (
    <Card title="This research is paused" description="Nothing runs until you continue. Helix goes on from where it stopped." className="s-card s-turn">
      <div className="s-actions">
        <ErrorLine error={state.error} />
        <button className="btn btn-primary" disabled={state.busy} onClick={go}><Play size={14} /> Continue</button>
      </div>
    </Card>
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
      <Card className="s-card">
        <div className="s-case-head">
          <div className="s-case-name">
            <h2 className="s-case-title">{titleOf(inv)}</h2>
            <span className={`badge s-tone-${s.tone}`}>
              {s.tone === "busy" && <span className="s-pulse" aria-hidden="true" />}
              {s.tone === "alert" && <AlertTriangle size={12} />}
              {s.text}
            </span>
          </div>
          <ViewSwitch />
        </div>
        {inv.status !== "cancelled" && <Progress inv={inv} />}
      </Card>
      <Safety inv={inv} place="first" />
      <YourTurn inv={inv} onDone={reload} />
      {inv.status === "paused" && <Paused inv={inv} onDone={reload} />}
      <Safety inv={inv} place="after" />
      {inv.status === "active" && !inv.quota_wait_until && (
        <p className="s-note">This takes a while: Helix reads each study itself. You can close this page and come back.</p>
      )}
      {inv.quota_wait_until && inv.status === "active" && (
        <p className="s-note">
          Today's research limit is used up. Helix goes on by itself at{" "}
          {new Date(inv.quota_wait_until).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" })}.
        </p>
      )}
      {inv.status === "failed" && <p className="s-note">Open the Advanced view to see what failed and retry.</p>}
      <Report inv={inv} />
      <Card className="s-card"
            actions={!DEMO && <>
              {["active", "paused", "waiting_user"].includes(inv.status) && <button className="btn btn-sm" onClick={stop}>Stop this research</button>}
              {inv.status !== "active" && <button className="btn btn-sm btn-danger" onClick={remove}>Delete</button>}
            </>}
            title="What you wrote">
        <p className="s-quote">{inv.problem_text}</p>
      </Card>
    </article>
  );
}

// ---------- page ----------

// The investigations pages in the simple view; the sidebar and top bar stay the app's own.
export function Simple({ path, link, navigate, setView }) {
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "") || "/";
  const caseId = clean.match(/^\/investigations\/(\d+)$/)?.[1];
  let page;
  if (clean === "/investigations/new") page = <NewResearch link={link} navigate={navigate} setView={setView} />;
  else if (caseId) page = <Case key={caseId} id={Number(caseId)} link={link} navigate={navigate} />;
  else page = <Home link={link} />;
  return <div className="simple">{page}</div>;
}
