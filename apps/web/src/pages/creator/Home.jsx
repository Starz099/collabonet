import { ClipboardList, FileText, Handshake, Mail, Send, Tag, Users2 } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById, TODAY } from "../../lib/data.js";
import { creatorTasks } from "../../lib/scope.js";
import { creatorCan } from "../../lib/perms.js";
import { dealTotal, heldAmount } from "../../lib/deal.js";
import DashboardView from "../../components/dashboard/DashboardView.jsx";
import { api } from "../../features/messaging/api.js";
import { notifications, safeLink } from "../../features/company/api.js";
import { useResource } from "../../features/team/common.jsx";
import { LockedItems } from "../../features/creator-team/ManagerView.jsx";
import { dayLabel, dealRow, finance, plural, routeAllowed, segments, short, sum, timeOf, weekBars } from "../../features/dashboard/model.js";

const ctaFor = (label = "") => (/review/i.test(label) ? "Review" : /sign/i.test(label) ? "Sign" : /request|invite/i.test(label) ? "Answer" : "Open");
const SUBMITTED = ["approved", "rejected", "submitted", "under_review"];

export default function CreatorHome() {
  const { state, session } = useApp();
  const me = session.creatorId;
  const cr = creatorById(me);
  const base = `/creators/${me}`;
  const tasks = creatorTasks(state, session);
  const deals = state.deals.filter((d) => d.creatorId === me);
  const invites = state.invites.filter((i) => i.creatorId === me && i.status === "invited");
  const apps = state.applications.filter((a) => a.creatorId === me);
  const active = deals.filter((d) => d.status === "active");
  const due = active.flatMap((d) => d.deliverables.filter((x) => !SUBMITTED.includes(x.status)).map((x) => ({ ...x, deal: d })));
  const seeAmounts = creatorCan(state, session, "payAmounts") === "y";
  const seeTerms = creatorCan(state, session, "contract") === "y";
  const allow = routeAllowed(session);
  const sees = { active: allow("/creator/deals"), due: allow("/creator/deals"), invites: allow("/creator/invites"), applications: allow("/creator/invites") };
  // Refetched whenever the workspace reloads.
  const unread = useResource(() => notifications.count(base).then((r) => r.unread_count).catch(() => 0), [base, state.deals]);

  const list = (path, key, pick, map) => () => api(`${base}/${path}`).then((r) => (r[key] || []).filter(pick).map(map));
  const inviteDetail = {
    title: "Invites to answer", to: "/creator/invites", empty: "No invites are waiting for an answer.",
    load: list("invitations?limit=100", "invitations", (i) => i.status === "invited",
      (i) => ({ id: i.id, title: i.campaign_title || "Invite", meta: [i.organization_name, i.target], note: i.message, chip: "invited", to: "/creator/invites" })),
  };
  const appDetail = {
    title: "Applications sent", to: "/creator/invites", empty: "You have not applied to anything yet.",
    load: list("applications", "applications", () => true,
      (a) => ({ id: a.id, title: a.brief_title, meta: [a.organization_name], chip: a.status, to: "/creator/invites" })),
  };
  const dueDetail = {
    title: "Deliverables due", to: "/creator/deals", empty: "Nothing is due.",
    load: () => due.map((x) => ({ id: x.id, title: x.title, meta: [x.deal.title, x.due ? `Due ${dayLabel(x.due)}` : "No due date"], chip: x.status, to: `/creator/deals/${x.deal.id}` })),
  };
  const activeDetail = {
    title: "Active deals", to: "/creator/deals", empty: "No active deals.",
    load: () => active.map((d) => ({ id: d.id, title: d.title, meta: [d.orgName, seeTerms ? short(dealTotal(d)) : null], chip: d.status, to: `/creator/deals/${d.id}` })),
  };

  const byStatus = segments(apps, (a) => a.status, (a) => String(a.status).replaceAll("_", " "), "Applications by status");
  const byBrand = segments(invites, (i) => i.orgName, (i) => i.orgName || "A brand", "Invites by brand");
  const byDeal = segments(due, (x) => x.deal.id, (x) => x.deal.title, "Deliverables by deal");
  const nextDue = due.filter((x) => x.due).sort((a, b) => a.due.localeCompare(b.due))[0];

  const widgets = [
    {
      key: "active", label: "Active deals", icon: Tag, value: active.length, hint: "Show active deals",
      badge: seeTerms ? { text: short(sum(active, dealTotal)) } : null, caption: `${plural(active.length, "deal")} running`,
      viz: weekBars(deals, seeTerms), detail: activeDetail,
    },
    {
      key: "invites", label: "Invites to answer", icon: Mail, value: invites.length, hint: "Show open invites",
      badge: invites.length ? { tone: "hero", text: "Waiting" } : null, caption: byBrand.items[0]?.info || "No open invites",
      viz: { ...byBrand, left: plural(byBrand.items.length, "brand"), right: invites.length ? "Hover bar" : "" }, detail: inviteDetail,
    },
    {
      key: "applications", label: "Applications sent", icon: Send, value: apps.length, hint: "Show your applications",
      badge: { text: `${apps.filter((a) => a.status === "accepted").length} accepted` }, caption: byStatus.items[0]?.info || "No applications yet",
      viz: { ...byStatus, left: plural(byStatus.items.length, "status", "statuses"), right: apps.length ? "Hover bar" : "" }, detail: appDetail,
    },
    {
      key: "due", label: "Deliverables due", icon: ClipboardList, value: due.length, hint: "Show deliverables due",
      badge: due.length ? { tone: "hero", text: "Due" } : null, caption: byDeal.items[0]?.info || "Nothing due",
      viz: { ...byDeal, left: plural(byDeal.items.length, "deal"), right: nextDue ? `Next ${dayLabel(nextDue.due)}` : "" }, detail: dueDetail,
    },
  ];

  // Up next: the nearest event the creator joined, else the oldest open invite.
  const joined = (e) => (e.attendees || []).some((a) => a.creatorId === me && !["rejected", "declined", "withdrawn", "cancelled"].includes(a.status));
  const upcoming = state.events.filter((e) => e.date && e.date >= TODAY && joined(e)).sort((a, b) => a.date.localeCompare(b.date));
  const ev = upcoming[0];
  const moreSpotlights = upcoming.slice(1).map((e) => ({
    kicker: "Coming up", chips: [e.mode === "walkin" ? "Walk-in" : "Invite-only", e.branch], title: e.title, description: e.description,
    place: [e.venue, e.mode === "walkin" ? "Walk-in" : "Invite-only"].filter(Boolean).join(" \u00B7 "), time: timeOf(e.startsAt),
    tracker: e.capacity ? { date: dayLabel(e.date), used: e.confirmedCount, total: e.capacity, to: "/creator/calendar", hint: `${e.confirmedCount} of ${e.capacity} spots confirmed` } : null,
    moreLabel: dayLabel(e.date), peopleDetail: inviteDetail,
    action: { label: "View event", to: "/creator/invites" },
  }));
  const invite = invites[0];
  const mode = ev?.mode === "walkin" ? "Walk-in" : "Invite-only";
  const spotlight = ev
    ? {
      kicker: "Up next", chips: [mode, ev.branch], title: ev.title, description: ev.description,
      place: [ev.venue, mode].filter(Boolean).join(" · "), time: timeOf(ev.startsAt),
      tracker: ev.capacity ? { date: dayLabel(ev.date), used: ev.confirmedCount, total: ev.capacity, to: "/creator/calendar", hint: `${ev.confirmedCount} of ${ev.capacity} spots confirmed` } : null,
      moreLabel: dayLabel(ev.date), peopleDetail: inviteDetail,
      action: { label: "View event", to: "/creator/invites" },
    }
    : invite
      ? {
        kicker: "Needs your answer", chips: [invite.kind === "event" ? "Event" : "Brief", invite.branch], title: invite.title || "New invite",
        description: invite.message || `From ${invite.orgName}`, place: invite.orgName,
        moreLabel: plural(invites.length, "open invite"), peopleDetail: inviteDetail,
        action: { label: "Answer invite", to: "/creator/invites" },
      }
      : {
        kicker: "Up next", chips: ["Find Work"], title: "Find your next brief", description: "Browse open briefs and walk-in events that fit your profile.",
        action: { label: "Find work", to: "/creator/find-work" },
      };

  const actions = {
    to: "/creator/deals",
    items: tasks.map((t) => ({ label: t.label, sub: t.sub, to: t.to, cta: ctaFor(t.label), hint: `${t.label}: ${t.sub}` })),
  };

  const count = (...statuses) => deals.filter((d) => statuses.includes(d.status)).length;
  const pipelineRows = [
    { key: "invites", icon: Mail, count: invites.length, text: "Invites to answer", to: "/creator/invites" },
    { key: "apps", icon: Send, count: apps.filter((a) => a.status === "applied").length, text: "Applications awaiting a reply", to: "/creator/invites" },
    { key: "talks", icon: Users2, count: count("draft", "negotiating"), text: "Deals being negotiated", to: "/creator/deals" },
    { key: "signing", icon: FileText, count: count("signing", "pending_funding"), text: "Deals signing or awaiting funds", to: "/creator/deals" },
    { key: "live", icon: Handshake, count: active.length, text: "Deals in progress", to: "/creator/deals" },
  ];

  const unreadDetail = {
    title: "Unread notifications", empty: "You are all caught up.",
    load: () => notifications.list(base, { unread: true }).then((r) => r.notifications.map((n) => ({ id: n.id, title: n.title, meta: [n.body], to: safeLink(n.link) }))),
  };
  const pending = {
    open: tasks.length,
    rows: [
      { key: "unread", label: "Unread notifications", pill: unread.data ?? "…", detail: unreadDetail },
      { key: "due", label: "Deliverables to submit", pill: due.length, detail: dueDetail },
      { key: "funding", label: "Deals holding funds for you", pill: deals.filter((d) => heldAmount(d) > 0).length, to: "/creator/earnings" },
      ...tasks.slice(0, 1).map((t) => ({ key: "next", label: t.label, pill: "Today", to: t.to, hint: t.sub })),
    ],
  };

  const managers = state.creatorSettings.managers || [];
  const confirmations = state.confirmations.filter((c) => c.status === "pending");
  const teamTo = session.isManager ? null : "/creator/team";
  const people = (status) => managers.filter((m) => m.status === status);
  const managerDetail = (title, status) => ({ title, empty: "Nobody here.", load: () => people(status).map((m) => ({ id: m.id, title: m.name, meta: [m.role], chip: m.status })) });
  const team = {
    title: "Your team", to: teamTo,
    tiles: [
      { label: "Active", value: people("active").length, to: teamTo, detail: managerDetail("Active managers", "active"), hint: "Active managers" },
      { label: "Invited", value: people("invited").length, to: teamTo, detail: managerDetail("Invited managers", "invited"), hint: "Invited, not joined yet" },
      { label: "To confirm", value: confirmations.length, to: session.isManager ? null : "/creator/team?tab=confirm", hint: "Manager actions waiting for a decision", detail: { title: "Waiting for confirmation", empty: "Nothing is waiting.", load: () => confirmations.map((c) => ({ id: c.id, title: c.label, meta: [c.by], chip: c.status })) } },
    ],
  };

  return (
    <DashboardView
      title={session.isManager ? `Working for ${cr.name}` : `Good day, ${cr.name.split(" ")[0]}`}
      allow={allow}
      spotlight={spotlight} moreSpotlights={moreSpotlights}
      widgets={widgets.filter((w) => sees[w.key])}
      actions={actions}
      deals={sees.active && { title: "Your deals", to: "/creator/deals", items: deals.map(dealRow("creator", seeTerms)), empty: "No deals yet." }}
      pipeline={{ rows: pipelineRows.filter((r) => allow(r.to)), to: "/creator/deals" }}
      finance={finance(deals, "creator", "Your deals", { showAmounts: seeAmounts })}
      pending={pending}
      team={team}
      extra={session.isManager ? <LockedItems /> : null}
    />
  );
}
