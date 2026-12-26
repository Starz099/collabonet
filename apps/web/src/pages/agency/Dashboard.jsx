import { Link } from "react-router-dom";
import { BadgeCheck, ShieldAlert } from "lucide-react";
import { useApp } from "../../store.jsx";
import { PageHeader, Card, Chip } from "../../components/ui.jsx";
import { useResource } from "../../features/team/common.jsx";
import { agencyApi } from "../../features/agency/api.js";
import { Resource } from "../../features/agency/StateViews.jsx";

// Agency home. Every number, label and link comes from GET /organizations/{org}/agency/dashboard.
export default function AgencyDashboard() {
  const { session } = useApp();
  const orgId = session.orgId;
  const res = useResource(() => agencyApi.dashboard(orgId), [orgId]);
  return (
    <>
      <PageHeader title={res.data?.organization?.name || session.workspace?.name || "Agency"} sub={res.data?.organization?.tagline || "Your talent, team and requests at a glance."} />
      <Resource res={res} what="the agency dashboard" isEmpty={(d) => !d.metrics.length && d.verified}
        empty={{ title: "Nothing to show yet", text: "Your role does not include any dashboard numbers." }}>
        {(d) => (
          <div className="space-y-5">
            {d.verified
              ? <Chip tone="ok"><BadgeCheck size={12} />Verified agency</Chip>
              : <p role="status" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-warn"><ShieldAlert size={15} className="mt-0.5 shrink-0" />Your agency is not verified yet. Searching creators and sending requests need verification.</p>}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" data-testid="agency-metrics">
              {d.metrics.map((m) => {
                const body = (<><p className="text-sm text-muted">{m.label}</p><p className="mt-1 text-3xl font-semibold tabular-nums">{m.value}</p>{m.scope && m.scope !== "organization" && <p className="mt-1 text-xs text-faint">Scope: {m.scope}</p>}</>);
                return m.link?.startsWith("/agency/")
                  ? <Link key={m.key} to={m.link} className="block min-h-10"><Card className="p-4 transition-colors hover:bg-soft">{body}</Card></Link>
                  : <Card key={m.key} className="p-4">{body}</Card>;
              })}
            </div>
          </div>
        )}
      </Resource>
    </>
  );
}
