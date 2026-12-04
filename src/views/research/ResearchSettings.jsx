import { useEffect, useState } from "react";
import { api } from "../../api.js";
import { Card, PageIntro } from "../../components/ui.jsx";
import { Badge, ErrorLine, Loading, Table, fmtTime, fmtTokens, human, useData } from "./common.jsx";

function Row({ id, label, hint, children }) {
  return (
    <div className="form-row">
      <div className="form-label"><label htmlFor={id}>{label}</label>{hint && <p>{hint}</p>}</div>
      <div className="form-control">{children}</div>
    </div>
  );
}

export function ResearchSettings({ link }) {
  const settings = useData(() => api.research.settings(), []);
  const status = useData(() => api.research.status(), [], 15000);
  const models = useData(() => api.research.models(), []);
  const knowledge = useData(() => api.research.knowledge(), []);
  const [profiles, setProfiles] = useState([]);
  const [profile, setProfile] = useState("budget");
  const [text, setText] = useState("{}");
  const [state, setState] = useState({ busy: false, error: null, saved: false });

  useEffect(() => { api.research.profiles().then(setProfiles).catch(() => {}); }, []);
  useEffect(() => {
    if (!settings.data) return;
    setProfile(settings.data.profile);
    setText(JSON.stringify(settings.data.overrides, null, 2));
  }, [settings.data]);

  const parsed = (() => { try { return [JSON.parse(text), null]; } catch (e) { return [null, e.message]; } })();
  const run = async (fn, after = () => {}) => {
    setState({ busy: true, error: null, saved: false });
    try { await fn(); after(); setState({ busy: false, error: null, saved: true }); } catch (e) { setState({ busy: false, error: e.message, saved: false }); }
  };
  const save = (overrides = parsed[0]) => run(async () => { await api.research.saveSettings({ profile, overrides }); }, () => { settings.reload(); status.reload(); models.reload(); });
  const setPrivacy = (shares) => {
    const overrides = { ...(parsed[0] ?? {}), privacy: { ...((parsed[0] ?? {}).privacy ?? {}), openai_project_shares_data: shares } };
    setText(JSON.stringify(overrides, null, 2));
    save(overrides);
  };

  if (!settings.data) return settings.error ? <ErrorLine error={settings.error} /> : <Loading />;
  const s = status.data;
  const shares = s?.privacy?.openai_project_shares_data;
  const warnings = s?.preflight?.warnings ?? [];
  return (
    <>
      <PageIntro>How investigations run: the profile (models, efforts and budgets), privacy and the daily quota.</PageIntro>

      <Card title="Privacy" description="Answer this before the first investigation (B16.3)." className="mb" flush>
        <Row id="privacy-shares" label="Does your OpenAI project share data with OpenAI?" hint="Projects with data sharing on get the complimentary daily quota; OpenAI asks not to send sensitive information to them.">
          <div className="stack">
          <div className="q-choices">
            {[[true, "Yes, it shares data"], [false, "No"]].map(([v, l]) => (
              <label key={l} className="check"><input type="radio" name="privacy-shares" checked={shares === v} onChange={() => setPrivacy(v)} disabled={state.busy} /> {l}</label>
            ))}
          </div>
          {shares == null && <p className="bad small mt">Not answered: investigations are blocked.</p>}
          {s && <p className="muted small mt">Mode: <code>{s.privacy.mode}</code>. {s.privacy.mode === "shared_synthetic" ? "Synthetic cases only." : "Real cases, with their own ceilings."} Prompts are {s.privacy.store_prompts ? "" : "not "}stored.</p>}
          </div>
        </Row>
      </Card>

      <Card title="Today's quota" className="mb" flush>
        {!s ? <Loading /> : !s.quota.length ? <p className="muted pad">No provider is under a daily quota.</p> : (
          <dl className="kv">
            {s.quota.map((q) => (
              <div key={q.provider}>
                <dt>{q.provider} · {q.day_utc} UTC</dt>
                <dd>{q.daily_quota
                  ? <>{fmtTokens(q.used + q.reserved + q.external)} of {fmtTokens(q.ceiling)} used · resets {fmtTime(q.next_reset)} · {q.case_can_start ? <span className="ok">a 2M case can start</span> : <span className="bad">not enough for a 2M case</span>} · HELIX_DAILY_QUOTA=true</>
                  : <><span className="bad">daily quota off</span> (HELIX_DAILY_QUOTA=false): usage is billed, never stopped · {fmtTokens(q.used)} used today</>}</dd>
              </div>
            ))}
          </dl>
        )}
      </Card>

      <Card title="Profile and overrides" description="Overrides are JSON on top of the profile, e.g. {&quot;guards&quot;: {&quot;max_tokens&quot;: 2000000}}." className="mb" flush>
        <Row id="rs-profile" label="Profile">
          <select id="rs-profile" className="input select" value={profile} onChange={(e) => setProfile(e.target.value)}>
            {profiles.map((p) => <option key={p.id} value={p.id}>{p.id} – {p.description}</option>)}
          </select>
        </Row>
        <Row id="rs-json" label="Overrides" hint={parsed[1] ? <span className="bad">{parsed[1]}</span> : "Valid JSON."}>
          <textarea id="rs-json" className="input textarea mono json-edit" value={text} onChange={(e) => setText(e.target.value)} spellCheck={false} />
        </Row>
        <div className="form-actions pad">
          <ErrorLine error={state.error} />
          {state.saved && !state.error && <span className="ok">Saved</span>}
          <button className="btn" disabled={state.busy} onClick={() => window.confirm("Reset to the budget profile with no overrides?") && run(() => api.research.resetSettings(), () => { settings.reload(); status.reload(); })}>Reset</button>
          <button className="btn btn-primary" disabled={state.busy || !!parsed[1]} onClick={() => save()}>Save</button>
        </div>
        {!!warnings.length && (
          <div className="pad">
            <h3 className="sub">Warnings</h3>
            <ul className="plain">{warnings.map((w) => <li key={w} className="small">{w}</li>)}</ul>
          </div>
        )}
      </Card>

      <Card title="Models" description="The model behind each role. A probe sends a few tokens to check each model answers." className="mb" flush
            actions={<button className="btn btn-sm" disabled={state.busy} onClick={() => run(() => api.research.probe(), models.reload)}>Probe models</button>}>
        {!models.data ? <Loading /> : (
          <Table rows={Object.entries(models.data.roles).map(([role, r]) => ({ role, ...r }))} rowKey={(r) => r.role} cols={[
            { key: "role", label: "Role", className: "mono" },
            { key: "members", label: "Models", render: (r) => r.members.map((m) => `${m.model}${m.effort ? ` @${m.effort}` : ""}`).join(", ") },
            { key: "probe", label: "Probe", render: (r) => {
              const p = models.data.probes[r.members[0]?.model];
              return p ? <Badge tone={p.ok ? "badge-ok" : "badge-bad"}>{p.ok ? "ok" : "failed"}</Badge> : <span className="muted small">not probed</span>;
            } },
          ]} />
        )}
      </Card>

      <Card title="Clinical knowledge" className="mb" flush
            actions={<a className="btn btn-sm" {...link("/settings/research/readiness")}>Readiness by body system</a>}>
        {!knowledge.data ? <Loading /> : (
          <>
            <dl className="kv">
              <div><dt>Universal safety floor</dt><dd>v{knowledge.data.floor.version} · {knowledge.data.floor.rules} rules</dd></div>
              {knowledge.data.packs.map((p) => <div key={p.complaint}><dt>Pack: {human(p.complaint)}</dt><dd>v{p.version} · {p.red_flags} red flags · {p.etiologies} causes</dd></div>)}
              <div><dt>Grounding cache</dt><dd>{knowledge.data.cache.entries} entries{knowledge.data.cache.oldest ? `, oldest ${fmtTime(knowledge.data.cache.oldest)}` : ""}</dd></div>
            </dl>
            <div className="form-actions pad">
              <button className="btn btn-sm btn-danger" disabled={state.busy || !knowledge.data.cache.entries}
                      onClick={() => window.confirm("Clear the grounding cache? The next cases ground their complaints afresh (more tokens).") && run(() => api.research.clearKnowledgeCache(), knowledge.reload)}>
                Clear the grounding cache
              </button>
            </div>
          </>
        )}
      </Card>
    </>
  );
}

export function Readiness() {
  const { data, error } = useData(() => api.research.readiness(), []);
  if (!data) return error ? <ErrorLine error={error} /> : <Loading />;
  return (
    <>
      <PageIntro>How well each body system has been evaluated. Until the evaluation runs (M3), every system is untested.</PageIntro>
      <Card flush>
        <Table rows={data.systems} rowKey={(r) => r.system} cols={[
          { key: "system", label: "Body system", render: (r) => human(r.system) },
          { key: "label", label: "Readiness", render: (r) => <Badge tone={r.label === "tested" ? "badge-ok" : r.label === "untested" ? "" : "badge-warn"}>{r.label}</Badge> },
        ]} />
      </Card>
    </>
  );
}
