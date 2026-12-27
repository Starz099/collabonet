import { Link } from "react-router-dom";
import { ArrowRight, CalendarClock, CheckCircle2, CircleDot, Clock3, Handshake, MapPin, Plus, SendHorizontal, Tag, UserRound, Users2 } from "lucide-react";
import { useApp } from "../../store.jsx";
import { ORG, fmtDate, inr, creatorById } from "../../lib/data.js";
import { brandScope, brandTasks } from "../../lib/scope.js";
import { dealTotal, fundingStatus, heldAmount, releasedAmount } from "../../lib/deal.js";
import { brandCan, brandMay, canAny } from "../../lib/perms.js";
import { Avatar, Chip, Tile } from "../../components/ui.jsx";
import PageLayout, { ActionList, AvatarStack, CountPill, Panel, PanelLink, Reveal } from "../../components/PageLayout.jsx";
import { DealChip } from "../../components/bits.jsx";
import { NumberTicker } from "../../components/magicui/number-ticker.jsx";
import DashboardWidgets, { SCOPE_LABEL, SetupChecklist, formatMetric, useDashboardWidgets } from "../../features/company/DashboardWidgets.jsx";
import { safeLink } from "../../features/company/api.js";
import StatTiles from "../../features/company/StatTiles.jsx";
import SetupNext, { useChecklistSteps } from "../../components/SetupNext.jsx";
import { ErrorState, Skeleton } from "../../features/team/common.jsx";

const attendeeName = (r) => r.name || creatorById(r.creatorId)?.name;


const ctaFor = (label = "") =>
  /review/i.test(label) ? "Review" : /approv|sign/i.test(label) ? "Approve" : /fund/i.test(label) ? "Fund" : "Open";

const PIPELINE_ICON = { open_briefs: CircleDot, applicants_waiting: Users2, invites_pending: CalendarClock, live_deals: Handshake, approvals: CheckCircle2 };

const RailRow = ({ icon: Icon, count, children, to }) => {
  const body = (
    <span className="flex items-center gap-gutter-md py-gutter-md">
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-periwinkle-container/60 text-on-periwinkle-container"><Icon size={16} strokeWidth={1.8} /></span>
      <span className="type-body-md text-balance text-on-surface"><span className="font-semibold tabular-nums">{count}</span> {children}</span>
    </span>
  );
  return to ? <Link to={to} className="block hover:bg-surface-container-low">{body}</Link> : body;
};

const PendingRow = ({ label, who, pill, to }) => {
  const body = (
    <span className="flex items-center justify-between gap-gutter-sm py-gutter-md">
      <span className="type-body-md min-w-0 truncate text-on-surface" title={label}>{label}</span>
      <span className="flex shrink-0 items-center gap-gutter-sm">
        <Avatar name={who} size={24} />
        <CountPill>{pill}</CountPill>
      </span>
    </span>
  );
  return <li>{to ? <Link to={to} className="block hover:bg-surface-container-low">{body}</Link> : body}</li>;
};

