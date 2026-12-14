import { Microscope, Plus } from "lucide-react";
import { api } from "../../api.js";
import { Card, Empty, PageIntro } from "../../components/ui.jsx";
import { ViewSwitch } from "../../components/ViewSwitch.jsx";
import { ErrorLine, Loading, OutcomeBadge, StatusBadge, fmtTime, human, useData } from "./common.jsx";

export function Investigations({ link }) {
  const { data, error, loading } = useData(() => api.research.list(), [], 10000);
  const rows = data ?? [];
  return (
    <>
      <div className="page-head">
        <PageIntro>
          Each investigation turns a health problem into a checked research report: intake and safety first, then
          a plan, a literature search, reading, an evidence matrix and the report.
        </PageIntro>
        <div className="page-actions">
          <ViewSwitch />
          <a className="btn btn-primary" {...link("/investigations/new")}><Plus size={15} /> New investigation</a>
        </div>
      </div>
      <ErrorLine error={error} />
      {loading && !data ? <Loading /> : !rows.length ? (
        <Card>
          <Empty icon={Microscope} title="No investigations yet"
                 action={<a className="btn btn-primary" {...link("/investigations/new")}>Start one</a>}>
            Describe a health problem in your own words and Helix researches it.
          </Empty>
        </Card>
      ) : (
        <Card flush>
          <div className="inv-list">
            {rows.map((r) => (
              <a key={r.id} className="inv-row" {...link(`/investigations/${r.id}`)}>
                <span className="inv-id mono">#{r.id}</span>
                <span className="inv-title">
                  {r.title || <span className="muted">Untitled</span>}
                  <span className="inv-sub">
                    {human(r.stage)}{r.systems?.length ? ` · ${r.systems.map(human).join(", ")}` : ""}
                    {r.synthetic ? " · synthetic" : ""}
                  </span>
                </span>
                <span className="inv-badges"><StatusBadge status={r.status} /><OutcomeBadge outcome={r.outcome} /></span>
                <time className="muted small">{fmtTime(r.updated_at)}</time>
              </a>
            ))}
          </div>
        </Card>
      )}
    </>
  );
}
