import { CalendarClock, CheckCircle2, CircleDot, Clock3, Handshake, Tag, UserRound, Users2 } from "lucide-react";
import { useApp } from "../../store.jsx";
import { ORG, TODAY, creatorById } from "../../lib/data.js";
import { brandScope, brandTasks } from "../../lib/scope.js";
import { dealTotal, heldAmount } from "../../lib/deal.js";
import { brandCan, canAny } from "../../lib/perms.js";
import DashboardView from "../../components/dashboard/DashboardView.jsx";
import { SCOPE_LABEL, formatMetric, useDashboardWidgets } from "../../features/company/DashboardWidgets.jsx";
import { safeLink, notifications } from "../../features/company/api.js";
import { KINDS } from "../../features/company/StatTiles.jsx";
import { api } from "../../features/messaging/api.js";
import { dayLabel, dealRow, finance, plural, routeAllowed, segments, short, sum, timeOf, weekBars } from "../../features/dashboard/model.js";
import { ErrorState } from "../../features/team/common.jsx";

const PIPELINE_ICON = { open_briefs: CircleDot, applicants_waiting: Users2, invites_pending: CalendarClock, live_deals: Handshake, approvals_waiting: CheckCircle2 };
const ctaFor = (label = "") => (/review|applicat/i.test(label) ? "Review" : /approv|sign|walk-in/i.test(label) ? "Approve" : /fund/i.test(label) ? "Fund" : "Open");
const TEAM_TILE = { active_members: "Active", invited_members: "Invited", actions_last_7_days: "7d logs" };

