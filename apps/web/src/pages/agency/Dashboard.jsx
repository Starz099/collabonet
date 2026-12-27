import { BadgeCheck, Clock3, Megaphone, MessageCircle, Repeat, Search, Send, ShieldAlert, Sparkles, Tag, Users2 } from "lucide-react";
import { useApp } from "../../store.jsx";
import { PageHeader, Chip } from "../../components/ui.jsx";
import { useResource } from "../../features/team/common.jsx";
import { agencyApi } from "../../features/agency/api.js";
import MetricTiles from "../../components/MetricTiles.jsx";
import SetupNext, { useChecklistSteps } from "../../components/SetupNext.jsx";
import { Resource } from "../../features/agency/StateViews.jsx";

const ICONS = {
  represented_creators: Sparkles, requests_waiting: Clock3, swaps_waiting: Repeat, creators_open: Search,
  active_members: Users2, open_pitches: Send, active_campaigns: Megaphone, creator_replies: MessageCircle,
};
// Metrics that mean someone is waiting; a non-zero value gets the lime badge.
const WAITING = new Set(["requests_waiting", "swaps_waiting", "open_pitches", "creator_replies"]);

// Agency home. Every number, label and link comes from GET /organizations/{org}/agency/dashboard.
export default function AgencyDashboard() {
  const { session } = useApp();
  const orgId = session.orgId;
  const res = useResource(() => agencyApi.dashboard(orgId), [orgId]);
  const steps = useChecklistSteps(orgId);
  return (
    <>
      <PageHeader title={res.data?.organization?.name || session.workspace?.name || "Agency"} sub={res.data?.organization?.tagline || "Your talent, team and requests at a glance."} />
      <Resource res={res} what="the agency dashboard" isEmpty={(d) => !d.metrics.length && d.verified}
        empty={{ title: "Nothing to show yet", text: "Your role does not include any dashboard numbers." }}>
        {(d) => {
          // Up next: the first thing that is waiting on this agency, with its own link.
          const waiting = d.metrics.find((m) => WAITING.has(m.key) && m.value > 0 && m.link?.startsWith("/agency/"));
          const next = waiting ? { kicker: "Needs you next", chip: "Waiting", title: `${waiting.value} ${waiting.label.toLowerCase()}`, sub: "Open it to respond.", actions: [{ label: "Open", to: waiting.link, primary: true }] } : null;
          return (
          <div className="@container space-y-gutter-lg">
            <SetupNext steps={steps} next={next} />
            {d.verified
              ? <Chip tone="accent" className="px-gutter-md py-1"><BadgeCheck size={12} />Verified agency</Chip>
              : <p role="status" className="type-body-md flex items-start gap-gutter-sm rounded-xl border border-card-border bg-unread-container p-gutter-lg text-on-unread-container"><ShieldAlert size={16} className="mt-0.5 shrink-0" />Your agency is not verified yet. Searching creators and sending requests need verification.</p>}
            <MetricTiles testId="agency-metrics" scope={orgId} home="/agency" tiles={d.metrics.map((m) => ({
              key: m.key, label: m.label, icon: ICONS[m.key] || Tag, value: m.value, waiting: WAITING.has(m.key),
              sub: m.scope && m.scope !== "organization" ? `Scope: ${m.scope}` : null,
              to: m.link?.startsWith("/agency/") ? m.link : null, all: m.link, empty: "Nothing here right now.",
              load: m.listable ? () => agencyApi.dashboardItems(orgId, m.key).then((r) => r.items.map((i) => ({ ...i, to: i.link }))) : undefined,
            }))} />
          </div>
          );
        }}
      </Resource>
    </>
  );
}
