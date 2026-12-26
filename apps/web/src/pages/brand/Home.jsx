import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Clock3, MapPin, SendHorizontal, Tag, Target, UserRound, Users2 } from "lucide-react";
import { cn } from "../../lib/cn.js";
import { useApp } from "../../store.jsx";
import { ORG, fmtDate, inr, creatorById } from "../../lib/data.js";
import { brandScope, brandTasks } from "../../lib/scope.js";
import { dealTotal, fundingStatus } from "../../lib/deal.js";
import { brandCan, canAny, ORG as PERMS } from "../../lib/perms.js";
import { Avatar, Card, CardHead, Chip, Tile } from "../../components/ui.jsx";
import PageLayout from "../../components/PageLayout.jsx";
import { DealChip } from "../../components/bits.jsx";
import { NumberTicker } from "../../components/magicui/number-ticker.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import DashboardWidgets from "../../features/company/DashboardWidgets.jsx";

// Overlapping avatars, as on the hero and action rows.
const AvatarStack = ({ names = [], max = 5 }) => (
  <div className="flex -space-x-2">
    {names.slice(0, max).map((n, i) => (
      <Avatar key={`${n}-${i}`} name={n} size={28} className="ring-2 ring-white" />
    ))}
  </div>
);

// "Up next": the nearest published event, given the lavender hero treatment.
function UpNext({ event }) {
  if (!event) return null;
  const names = (event.attendees || []).map((r) => r.name || creatorById(r.creatorId)?.name).filter(Boolean);
  return (
    <Card className="border-transparent bg-hero p-5 text-hero-ink">
      <div className="flex items-start justify-between gap-3">
        <Chip tone="hero">Up next · {fmtDate(event.date)}</Chip>
        <Chip tone="hero">{event.mode === "walkin" ? "Walk-in" : "Invite-only"}</Chip>
      </div>
      <h2 className="mt-3 text-[26px] font-semibold tracking-tight">{event.title}</h2>
      <p className="mt-1 flex items-center gap-1.5 text-sm opacity-80">
        <MapPin size={14} />{event.branch} · {event.mode === "walkin" ? "Walk-in" : "Invite-only"}
      </p>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <AvatarStack names={names} />
        <Link to={`/brand/events/${event.id}`} className="press inline-flex h-9 items-center rounded-lg border border-white bg-white/80 px-4 text-sm font-medium text-hero-ink hover:bg-white">
          View event
        </Link>
      </div>
    </Card>
  );
}

const ctaFor = (label = "") =>
  /review/i.test(label) ? "Review" : /approv|sign/i.test(label) ? "Approve" : /fund/i.test(label) ? "Fund" : "Open";

// One row of the "Needs your action" list. The first row carries the lime fill.
function ActionRow({ task, lead }) {
  return (
    <Link
      to={task.to}
      className={cn(
        "flex items-center gap-3 rounded-xl px-4 py-3 transition-colors",
        lead ? "bg-highlight text-highlight-ink hover:bg-highlight-strong" : "hover:bg-soft",
      )}
    >
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13.5px] font-medium">{task.label}</span>
        {task.sub && <span className={cn("block truncate text-xs", lead ? "opacity-70" : "text-muted")}>{task.sub}</span>}
      </span>
      <span className={cn(
        "press shrink-0 rounded-lg border px-3 py-1.5 text-[13px] font-medium",
        lead ? "border-highlight-ink/20 bg-white/80 text-highlight-ink" : "border-line bg-white text-ink",
      )}>
        {ctaFor(task.label)}
      </span>
    </Link>
  );
}

const RailRow = ({ icon: Icon, count, children, to }) => {
  const body = (
    <span className="flex items-center gap-3 px-5 py-3">
      <span className="grid size-7 shrink-0 place-items-center rounded-full bg-soft text-ink"><Icon size={14} strokeWidth={1.8} /></span>
      <span className="text-[13.5px]"><span className="font-semibold">{count}</span> {children}</span>
    </span>
  );
  return to ? <Link to={to} className="block hover:bg-soft">{body}</Link> : body;
};

