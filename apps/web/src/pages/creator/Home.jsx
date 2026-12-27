import { Link } from "react-router-dom";
import { ClipboardList, Mail, Send, Wallet } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById, fmtDate, inr, TODAY } from "../../lib/data.js";
import { creatorTasks } from "../../lib/scope.js";
import { creatorCan } from "../../lib/perms.js";
import { dealTotal, heldAmount, releasedAmount } from "../../lib/deal.js";
import { Empty } from "../../components/ui.jsx";
import MetricTiles from "../../components/MetricTiles.jsx";
import { api } from "../../features/messaging/api.js";
import PageLayout, { ActionList, CountPill, Panel, PanelLink, Reveal } from "../../components/PageLayout.jsx";
import { DealChip, StatusChip } from "../../components/bits.jsx";
import { NumberTicker } from "../../components/magicui/number-ticker.jsx";
import SetupNext from "../../components/SetupNext.jsx";
import { LockedItems } from "../../features/creator-team/ManagerView.jsx";

const ctaFor = (label = "") => (/review/i.test(label) ? "Review" : "Open");

export default function CreatorHome() {
  const { state, session } = useApp();
  const me = session.creatorId;
  const cr = creatorById(me);
  const tasks = creatorTasks(state, session);
  const deals = state.deals.filter((d) => d.creatorId === me);
  const invites = state.invites.filter((i) => i.creatorId === me && i.status === "invited").length;
  const apps = state.applications.filter((a) => a.creatorId === me);
  const due = deals.filter((d) => d.status === "active").flatMap((d) => d.deliverables).filter((x) => !["approved", "rejected", "submitted", "under_review"].includes(x.status)).length;
  const seeAmounts = creatorCan(state, session, "payAmounts") === "y";
  const seeStatus = creatorCan(state, session, "payStatus") === "y";
  const received = deals.reduce((n, d) => n + releasedAmount(d), 0);
  const inEscrow = deals.reduce((n, d) => n + heldAmount(d), 0);

  // Setup steps come from what the creator has actually done; "Up next" is their nearest joined event, else the oldest open invite.
  const steps = [
    { key: "profile", label: "Complete your profile", hint: "Bio, genres, platforms and rates.", done: Boolean(cr.bio && cr.genres?.length && cr.platforms?.length), to: "/creator/profile" },
    { key: "apply", label: "Apply to your first brief", hint: "Browse open briefs in Find Work.", done: apps.length > 0 || deals.length > 0, to: "/creator/find-work" },
    { key: "deal", label: "Land your first deal", hint: "An accepted application becomes a deal.", done: deals.length > 0, to: "/creator/invites" },
  ];
  const myEvents = state.events
    .filter((e) => e.date && e.date >= TODAY && (e.attendees || []).some((a) => a.creatorId === me && !["rejected", "declined", "withdrawn"].includes(a.status)))
    .sort((a, b) => a.date.localeCompare(b.date));
  const openInvite = state.invites.find((i) => i.creatorId === me && i.status === "invited");
  const ev = myEvents[0];
  const next = ev
    ? { kicker: `Up next - ${fmtDate(ev.date)}`, chip: ev.mode === "walkin" ? "Walk-in" : "Invite-only", title: ev.title, sub: [ev.venue, ev.branch].filter(Boolean).join(" - "), actions: [{ label: "View details", to: "/creator/invites", primary: true }, { label: "Calendar", to: "/creator/calendar" }] }
    : openInvite
      ? { kicker: "Needs your answer", chip: openInvite.kind === "event" ? "Event" : "Brief", title: openInvite.title, sub: `From ${openInvite.orgName}`, actions: [{ label: "Answer invite", to: "/creator/invites", primary: true }] }
      : null;

  // Invites and applications read their count and list from the creator API; the other two link to their page.
  const rows = (path, key, pick, map) => () => api(`/creators/${me}/${path}`).then((r) => (r[key] || []).filter(pick).map(map));
  const tiles = [
    {
      key: "invites", icon: Mail, label: "Invites to answer", value: invites, sub: "from brands", waiting: true, countFromLoad: true,
      to: "/creator/invites", all: "/creator/invites", empty: "No invites are waiting for an answer.",
      load: rows("invitations", "invitations", (i) => i.status === "invited",
        (i) => ({ id: i.id, title: i.campaign_title || "Invite", meta: [i.organization_name, i.target], note: i.message, chip: "Invited", to: "/creator/invites" })),
    },
    {
      key: "applications", icon: Send, label: "Applications sent", value: apps.length, sub: `${apps.filter((a) => a.status === "accepted").length} accepted`, countFromLoad: true,
      to: "/creator/invites", all: "/creator/invites", empty: "You have not applied to anything yet.",
      load: rows("applications", "applications", () => true,
        (a) => ({ id: a.id, title: a.brief_title, meta: [a.organization_name], chip: (a.status || "").replaceAll("_", " "), to: "/creator/invites" })),
    },
    { key: "due", icon: ClipboardList, label: "Deliverables due", value: due, sub: "not yet submitted", waiting: true, to: "/creator/deals" },
    {
      key: "payments", icon: Wallet, label: "Payments", sub: seeAmounts ? `${inr(inEscrow)} held` : "Amounts hidden", to: "/creator/earnings",
      value: seeAmounts ? <NumberTicker value={received} prefix="₹" /> : <span className="type-title-lg text-on-surface-variant">{seeStatus ? "Status only" : "Locked"}</span>,
    },
  ];

  const rail = (
    <>
      <Reveal delay={0.15} grow>
        <Panel title="Applications" action={<PanelLink to="/creator/invites">All</PanelLink>}>
          {apps.length === 0 ? <p className="type-body-md text-on-surface-variant">No applications yet. Find open briefs in Find Work.</p> : (
            <ul className="divide-y divide-card-border border-t border-card-border">
              {apps.slice(0, 4).map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-gutter-sm py-gutter-md">
                  <span className="type-body-md min-w-0 text-on-surface">{state.briefs.find((b) => b.id === a.briefId)?.title || a.briefTitle}</span>
                  <StatusChip status={a.status} />
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </Reveal>
      {session.isManager && <Reveal delay={0.25}><LockedItems /></Reveal>}
    </>
  );

  return (
    <PageLayout
      title={session.isManager ? `Working for ${cr.name}` : `Good day, ${cr.name.split(" ")[0]}`}
      rail={rail}
      stretch
      footer={<><p>Invites, application statuses, deliverables due and payments.</p><p>Today is {TODAY}.</p></>}
    >
      <SetupNext steps={steps} next={next} />

      <MetricTiles tiles={tiles} scope={me} home="/creator" />

      <Reveal delay={0.1}>
        <Panel title="Needs your action" action={tasks.length ? <CountPill>{tasks.length} item{tasks.length > 1 ? "s" : ""}</CountPill> : null}>
          {tasks.length === 0 ? <Empty title="Nothing waiting. You are caught up." /> : <ActionList tasks={tasks.slice(0, 8)} ctaFor={ctaFor} dots />}
        </Panel>
      </Reveal>

      <Reveal delay={0.2} grow>
        <Panel title="Your deals" action={<PanelLink to="/creator/deals">All deals</PanelLink>}>
          {deals.length === 0 ? <p className="type-body-md text-on-surface-variant">No deals yet.</p> : (
            <ul className="divide-y divide-card-border border-t border-card-border">
              {deals.map((d) => (
                <li key={d.id}>
                  <Link to={`/creator/deals/${d.id}`} className="flex flex-wrap items-center justify-between gap-gutter-md py-gutter-md hover:bg-surface-container-low">
                    <span className="type-title-md min-w-0 flex-1 basis-48 truncate text-on-surface">{d.title}</span>
                    <span className="flex shrink-0 items-center gap-gutter-sm">
                      {creatorCan(state, session, "contract") === "y" && <span className="type-body-sm tabular-nums text-on-surface-variant">{inr(dealTotal(d))}</span>}
                      <DealChip status={d.status} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </Reveal>
    </PageLayout>
  );
}