export default function BrandHome() {
  const { state, session, branchView, setBranchView } = useApp();
  const p = session.person;
  const sc = brandScope(state, session);
  const tasks = brandTasks(state, session);
  const active = sc.deals.filter((d) => d.status === "active").length;
  const funding = sc.deals.filter((d) => d.status === "pending_funding").length;
  const applicants = state.applications.filter((a) => a.status === "applied" && sc.briefs.some((b) => b.id === a.briefId)).length;
  const pending = tasks.filter((t) => t.tone === "warn").length;
  const showMoney = brandCan(p, "viewPayments") !== "n";
  const held = sc.deals.reduce((n, d) => n + (d.status === "active" ? dealTotal(d) : 0), 0);
  const upcoming = sc.events.filter((e) => ["published", "full"].includes(e.status)).sort((a, b) => a.date.localeCompare(b.date));
  const openBriefs = sc.briefs.filter((b) => b.status === "published").length;

  // Server widgets. The pipeline and task ones feed the rail cards; the rest get their own.
  const showWidgets = Boolean(session.orgId && canAny(p, ["org.dashboard.home.view"]));
  const res = useDashboardWidgets(session.orgId, showWidgets);
  const widgets = (showWidgets && res.data?.widgets) || [];
  const currency = res.data?.currency;
  const pipeline = widgets.find((w) => w.key === "pipeline");
  const taskWidget = widgets.find((w) => w.key === "tasks");
  const otherWidgets = widgets.filter((w) => w.key !== "pipeline" && w.key !== "tasks");

  const approvalsRow = { key: "approvals", count: pending, text: "Approvals awaiting a decision", to: "/brand/approvals" };
  const pipelineRows = pipeline
    ? [
      ...pipeline.metrics.map((m) => ({ key: m.key, count: formatMetric(m, currency), text: `${m.label} — ${SCOPE_LABEL[m.scope]}`, to: safeLink(m.link) })),
      ...(pending ? [approvalsRow] : []),
    ]
    : [
      { key: "open_briefs", count: openBriefs, text: "Open briefs — your branches", to: "/brand/briefs" },
      { key: "applicants_waiting", count: applicants, text: "Applicants to review — your branches", to: "/brand/briefs" },
      approvalsRow,
    ];
  const serverTasks = taskWidget?.metrics || [];

  // Real people behind each task, for the overlapping avatars.
  const peopleFor = (t) => {
    const [, , kind, id] = t.to.split("/");
    if (kind === "briefs") return state.applications.filter((a) => a.briefId === id && a.status === "applied").map((a) => creatorById(a.creatorId)?.name).filter(Boolean);
    if (kind === "events") return (sc.events.find((e) => e.id === id)?.attendees || []).filter((r) => r.status === "pending").map(attendeeName).filter(Boolean);
    if (kind === "deals") return [creatorById(sc.deals.find((d) => d.id === id)?.creatorId)?.name].filter(Boolean);
    return [];
  };

  const setupSteps = useChecklistSteps(session.orgId, showWidgets);

  const rail = (
    <>
      <Panel title="Pipeline" action={<PanelLink to={safeLink(pipeline?.link) || "/brand/deals"}>Open</PanelLink>}>
        <div className="divide-y divide-card-border">
          {pipelineRows.map((r) => <RailRow key={r.key} icon={PIPELINE_ICON[r.key] || CircleDot} count={r.count} to={r.to}>{r.text}</RailRow>)}
        </div>
        <Link to="/brand/deals" className="flex items-center justify-between border-t border-card-border pt-gutter-sm text-on-surface hover:opacity-80">
          <span className="type-label-lg">View full pipeline</span><ArrowRight size={17} />
        </Link>
      </Panel>

      <Panel title="My pending actions" className="grow" action={tasks.length ? <CountPill>{tasks.length} open</CountPill> : null}>
        {tasks.length === 0 && serverTasks.length === 0 ? <p className="type-body-md text-on-surface-variant">Nothing is waiting for you.</p> : (
          <ul className="divide-y divide-card-border">
            {serverTasks.map((m) => <PendingRow key={m.key} label={`${m.label} - ${SCOPE_LABEL[m.scope]}`} who={p.name} pill={formatMetric(m, currency)} to={safeLink(m.link)} />)}
            {tasks.slice(0, 4).map((t, i) => <PendingRow key={`${t.label}-${i}`} label={t.label} who={peopleFor(t)[0] || p.name} pill={t.tone === "warn" ? "Pending" : "Today"} />)}
          </ul>
        )}
      </Panel>

      {showWidgets && res.loading && !res.data && <Skeleton rows={2} />}
      {showWidgets && res.error && <ErrorState what="the dashboard" error={res.error} onRetry={res.retry} />}

      {showMoney && (
        <Panel title="Value in active deals">
          <div>
            <p className="type-headline-lg text-on-surface"><NumberTicker value={held} prefix="₹" /></p>
            <p className="type-body-sm mt-1 text-on-surface-variant">
              {canAny(p, ["org.payments.amounts.view"]) ? `Within ${session.branch === "All branches" || !session.branch ? "all branches" : session.branch}.` : "Summary only for your role."}
            </p>
          </div>
        </Panel>
      )}

      {showMoney && !otherWidgets.some((w) => w.key === "money") && (
        <Panel title="Money" action={<PanelLink to="/brand/deals">Open</PanelLink>}>
          <p className="type-body-sm -mt-2 text-on-surface-variant">Protected funds in your view.</p>
          <div className="space-y-gutter-xs">
            {[["Held for creators", sc.deals.reduce((n, d) => n + heldAmount(d), 0)], ["Released so far", sc.deals.reduce((n, d) => n + releasedAmount(d), 0)]].map(([label, v]) => (
              <div key={label} className="flex items-center justify-between rounded-xl bg-surface-container-low px-gutter-md py-gutter-sm">
                <span className="type-body-md text-on-surface">{label}</span>
                <span className="type-title-lg tabular-nums text-on-surface">{inr(v)}</span>
              </div>
            ))}
          </div>
        </Panel>
      )}

      <DashboardWidgets widgets={otherWidgets} currency={currency} />

      {/* Composer shell for the assistant. Disabled until an endpoint exists. */}
      <div className="flex flex-col gap-gutter-md rounded-xl border border-card-border bg-surface-container-lowest p-gutter-md">
        <div className="flex flex-wrap gap-gutter-xs">
          {["What needs approval today?", "Summarize this week"].map((q) => (
            <span key={q} className="type-label-sm rounded-full border border-card-border bg-surface-container-low px-2.5 py-1 text-on-surface">{q}</span>
          ))}
        </div>
        <div className="flex items-center gap-gutter-sm">
          <input
            disabled
            placeholder="Ask Collabonet anything about your briefs…"
            title="The assistant is not connected yet."
            className="type-body-md min-w-0 flex-1 rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-2 text-on-surface outline-none placeholder:text-on-surface-variant"
          />
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent-lime text-on-accent-lime opacity-60">
            <SendHorizontal size={17} />
          </span>
        </div>
      </div>
    </>
  );

  const moreEvents = upcoming.length > 1;
  const ev = upcoming[0];
  const evMode = ev?.mode === "walkin" ? "Walk-in" : "Invite-only";
  const evWaiting = ev && brandMay(p, "handleApplications") && (ev.attendees || []).some((r) => r.status === "pending");
  const nextCard = ev ? {
    kicker: `Up next - ${fmtDate(ev.date)}`, chip: evMode, title: ev.title, sub: `${ev.branch} - ${evMode}`,
    actions: [...(evWaiting ? [{ label: "Approve walk-in", to: `/brand/events/${ev.id}` }] : []), { label: "View event", to: `/brand/events/${ev.id}`, primary: true }],
  } : null;

  return (
    <PageLayout
      title={`Good day, ${p.name.split(" ")[0]}`}
      rail={rail}
      stretch
      footer={
        <>
          <p>{`${p.roleLabel || p.role}${p.scope === "branch" ? `, ${p.branch} branch` : `, ${session.branch === "All branches" ? "all branches" : session.branch}`}. This view shows only what your permissions allow.`}</p>
          <p>{ORG.name} · Live data from the API, scoped to your role.</p>
        </>
      }
    >
      {p.scope !== "branch" && ORG.branches.length > 0 && (
        <div role="group" aria-label="Branch view" className="flex flex-wrap gap-gutter-xs">
          {["All branches", ...ORG.branches].map((b) => (
            <button key={b} type="button" aria-pressed={branchView === b} onClick={() => setBranchView(b)}
              className={"type-label-md rounded-full border px-3 py-1 transition-colors " + (branchView === b ? "border-light-primary bg-light-primary text-light-on-primary" : "border-card-border bg-surface-container-lowest text-on-surface hover:bg-surface-container-low")}>{b}</button>
          ))}
        </div>
      )}


      <SetupNext steps={setupSteps} next={nextCard} />

      <StatTiles orgId={session.orgId} fallback={{ active, funding, applicants, approvals: pending }} />

      <Reveal delay={0.1}>
        <Panel title="Needs your action" action={<CountPill>{tasks.length} items</CountPill>}>
          {tasks.length === 0 ? <p className="type-body-md text-on-surface-variant">Nothing needs your action.</p> : (
            <ActionList tasks={tasks.slice(0, 6)} ctaFor={ctaFor} peopleFor={peopleFor} />
          )}
        </Panel>
      </Reveal>

      <Reveal delay={0.15} grow={!moreEvents}>
        <Panel title="Deals in your view" action={<PanelLink to="/brand/deals">All deals</PanelLink>}>
          {sc.deals.length === 0 ? <p className="type-body-md text-on-surface-variant">No deals in this view.</p> : (
            <ul className="divide-y divide-card-border border-t border-card-border">
              {sc.deals.map((d) => {
                const creator = creatorById(d.creatorId).name;
                return (
                  <li key={d.id}>
                    <Link to={`/brand/deals/${d.id}`} className="flex flex-wrap items-center justify-between gap-gutter-md py-gutter-md hover:bg-surface-container-low">
                      <span className="min-w-0 flex-1 basis-48">
                        <span className="type-title-md block truncate text-on-surface">{d.title}</span>
                        <span className="type-body-sm block text-on-surface-variant">{creator} · {d.branch} · owner {d.ownerName}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-gutter-sm">
                        {showMoney && <span className="type-body-sm tabular-nums text-on-surface-variant">{inr(dealTotal(d))}</span>}
                        <span className="type-body-sm text-on-surface-variant">{fundingStatus(d).replace("_", " ")}</span>
                        <DealChip status={d.status} />
                        <Avatar name={creator} size={28} />
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>
      </Reveal>

      {moreEvents && (
        <Reveal delay={0.2} grow>
          <Panel title="Upcoming events" action={<PanelLink to="/brand/events">All events</PanelLink>}>
            <ul className="divide-y divide-card-border border-t border-card-border">
              {upcoming.slice(1, 5).map((e) => (
                <li key={e.id}>
                  <Link to={`/brand/events/${e.id}`} className="flex items-center justify-between gap-gutter-md py-gutter-md hover:bg-surface-container-low">
                    <span className="min-w-0">
                      <span className="type-title-md block text-on-surface">{e.title}</span>
                      <span className="type-body-sm block text-on-surface-variant">{e.branch} · {e.mode === "walkin" ? "Walk-in" : "Invite-only"}</span>
                    </span>
                    <span className="type-body-sm shrink-0 text-on-surface-variant">{fmtDate(e.date)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Panel>
        </Reveal>
      )}
    </PageLayout>
  );
}
