import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";
import { Card, PageIntro } from "../../components/ui.jsx";
import { useDemoProblem } from "../../components/DemoBar.jsx";
import { ViewSwitch } from "../../components/ViewSwitch.jsx";
import { ErrorLine } from "./common.jsx";

const fmtK = (n) => n >= 1_000_000 ? `${(n / 1_000_000).toFixed(2).replace(/\.?0+$/, "")}M` : `${Math.round(n / 1000).toLocaleString()}k`;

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
  const [form, setForm] = useState({ problem_text: "", title: "", profile: "", autonomy: "", synthetic: true,
                                     millions: "2", papers: "", usd: "" });
  const fill = useCallback((problem_text) => setForm((f) => ({ ...f, problem_text })), []);
  useDemoProblem(fill);
  const [shape, setShape] = useState(null);
  const [state, setState] = useState({ busy: false, error: null });

  useEffect(() => {
    api.research.profiles().then(setProfiles).catch(() => {});
    api.research.status().then((s) => {
      setStatus(s);
      setForm((f) => ({ ...f, profile: s.profile }));
    }).catch((e) => setState({ busy: false, error: e.message }));
  }, []);

  // The case shape for this token limit (papers, rounds, cost, quota days): settings.case_shape on the server.
  const tokens = Math.round(Number(form.millions) * 1_000_000);
  const tokensOk = Number.isFinite(tokens) && tokens >= 1_000_000 && tokens <= 10_000_000;
  const papers = form.papers.trim() === "" ? null : Number(form.papers);
  const papersOk = papers == null || (Number.isInteger(papers) && papers >= 1 && papers <= 200);
  const usd = form.usd.trim() === "" ? null : Number(form.usd);
  const usdOk = usd == null || (Number.isFinite(usd) && usd > 0);
  useEffect(() => {
    if (!tokensOk || !papersOk) { setShape(null); return undefined; }
    const t = setTimeout(() => {
      api.research.caseShape(papers == null ? { max_tokens: tokens } : { max_tokens: tokens, max_papers: papers })
        .then(setShape).catch(() => setShape(null));
    }, 250);
    return () => clearTimeout(t);
  }, [tokens, papers, tokensOk, papersOk]);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const privacy = status?.privacy;
  const shares = privacy?.openai_project_shares_data;
  const quota = status?.quota?.find((q) => q.provider === "openai");
  const providers = status?.preflight?.providers ?? [];
  const blocked = shares == null ? "Answer the privacy question in Research settings first."
    : shares && !form.synthetic ? "This OpenAI project shares data with OpenAI, so only synthetic cases can run."
    : !tokensOk ? "The token limit must be between 1M and 10M."
    : !papersOk ? "Max papers must be a whole number from 1 to 200."
    : !usdOk ? "The USD limit must be above 0."
    : quota && quota.remaining != null && shape && quota.remaining < shape.start_need
      ? `Today's quota has ${fmtK(quota.remaining)} left; this case needs ${fmtK(shape.start_need)} to start. It resets at ${new Date(quota.next_reset).toLocaleString()}.`
    : null;

  const submit = async (e) => {
    e.preventDefault();
    setState({ busy: true, error: null });
    try {
      const body = { problem_text: form.problem_text, title: form.title, synthetic: form.synthetic };
      if (form.profile) body.profile = form.profile;
      if (form.autonomy) body.autonomy = form.autonomy;
      body.max_tokens = tokens;
      if (papers != null) body.max_papers = papers;
      if (usd != null) body.max_cost_usd = usd;
      const inv = await api.research.create(body);
      navigate(`/investigations/${inv.id}`);
    } catch (err) {
      setState({ busy: false, error: err.message });
    }
  };

  return (
    <form onSubmit={submit}>
      <div className="page-head">
        <PageIntro>Helix covers any human health problem. How well each area has been tested is shown.</PageIntro>
        <div className="page-actions"><ViewSwitch /></div>
      </div>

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

      <Card title="Limits" description="The investigation stops at whichever limit comes first. A bigger budget reads more papers over more rounds." className="mb" flush>
        <Row id="inv-tokens" label="Token limit" hint="Millions of tokens, 1 to 10. The hard cap for this case.">
          <input id="inv-tokens" className="input" type="number" min="1" max="10" step="0.5" value={form.millions}
                 onChange={set("millions")} required />
        </Row>
        <Row id="inv-papers" label="Max papers" hint="Empty = as many as the token limit fits. Reading stops earlier if the tokens run out.">
          <input id="inv-papers" className="input" type="number" min="1" max="200" step="1" value={form.papers}
                 onChange={set("papers")} placeholder={shape && papers == null ? `${shape.papers} (auto)` : ""} />
        </Row>
        <Row id="inv-usd" label="USD limit" hint="Optional. Stops the case at this cost (list price), for a billed project.">
          <input id="inv-usd" className="input" type="number" min="0.5" step="0.5" value={form.usd} onChange={set("usd")}
                 placeholder={shape ? "none (≈ $" + shape.usd_estimate.toFixed(2) + " at the token limit)" : "none"} />
        </Row>
        {shape && (
          <p className="muted small pad">
            ≈ {shape.papers} papers in {shape.rounds === 1 ? "one round" : `${shape.rounds} rounds (${shape.round1_papers} first, then up to ${shape.later_round_papers} per round)`}
            {" "}· up to ≈ ${shape.usd_estimate.toFixed(2)} at list price ·{" "}
            {!shape.daily_quota ? "daily quota off: runs straight through, usage is billed"
              : shape.quota_days <= 1 ? "fits in one quota day"
              : `needs about ${shape.quota_days} quota days: it stops at ${fmtK(shape.daily_ceiling)} a day and continues after each reset`}
            {form.profile && form.profile !== "budget" && " · paper and round shape apply to the budget profile only"}
          </p>
        )}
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
            {quota.daily_quota
              ? <>Today's {quota.provider} quota: {fmtK(quota.used + quota.reserved + quota.external)} of {fmtK(quota.ceiling)} used.</>
              : <>Daily quota off (HELIX_DAILY_QUOTA=false): {quota.provider} usage is billed, never stopped. {fmtK(quota.used)} used today.</>}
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
