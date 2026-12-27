import { BadgeCheck, Clock3, Megaphone, MessageCircle, Repeat, Search, Send, ShieldAlert, Sparkles, Users2 } from "lucide-react";
import { useApp } from "../../store.jsx";
import { inr } from "../../lib/data.js";
import { canAny } from "../../lib/perms.js";
import DashboardView from "../../components/dashboard/DashboardView.jsx";
import { useResource } from "../../features/team/common.jsx";
import { agencyApi } from "../../features/agency/api.js";
import { notifications, safeLink } from "../../features/company/api.js";
import { Resource } from "../../features/agency/StateViews.jsx";
import { dayLabel, plural, routeAllowed, short, sum } from "../../features/dashboard/model.js";

const ICONS = {
  represented_creators: Sparkles, requests_waiting: Clock3, swaps_waiting: Repeat, creators_open: Search,
  active_members: Users2, open_pitches: Send, active_campaigns: Megaphone, creator_replies: MessageCircle,
};
// Metrics that mean someone is waiting.
const WAITING = ["requests_waiting", "swaps_waiting", "open_pitches", "creator_replies"];
const CTA = { requests_waiting: "Track", swaps_waiting: "Track", open_pitches: "Open", creator_replies: "Follow up" };
// The four headline widgets, in order of preference; the next one steps in when a role cannot see one.
const HEADLINE = ["represented_creators", "requests_waiting", "creator_replies", "active_campaigns", "open_pitches", "creators_open", "swaps_waiting", "active_members"];

// The rows behind every listable metric, plus what the agency's represented creators share about their deals.
// A list the role may not read is simply empty.
async function loadExtras(orgId, metrics) {
  const lists = Object.fromEntries(await Promise.all(metrics.filter((m) => m.listable).map((m) =>
    agencyApi.dashboardItems(orgId, m.key).then((r) => [m.key, r.items]).catch(() => [m.key, []]))));
  const roster = await agencyApi.roster(orgId).then((r) => r.roster).catch(() => []);
  const shared = await Promise.all(roster.slice(0, 25).map((r) =>
    agencyApi.talentDeals(orgId, r.creator_id).then((x) => x.deals.map((d) => ({ ...d, creatorId: r.creator_id, creatorName: x.creator_name }))).catch(() => [])));
  return { lists, roster, deals: shared.flat() };
}

// Agency home. Numbers and rows come from /agency/dashboard, /talent/roster and /talent/{creator}/deals.
export default function AgencyDashboard() {
  const { state, session } = useApp();
  const orgId = session.orgId;
  const res = useResource(async () => {
    const data = await agencyApi.dashboard(orgId);
    return { ...data, ...(await loadExtras(orgId, data.metrics)) };
  }, [orgId, state.members, state.audit]);

  return (
    <Resource res={res} what="the agency dashboard" isEmpty={(d) => !d.metrics.length && d.verified}
      empty={{ title: "Nothing to show yet", text: "Your role does not include any dashboard numbers." }}>
      {(d) => <Agency d={d} state={state} session={session} />}
    </Resource>
  );
}