export default function BrandHome() {
  const { state, session, branchView, setBranchView } = useApp();
  const p = session.person;
  const orgId = session.orgId;
  const sc = brandScope(state, session);
  const tasks = brandTasks(state, session);
  const showMoney = brandCan(p, "viewPayments") !== "n";
  const allow = routeAllowed(session);
  const sees = {
    events: allow("/brand/events"), deals: allow("/brand/deals"), approvals: allow("/brand/approvals"),
    applicants: canAny(p, ["org.briefs.applicants.view"]),
  };
  const scopeName = p.scope === "branch" ? `${p.branch} branch` : branchView;

  const showWidgets = Boolean(orgId && canAny(p, ["org.dashboard.home.view"]));
  const res = useDashboardWidgets(orgId, showWidgets);
  const widgetsByKey = Object.fromEntries(((showWidgets && res.data?.widgets) || []).map((w) => [w.key, w]));

  // Dialog rows are re-fetched on each open, then narrowed to the branch in view.
  const inView = (ids) => (rows) => (branchView === "All branches" && p.scope !== "branch" ? rows : rows.filter((r) => ids.has(r.id)));
  const kindDetail = (key, ids) => {
    const k = KINDS[key];
    return { title: k.label, to: k.all, empty: k.empty, load: () => k.load(orgId).then((rows) => inView(ids)(rows).map(k.row)) };
  };

  const active = sc.deals.filter((d) => d.status === "active");
  const waiting = sc.deals.filter((d) => d.status === "pending_funding");
  const funded = active.filter((d) => heldAmount(d) > 0);
  const applicants = state.applications.filter((a) => a.status === "applied" && sc.briefs.some((b) => b.id === a.briefId));
  const approvals = sc.approvals.filter((a) => a.status === "pending");
  const byType = segments(approvals, (a) => a.type, (a) => a.type.charAt(0).toUpperCase() + a.type.slice(1), "Approvals by type");
  const byBrief = segments(applicants, (a) => a.briefId, (a) => a.briefTitle, "Applicants by brief");

  const widgets = [
    {
      key: "active", label: "Active deals", icon: Tag, value: active.length, hint: "Show active deals",
      badge: showMoney ? { text: short(sum(active, dealTotal)) } : null, caption: `${plural(active.length, "deal")} running`,
      viz: weekBars(active, showMoney), detail: kindDetail("active", new Set(active.map((d) => d.id))),
    },
    {
      key: "funding", label: "Waiting for funding", icon: Clock3, value: waiting.length, hint: "Show deals waiting for funding",
      badge: { tone: "info", text: waiting.length ? "Action" : "Ready" },
      caption: showMoney ? `${short(sum(sc.deals, heldAmount))} held in escrow` : "Amounts hidden",
      viz: { type: "stack", text: `${funded.length}/${active.length}`, info: `${funded.length} of ${active.length} active deals hold funds in escrow` },
      detail: kindDetail("funding", new Set(waiting.map((d) => d.id))),
    },
    {
      key: "applicants", label: "Applicants to review", icon: UserRound, value: applicants.length, hint: "Show applicants",
      badge: applicants.length ? { text: `+${applicants.length}` } : null,
      caption: byBrief.items[0]?.info || "No applicants waiting",
      viz: { ...byBrief, left: plural(byBrief.items.length, "brief"), right: "Hover bar" },
      detail: kindDetail("applicants", new Set(applicants.map((a) => a.id))),
    },
    {
      key: "approvals", label: "Approvals waiting", icon: CheckCircle2, value: approvals.length, hint: "Show pending approvals",
      badge: approvals.length ? { tone: "hero", text: "Due" } : null, caption: approvals[0]?.title || "Nothing to approve",
      viz: { ...byType, left: byType.items[0] ? `${byType.items[0].name} stage` : "All clear", right: approvals[0] ? `Since ${dayLabel(approvals[0].at?.slice(0, 10))}` : "" },
      detail: kindDetail("approvals", new Set(approvals.map((a) => a.id))),
    },
  ];

  // Spotlight: the next published event that has not happened yet.
  const upcoming = sc.events.filter((e) => ["published", "full"].includes(e.status) && e.date >= TODAY).sort((a, b) => a.date.localeCompare(b.date));
  const ev = upcoming[0];
  const moreSpotlights = !sees.events ? [] : upcoming.slice(1).map((e) => {
    const yes = (e.attendees || []).filter((r) => r.status === "confirmed");
    const wait = (e.attendees || []).filter((r) => r.status === "pending");
    const m = e.mode === "walkin" ? "Walk-in" : "Invite-only";
    return {
      kicker: "Coming up", chips: [m, e.branch], title: e.title, description: e.description,
      place: [e.venue || e.branch, m].filter(Boolean).join(" \u00B7 "), time: timeOf(e.startsAt),
      tracker: { date: dayLabel(e.date), used: e.confirmedCount || yes.length, waiting: wait.length, total: e.capacity || yes.length || 0, to: `/brand/events/${e.id}`, hint: `${yes.length} confirmed, ${wait.length} waiting for approval` },
      people: yes.map((r) => creatorById(r.creatorId).name), moreLabel: yes.length > 4 ? `+${yes.length - 4} attending` : plural(yes.length, "attendee"),
      peopleDetail: { title: `${e.title} guests`, to: `/brand/events/${e.id}`, empty: "Nobody has joined yet.", load: () => (e.attendees || []).map((r, i) => ({ id: i, title: creatorById(r.creatorId).name, chip: r.status })) },
      action: { label: "View event", to: `/brand/events/${e.id}` },
    };
  });
  const going = (ev?.attendees || []).filter((r) => r.status === "confirmed");
  const pendingWalkins = (ev?.attendees || []).filter((r) => r.status === "pending");
  const names = going.map((r) => creatorById(r.creatorId).name);
  const mode = ev?.mode === "walkin" ? "Walk-in" : "Invite-only";
  const spotlight = !sees.events ? null : ev
    ? {
      kicker: "Up next", chips: [mode, ev.branch], title: ev.title, description: ev.description,
      place: [ev.venue || ev.branch, mode].filter(Boolean).join(" · "), time: timeOf(ev.startsAt),
      tracker: { date: dayLabel(ev.date), used: ev.confirmedCount || going.length, waiting: pendingWalkins.length, total: ev.capacity || going.length || 0, to: `/brand/events/${ev.id}`, hint: `${going.length} confirmed, ${pendingWalkins.length} waiting for approval` },
      people: names, moreLabel: going.length > 4 ? `+${going.length - 4} attending` : plural(going.length, "attendee"),
      peopleDetail: { title: `${ev.title} guests`, to: `/brand/events/${ev.id}`, empty: "Nobody has joined yet.", load: () => (ev.attendees || []).map((r, i) => ({ id: i, title: creatorById(r.creatorId).name, chip: r.status })) },
      action: { label: "View event", to: `/brand/events/${ev.id}` },
    }
    : {
      kicker: "Up next", chips: [scopeName], title: "No upcoming event", description: "Publish an event to see it here with its guest list.",
      action: { label: "Open events", to: "/brand/events" },
    };

  const peopleFor = (t) => {
    const [, , kind, id] = t.to.split("/");
    if (kind === "briefs") return applicants.filter((a) => a.briefId === id).map((a) => creatorById(a.creatorId).name);
    if (kind === "events") return (sc.events.find((e) => e.id === id)?.attendees || []).filter((r) => r.status === "pending").map((r) => creatorById(r.creatorId).name);
    if (kind === "deals") { const d = sc.deals.find((x) => x.id === id); return d ? [creatorById(d.creatorId).name] : []; }
    return [];
  };
  const actions = { to: "/brand/approvals", items: tasks.map((t) => ({ label: t.label, sub: t.sub, to: t.to, cta: ctaFor(t.label), names: peopleFor(t), hint: `${t.label}: ${t.sub}` })) };

  const invitesDetail = {
    title: "Invites awaiting an answer", empty: "No invites are waiting.",
    load: () => api(`/organizations/${orgId}/invitations?limit=100`).then((r) => r.invitations.filter((i) => i.status === "invited")
      .map((i) => ({ id: i.id, title: i.campaign_title || "Invite", meta: [creatorById(i.creator_id).name, i.target], chip: "invited", to: "/brand/roster" }))),
  };
  const pipelineRows = widgetsByKey.pipeline
    ? widgetsByKey.pipeline.metrics.map((m) => ({
      key: m.key, icon: PIPELINE_ICON[m.key] || CircleDot, count: formatMetric(m), text: `${m.label} — ${SCOPE_LABEL[m.scope]}`,
      to: safeLink(m.link), detail: m.key === "invites_pending" ? invitesDetail : null,
    }))
    : [
      { key: "open_briefs", icon: CircleDot, count: sc.briefs.filter((b) => b.status === "published").length, text: "Open briefs", to: "/brand/briefs" },
      { key: "applicants_waiting", icon: Users2, count: applicants.length, text: "Applicants to review", to: "/brand/briefs" },
      { key: "live_deals", icon: Handshake, count: active.length, text: "Deals in progress", to: "/brand/deals" },
    ];
  if (sees.approvals) pipelineRows.push({ key: "approvals_waiting", icon: CheckCircle2, count: approvals.length, text: "Approvals awaiting a decision", to: "/brand/approvals" });

  const unreadDetail = {
    title: "Unread notifications", empty: "You are all caught up.",
    load: () => notifications.list(`/organizations/${orgId}`, { unread: true }).then((r) => r.notifications.map((n) => ({ id: n.id, title: n.title, meta: [n.body], to: safeLink(n.link) }))),
  };
  const pendingRows = [
    ...(widgetsByKey.tasks?.metrics || []).map((m) => ({
      key: m.key, label: `${m.label} - ${SCOPE_LABEL[m.scope]}`, pill: formatMetric(m), to: safeLink(m.link),
      detail: m.key === "unread_notifications" ? unreadDetail : null,
    })),
    ...tasks.slice(0, 2).map((t, i) => ({ key: `task-${i}`, label: t.label, pill: "Today", to: t.to, hint: t.sub })),
  ];

  const teamMetrics = widgetsByKey.team?.metrics || [];
  const team = teamMetrics.length ? {
    to: "/brand/team",
    tiles: teamMetrics.map((m) => ({ label: TEAM_TILE[m.key] || m.label, value: formatMetric(m), to: safeLink(m.link), hint: `${m.label}, ${SCOPE_LABEL[m.scope]}` })),
  } : null;

  return (
    <DashboardView
      title={`Good day, ${p.name.split(" ")[0]}`}
      branches={p.scope !== "branch" && ORG.branches.length > 0 ? ["All branches", ...ORG.branches] : null}
      branch={branchView} onBranch={setBranchView}
      notice={res.error && <div className="mb-gutter-sm"><ErrorState what="the dashboard" error={res.error} onRetry={res.retry} /></div>}
      allow={allow}
      spotlight={spotlight} moreSpotlights={moreSpotlights}
      widgets={widgets.filter((w) => sees[{ active: "deals", funding: "deals" }[w.key] || w.key])}
      actions={actions}
      deals={sees.deals && { title: "Deals in your view", to: "/brand/deals", items: sc.deals.map(dealRow("brand", showMoney)) }}
      pipeline={pipelineRows.length ? { rows: pipelineRows, to: "/brand/deals" } : null}
      finance={showMoney ? finance(sc.deals, "brand", scopeName) : null}
      pending={{ rows: pendingRows, open: tasks.length }}
      team={team}
    />
  );
}