export default function BrandHome() {
  const { state, session } = useApp();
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

  const rail = (
    <>
      <Card>
        <CardHead title="Pipeline" sub="Briefs, invites and deals in your view" action={<span className="text-xs text-muted">Open</span>} />
        <div className="divide-y divide-line">
          <RailRow icon={Target} count={openBriefs} to="/brand/briefs">Open briefs — your branches</RailRow>
          <RailRow icon={Users2} count={applicants} to="/brand/briefs">Applicants to review — your branches</RailRow>
          <RailRow icon={CheckCircle2} count={pending} to="/brand/approvals">Approvals awaiting a decision</RailRow>
        </div>
        <Link to="/brand/deals" className="flex items-center justify-between border-t border-line px-5 py-3 text-[13px] hover:bg-soft">
          View full pipeline<ArrowRight size={15} />
        </Link>
      </Card>

      <Card>
        <CardHead title="My pending actions" sub="Things waiting for you." action={tasks.length ? <Chip tone="highlight">{tasks.length} open</Chip> : null} />
        {tasks.length === 0 ? <p className="px-5 py-6 text-sm text-muted">Nothing is waiting for you.</p> : (
          <ul className="divide-y divide-line">
            {tasks.slice(0, 4).map((t, i) => (
              <li key={`${t.label}-${i}`} className="flex items-center gap-3 px-5 py-3">
                <span className="min-w-0 flex-1 truncate text-[13px]">{t.label}</span>
                <Avatar name={p.name} size={22} />
                <span className="shrink-0 text-xs text-muted">{t.tone === "warn" ? "Pending" : "Today"}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {showMoney && (
        <Card className="p-5">
          <p className="text-xs text-muted">Value in active deals</p>
          <p className="mt-1 text-2xl font-semibold"><NumberTicker value={held} prefix="₹" /></p>
          <p className="mt-1 text-xs text-muted">
            {canAny(p, ["org.payments.amounts.view"]) ? `Within ${session.branch === "All branches" || !session.branch ? "all branches" : session.branch}.` : "Summary only for your role."}
          </p>
        </Card>
      )}

      {/* Composer shell for the assistant. Disabled until an endpoint exists. */}
      <Card className="p-3">
        <div className="mb-2 flex flex-wrap gap-1.5">
          <span className="rounded-full border border-line px-2.5 py-1 text-xs text-muted">What needs approval today?</span>
          <span className="rounded-full border border-line px-2.5 py-1 text-xs text-muted">Summarize this week</span>
        </div>
        <div className="flex items-center gap-2">
          <input
            disabled
            placeholder="Ask Collabonet anything about your briefs…"
            title="The assistant is not connected yet."
            className="h-9 min-w-0 flex-1 rounded-lg border border-line bg-soft px-3 text-sm outline-none placeholder:text-faint"
          />
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-highlight text-highlight-ink opacity-50">
            <SendHorizontal size={16} />
          </span>
        </div>
      </Card>
    </>
  );

  return (
    <PageLayout
      title={`Good day, ${p.name.split(" ")[0]}`}
      sub={`${p.roleLabel || p.role}${p.scope === "branch" ? `, ${p.branch} branch` : `, ${session.branch === "All branches" ? "all branches" : session.branch}`}. This view shows only what your permissions allow.`}
      actions={canAny(p, [PERMS.briefDraft, PERMS.briefEdit]) ? <Link to="/brand/briefs" className="press inline-flex h-9 items-center rounded-lg border border-ink bg-ink px-4 text-sm font-medium text-white hover:bg-black/85">New Brief</Link> : null}
      rail={rail}
    >
      {session.orgId && canAny(p, ["org.dashboard.home.view"]) && <DashboardWidgets orgId={session.orgId} />}

      <BlurFade><UpNext event={upcoming[0]} /></BlurFade>

      <div className="grid gap-4 sm:grid-cols-2 @min-[900px]:grid-cols-4">
        {[
          { icon: Tag, value: active, label: "Active deals", sub: "in execution" },
          { icon: Clock3, value: funding, label: "Waiting for funding", sub: "signed, no hold yet" },
          { icon: UserRound, value: applicants, label: "Applicants to review", sub: "across open briefs", badge: applicants || null, live: applicants > 0 },
          { icon: CheckCircle2, value: pending, label: "Approvals waiting", sub: "need a decision", badge: pending || null, live: pending > 0 },
        ].map((t, i) => (
          <BlurFade key={t.label} delay={i * 0.05}>
            <Tile icon={t.icon} badge={t.badge ?? "—"} live={t.live} value={<NumberTicker value={t.value} />} label={t.label} sub={t.sub} />
          </BlurFade>
        ))}
      </div>

      <BlurFade delay={0.1}>
        <Card>
          <CardHead title="Needs your action" action={<span className="text-xs text-muted">{tasks.length} items</span>} />
          {tasks.length === 0 ? <p className="px-5 py-6 text-sm text-muted">Nothing needs your action.</p> : (
            <div className="space-y-1 p-2">
              {tasks.slice(0, 6).map((t, i) => <ActionRow key={`${t.label}-${i}`} task={t} lead={i === 0} />)}
            </div>
          )}
        </Card>
      </BlurFade>

      <BlurFade delay={0.15}>
        <Card>
          <CardHead title="Deals in your view" action={<Link to="/brand/deals" className="draw text-xs text-muted">All deals</Link>} />
          {sc.deals.length === 0 ? <p className="p-5 text-sm text-muted">No deals in this view.</p> : (
            <ul className="divide-y divide-line">
              {sc.deals.map((d) => (
                <li key={d.id}>
                  <Link to={`/brand/deals/${d.id}`} className="flex items-center gap-4 px-5 py-3 text-sm hover:bg-soft">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{d.title}</span>
                      <span className="text-xs text-muted">{creatorById(d.creatorId).name} · {d.branch} · owner {d.ownerName}</span>
                    </span>
                    {showMoney && <span className="hidden text-muted sm:block">{inr(dealTotal(d))}</span>}
                    <span className="hidden text-xs text-muted md:block">{fundingStatus(d).replace("_", " ")}</span>
                    <DealChip status={d.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </BlurFade>

      {upcoming.length > 1 && (
        <BlurFade delay={0.2}>
          <Card>
            <CardHead title="Upcoming events" action={<Link to="/brand/events" className="draw text-xs text-muted">All events</Link>} />
            <ul className="divide-y divide-line">
              {upcoming.slice(1, 5).map((e) => (
                <li key={e.id}>
                  <Link to={`/brand/events/${e.id}`} className="flex items-center justify-between px-5 py-3 text-sm hover:bg-soft">
                    <span>
                      <span className="block font-medium">{e.title}</span>
                      <span className="text-xs text-muted">{e.branch} · {e.mode === "walkin" ? "Walk-in" : "Invite-only"}</span>
                    </span>
                    <span className="text-xs text-muted">{fmtDate(e.date)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </BlurFade>
      )}

      <p className="text-xs text-faint">{ORG.name} · Live data from the API, scoped to your role.</p>
    </PageLayout>
  );
}