function Agency({ d, state, session }) {
  const orgId = session.orgId;
  const byKey = Object.fromEntries(d.metrics.map((m) => [m.key, m]));
  const rowsOf = (key) => (d.lists[key] || []).map((i) => ({ ...i, to: i.link }));
  const metricDetail = (m) => ({
    title: m.label, to: m.link, empty: "Nothing here right now.",
    load: m.listable ? () => agencyApi.dashboardItems(orgId, m.key).then((r) => r.items.map((i) => ({ ...i, to: i.link }))) : () => [],
  });

  const widgets = HEADLINE.filter((k) => byKey[k]).slice(0, 4).map((key) => {
    const m = byKey[key];
    const items = rowsOf(key);
    const groups = new Map();
    for (const i of items) { const name = i.meta?.[0] || i.chip; groups.set(name, (groups.get(name) || 0) + 1); }
    const segs = [...groups].sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ key: name, value, info: `${name}: ${value}` }));
    return {
      key, label: m.label, icon: ICONS[key] || Sparkles, value: m.value, hint: `Show ${m.label.toLowerCase()}`,
      badge: WAITING.includes(key) && m.value > 0 ? { tone: "hero", text: "Waiting" } : null,
      caption: segs[0]?.info || "Nothing right now",
      viz: { type: "segments", label: `${m.label} breakdown`, items: segs, left: plural(segs.length, "group"), right: items.length ? "Hover bar" : "" },
      detail: metricDetail(m),
    };
  });

  const actions = {
    to: "/agency/talent",
    items: WAITING.flatMap((key) => (byKey[key] ? rowsOf(key).map((i) => ({
      label: i.title, sub: [byKey[key].label, ...(i.meta || [])].join(" · "), to: safeLink(i.to), cta: CTA[key], names: [i.title], hint: `${byKey[key].label}: ${i.title}`,
    })) : [])),
  };

  const first = actions.items[0];
  const represented = d.roster.map((r) => r.creator_name);
  const spotlight = {
    kicker: first ? "Needs you next" : "Up next",
    chips: ["Agency", d.verified ? "Verified" : "Not verified"],
    title: first ? first.label : d.organization.name,
    description: first ? first.sub : d.organization.tagline || "Your talent, team and requests at a glance.",
    tracker: d.roster.length ? {
      date: "Roster", used: d.deals.length ? new Set(d.deals.filter((x) => x.status === "active").map((x) => x.creatorId)).size : 0,
      total: d.roster.length, to: "/agency/talent", hint: "Represented creators with an active deal",
    } : null,
    people: represented, moreLabel: plural(represented.length, "represented creator"),
    peopleDetail: { title: "Represented creators", to: "/agency/talent", empty: "No represented creators yet.", load: () => d.roster.map((r) => ({ id: r.id, title: r.creator_name, meta: [r.staffer_name && `Staffer ${r.staffer_name}`], chip: "Represented", to: "/agency/talent" })) },
    action: first ? { label: CTA[WAITING.find((k) => byKey[k] && rowsOf(k).length)] === "Follow up" ? "Follow up" : "Open", to: first.to || "/agency/talent" } : d.verified ? { label: "Find creators", to: "/agency/find-creators" } : { label: "Open talent", to: "/agency/talent" },
  };

  // Money only for deals whose creator shares amounts with this agency.
  const priced = d.deals.filter((x) => x.amounts);
  const active = priced.filter((x) => x.status === "active");
  const milestones = priced.flatMap((x) => (x.amounts.milestones || []).map((m) => ({ ...m, deal: x })));
  const released = sum(milestones.filter((m) => m.released_at), (m) => m.amount);
  const funded = sum(milestones.filter((m) => ["funded", "ready_for_release"].includes(m.status) && !m.released_at), (m) => m.amount);
  const pool = sum(priced.filter((x) => x.status !== "cancelled"), (x) => x.amounts.total_amount);
  const moneyDetail = (title, list, amount) => ({
    title, to: "/agency/talent", empty: "No shared amounts here.",
    load: () => list.map((x, i) => ({ id: i, title: x.deal?.title || x.title, meta: [x.deal?.creatorName || x.creatorName, inr(amount(x))], chip: x.status, to: "/agency/talent" })),
  });
  const finance = {
    sub: "Shared talent deals", label: "Value in active deals", value: inr(sum(active, (x) => x.amounts.total_amount)),
    badge: `${active.length} active`, scope: "Shared with you", hint: "Deals whose creators share amounts with your agency",
    detail: moneyDetail("Talent deals by value", priced, (x) => x.amounts.total_amount),
    segments: [
      { label: "Funded", value: funded, text: inr(funded), fill: "bg-accent-lime" },
      { label: "Released", value: released, text: inr(released), fill: "bg-periwinkle-container" },
      { label: "Not yet funded", value: Math.max(0, pool - funded - released), text: inr(Math.max(0, pool - funded - released)), fill: "bg-primary" },
    ],
    poolLabel: "Total pool", pool: inr(pool),
    cards: [
      { label: "Funded", value: inr(funded), sub: "Awaiting release", fill: "bg-accent-lime", detail: moneyDetail("Funded milestones", milestones.filter((m) => ["funded", "ready_for_release"].includes(m.status) && !m.released_at), (m) => m.amount) },
      { label: "Released", value: inr(released), sub: "Paid to talent", fill: "bg-periwinkle-container", detail: moneyDetail("Released milestones", milestones.filter((m) => m.released_at), (m) => m.amount) },
    ],
  };

  const dealItems = d.deals.map((x) => ({
    id: x.id, to: "/agency/talent", title: x.title, status: x.status, name: x.creatorName,
    sub: [x.creatorName, x.brand_name, x.next_due_at && `due ${dayLabel(String(x.next_due_at).slice(0, 10))}`].filter(Boolean).join(" · "),
    money: x.amounts ? `${short(x.amounts.total_amount)} · ${String(x.amounts.funding_status).replaceAll("_", " ")}` : "Amount not shared",
    hint: "Open the talent workspace",
  }));

  const unreadDetail = {
    title: "Unread notifications", empty: "You are all caught up.",
    load: () => notifications.list(`/organizations/${orgId}`, { unread: true }).then((r) => r.notifications.map((n) => ({ id: n.id, title: n.title, meta: [n.body], to: safeLink(n.link) }))),
  };
  const waitingMetrics = WAITING.filter((k) => byKey[k]).map((k) => byKey[k]);
  const pending = {
    open: actions.items.length,
    rows: [
      { key: "unread", label: "Unread notifications", pill: "Open", detail: unreadDetail },
      ...waitingMetrics.map((m) => ({ key: m.key, label: m.label, pill: m.value, to: safeLink(m.link), detail: metricDetail(m) })),
    ],
  };

  const members = state.members || [];
  const weekAgo = Date.now() - 7 * 864e5;
  const logs = (state.audit || []).filter((a) => new Date(a.t).getTime() >= weekAgo);
  const teamTo = canAny(session, ["org.team.members.view"]) ? "/agency/team" : null;
  const team = {
    to: teamTo,
    tiles: [
      { label: "Active", value: byKey.active_members?.value ?? members.filter((m) => m.status === "active").length, to: teamTo, hint: "Active team members" },
      { label: "Invited", value: members.filter((m) => m.status === "invited").length, to: teamTo, hint: "Invited, not joined yet" },
      { label: "7d logs", value: logs.length, hint: "Logged actions in the last 7 days", detail: { title: "Activity in 7 days", empty: "No logged actions.", load: () => logs.map((a) => ({ id: a.id, title: a.text, meta: [a.actor, dayLabel(String(a.t).slice(0, 10))] })) } },
    ],
  };

  return (
    <div data-testid="agency-metrics">
      <DashboardView
        allow={routeAllowed(session)}
        title={`Good day, ${session.person.name.split(" ")[0]}`}
        notice={d.verified
          ? <p className="type-label-md mb-gutter-sm inline-flex items-center gap-1 rounded-full bg-accent-lime px-gutter-md py-1 text-on-accent-lime"><BadgeCheck size={12} />Verified agency</p>
          : <p role="status" className="type-body-md mb-gutter-sm flex items-start gap-gutter-sm rounded-xl border border-card-border bg-unread-container p-gutter-md text-on-unread-container"><ShieldAlert size={16} className="mt-0.5 shrink-0" />Your agency is not verified yet. Searching creators and sending requests need verification.</p>}
        spotlight={spotlight}
        widgets={widgets}
        actions={actions}
        deals={{ title: "Talent deals in your view", items: dealItems, to: "/agency/talent", linkLabel: "All talent", empty: "No shared deals yet." }}
        pipeline={{
          to: "/agency/campaigns",
          rows: d.metrics.filter((m) => m.key !== "active_members").map((m) => ({ key: m.key, icon: ICONS[m.key] || Sparkles, count: m.value, text: m.label, to: safeLink(m.link), detail: metricDetail(m) })),
        }}
        finance={finance}
        pending={pending}
        team={team}
      />
    </div>
  );
}
