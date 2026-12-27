import { Link } from "react-router-dom";
import { CheckCircle2, Circle } from "lucide-react";
import { dashboard, safeLink } from "./api.js";
import { Panel, CountPill, PanelLink } from "../../components/PageLayout.jsx";
import { ErrorState, useResource } from "../team/common.jsx";

export const SCOPE_LABEL = { own: "your work", branch: "your branches", organization: "whole company" };

export function formatMetric(metric, currency) {
  if (metric.value == null) return "-";
  if (metric.format === "currency") {
    try { return new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(metric.value); } catch { return String(metric.value); }
  }
  return new Intl.NumberFormat("en-IN").format(metric.value);
}

// The server's widgets for this person. `enabled` is false when they may not see them.
export const useDashboardWidgets = (orgId, enabled) =>
  useResource(() => (enabled ? dashboard.widgets(orgId) : Promise.resolve(null)), [orgId, enabled]);

export function SetupChecklist({ orgId }) {
  const res = useResource(() => dashboard.checklist(orgId), [orgId]);
  const data = res.data;
  if (res.error) return <ErrorState what="the setup checklist" error={res.error} onRetry={res.retry} />;
  if (!data || !data.items.length || data.complete) return null;
  return (
    <Panel title="Finish setting up" action={<CountPill>{data.done_count} of {data.total} done</CountPill>}>
      <ul className="divide-y divide-card-border border-t border-card-border">
        {data.items.map((i) => {
          const link = safeLink(i.link);
          const body = <span className="min-w-0 flex-1"><span className={`type-body-md block ${i.done ? "text-on-surface-variant line-through" : "font-semibold text-on-surface"}`}>{i.label}</span>{i.hint && !i.done && <span className="type-body-sm block text-on-surface-variant">{i.hint}</span>}</span>;
          const icon = i.done ? <CheckCircle2 size={17} className="shrink-0 text-ok" aria-label="Done" /> : <Circle size={17} className="shrink-0 text-outline" aria-label="Not done" />;
          return <li key={i.key}>{link && !i.done ? <Link to={link} className="flex items-center gap-gutter-md py-gutter-sm hover:bg-surface-container-low">{icon}{body}</Link> : <div className="flex items-center gap-gutter-md py-gutter-sm">{icon}{body}</div>}</li>;
        })}
      </ul>
    </Panel>
  );
}

// Server widgets that the page does not fold into its own cards, one card each.
export default function DashboardWidgets({ widgets, currency }) {
  return widgets.map((w) => (
    <Panel key={w.key} title={w.label} action={safeLink(w.link) && <PanelLink to={w.link}>Open</PanelLink>}>
      {w.description && <p className="type-body-sm -mt-2 text-on-surface-variant">{w.description}</p>}
      <dl className="divide-y divide-card-border border-t border-card-border">
        {w.metrics.map((m) => (
          <div key={m.key} className="flex items-center justify-between gap-gutter-md py-gutter-sm">
            <dt className="min-w-0">
              <span className="type-body-md block text-on-surface">{m.label}</span>
              <span className="type-body-sm block text-on-surface-variant">{SCOPE_LABEL[m.scope]}</span>
            </dt>
            <dd className="type-title-lg shrink-0 tabular-nums text-on-surface">
              {safeLink(m.link) ? <Link to={m.link} className="draw">{formatMetric(m, currency)}</Link> : formatMetric(m, currency)}
            </dd>
          </div>
        ))}
      </dl>
    </Panel>
  ));
}
