import { useEffect, useState } from "react";
import { api } from "../../api.js";
import { Card, PageIntro } from "../../components/ui.jsx";
import { ErrorLine } from "./common.jsx";

function Row({ id, label, hint, children }) {
  return (
    <div className="form-row">
      <div className="form-label">
        <label htmlFor={id}>{label}</label>
        {hint && <p>{hint}</p>}
      </div>
      <div className="form-control">{children}</div>
    </div>
  );
}

export function NewInvestigation({ link, navigate }) {
  const [profiles, setProfiles] = useState([]);
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState({ problem_text: "", title: "", profile: "", autonomy: "", synthetic: true });
  const [state, setState] = useState({ busy: false, error: null });

  useEffect(() => {
    api.research.profiles().then(setProfiles).catch(() => {});
    api.research.status().then((s) => {
      setStatus(s);
      setForm((f) => ({ ...f, profile: s.profile }));
    }).catch((e) => setState({ busy: false, error: e.message }));
  }, []);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const privacy = status?.privacy;
  const shares = privacy?.openai_project_shares_data;
  const quota = status?.quota?.find((q) => q.provider === "openai");
  const providers = status?.preflight?.providers ?? [];
  const blocked = shares == null ? "Answer the privacy question in Research settings first."
    : shares && !form.synthetic ? "This OpenAI project shares data with OpenAI, so only synthetic cases can run."
    : quota && !quota.case_can_start ? "Not enough of today's quota is left for a case. It resets at " + new Date(quota.next_reset).toLocaleString() + "."
    : null;

  const submit = async (e) => {
    e.preventDefault();
    setState({ busy: true, error: null });
    try {
      const body = { problem_text: form.problem_text, title: form.title, synthetic: form.synthetic };
      if (form.profile) body.profile = form.profile;
      if (form.autonomy) body.autonomy = form.autonomy;
      const inv = await api.research.create(body);
      navigate(`/investigations/${inv.id}`);
    } catch (err) {
      setState({ busy: false, error: err.message });
    }
  };

  return (
    <form onSubmit={submit} className="narrow">
      <PageIntro>Helix covers any human health problem. How well each area has been tested is shown.</PageIntro>

      <div className="notice notice-info mb">
        <span>
          Helix is a research tool, not a doctor. It reads published studies and reports what they say; it does not
          diagnose or treat. If you have severe or sudden symptoms, contact emergency services or a clinician now.
        </span>
      </div>

      <Card title="The problem" description="In your own words: what you feel, since when, what makes it better or worse." className="mb" flush>
        <Row id="inv-text" label="Problem" hint="Any language. Up to 20,000 characters.">
          <textarea id="inv-text" className="input textarea tall-text" value={form.problem_text} onChange={set("problem_text")}
                    maxLength={20000} required placeholder="For two weeks I have had…" />
        </Row>
        <Row id="inv-title" label="Title" hint="Only for this list. Optional.">
          <input id="inv-title" className="input" value={form.title} onChange={set("title")} maxLength={200} />
        </Row>
      </Card>

      <Card title="How it runs" className="mb" flush>
        <Row id="inv-profile" label="Profile" hint="Which models and budgets. Change the default in Research settings.">
          <select id="inv-profile" className="input select" value={form.profile} onChange={set("profile")}>
            {profiles.map((p) => <option key={p.id} value={p.id}>{p.id} – {p.description}</option>)}
          </select>
        </Row>
        <Row id="inv-autonomy" label="Plan approval" hint="Stop to let you review the hypotheses before the search?">
          <select id="inv-autonomy" className="input select" value={form.autonomy} onChange={set("autonomy")}>
            <option value="">Profile default</option>
            <option value="review_plan">Review the plan</option>
            <option value="autonomous">Run without stopping</option>
          </select>
        </Row>
        <Row id="inv-synth" label="Synthetic case" hint="A made-up case for testing. Real health text needs a provider project without data sharing.">
          <label className="check">
            <input id="inv-synth" type="checkbox" checked={form.synthetic} onChange={set("synthetic")} />
            This is a synthetic case, not a real person's health
          </label>
        </Row>
      </Card>

      <Card title="Who receives the text" className="mb">
        <p>
          The problem text and your answers are sent to: <strong>{providers.length ? providers.join(", ") : "–"}</strong>.
          {shares === true && " This OpenAI project shares inputs and outputs with OpenAI (complimentary quota), and OpenAI asks not to send sensitive information."}
          {shares === false && " This OpenAI project does not share data."}
          {shares == null && " "}
          {shares == null && <><a className="link" {...link("/settings/research")}>Answer the privacy question</a> before starting.</>}
        </p>
        {quota && (
          <p className="muted small mt">
            Today's {quota.provider} quota: {Math.round((quota.used + quota.reserved + quota.external) / 1000).toLocaleString()}k of{" "}
            {Math.round(quota.ceiling / 1000).toLocaleString()}k used.
          </p>
        )}
      </Card>

      <div className="form-actions">
        <ErrorLine error={state.error || blocked} />
        <a className="btn" {...link("/investigations")}>Cancel</a>
        <button type="submit" className="btn btn-primary" disabled={state.busy || !form.problem_text.trim() || !!blocked}>
          {state.busy ? "Starting…" : "Start investigation"}
        </button>
      </div>
    </form>
  );
}
