import { Link } from "react-router-dom";
import { CheckCircle2, Circle } from "lucide-react";
import { dashboard, safeLink } from "./api.js";
import { Card, CardHead, Stat } from "../../components/ui.jsx";
import { ErrorState, Skeleton, useResource } from "../team/common.jsx";

const SCOPE_LABEL = { own: "your work", branch: "your branches", organization: "whole company" };

function format(metric, currency) {
  if (metric.value == null) return "-";
  if (metric.format === "currency") {
    try { return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(metric.value); } catch { return String(metric.value); }
  }
  return new Intl.NumberFormat("en-IN").format(metric.value);
}

export function SetupChecklist({ orgId }) {
  const res = useResource(() => dashboard.checklist(orgId), [orgId]);
  const data = res.data;
  if (res.error) return <ErrorState what="the setup checklist" error={res.error} onRetry={res.retry} />;
  if (!data || !data.items.length || data.complete) return null;
  return (
    <Card className="mb-6">
      <CardHead title="Finish setting up" sub={`${data.done_count} of ${data.total} done`} />
      <ul className="divide-y divide-line">
        {data.items.map((i) => {
          const link = safeLink(i.link);
          const body = <span className="min-w-0 flex-1"><span className={`block text-sm ${i.done ? "text-muted line-through" : "font-medium"}`}>{i.label}</span>{i.hint && !i.done && <span className="text-xs text-muted">{i.hint}</span>}</span>;
          const icon = i.done ? <CheckCircle2 size={17} className="text-ok" aria-label="Done" /> : <Circle size={17} className="text-faint" aria-label="Not done" />;
          return <li key={i.key}>{link && !i.done ? <Link to={link} className="flex items-center gap-3 px-5 py-3 hover:bg-soft">{icon}{body}</Link> : <div className="flex items-center gap-3 px-5 py-3">{icon}{body}</div>}</li>;
        })}
      </ul>
    </Card>
  );
}

// Widgets the server returns for this person's permissions. Each metric is scoped by the person's own grant.
export default function DashboardWidgets({ orgId }) {
  const res = useResource(() => dashboard.widgets(orgId), [orgId]);
  if (res.loading && !res.data) return <Skeleton rows={2} />;
  if (res.error) return <ErrorState what="the dashboard" error={res.error} onRetry={res.retry} />;
  const { widgets, currency } = res.data;
  return (
    <>
      <SetupChecklist orgId={orgId} />
      {widgets.length > 0 && (
        <div className="mb-6 grid gap-4 md:grid-cols-2">
          {widgets.map((w) => (
            <Card key={w.key}>
              <CardHead title={w.label} sub={w.description} action={safeLink(w.link) && <Link to={w.link} className="draw text-xs text-muted">Open</Link>} />
              <div className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3">
                {w.metrics.map((m) => (
                  <Stat key={m.key} label={m.label} sub={SCOPE_LABEL[m.scope]}>
                    {safeLink(m.link) ? <Link to={m.link}>{format(m, currency)}</Link> : format(m, currency)}
                  </Stat>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
