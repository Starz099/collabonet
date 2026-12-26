import { Link } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { ORG, fmtDate, inr, creatorById } from "../../lib/data.js";
import { brandScope, brandTasks } from "../../lib/scope.js";
import { dealTotal, fundingStatus } from "../../lib/deal.js";
import { brandCan, canAny } from "../../lib/perms.js";
import { Card, CardHead, PageHeader, Stat } from "../../components/ui.jsx";
import { DealChip, TaskList } from "../../components/bits.jsx";
import { NumberTicker } from "../../components/magicui/number-ticker.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import DashboardWidgets from "../../features/company/DashboardWidgets.jsx";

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

  return (
    <>
      <PageHeader title={`Good day, ${p.name.split(" ")[0]}`} sub={`${p.roleLabel || p.role}${p.scope === "branch" ? `, ${p.branch} branch` : `, ${session.branch === "All branches" ? "all branches" : session.branch}`}. This view shows only what your permissions allow.`} />
      {session.orgId && canAny(p, ["org.dashboard.home.view"]) && <DashboardWidgets orgId={session.orgId} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[["Active deals", active, "in execution"], ["Waiting for funding", funding, "signed, no hold yet"], ["Applicants to review", applicants, "across open briefs"], ["Approvals waiting", pending, "need a decision"]].map(([l, n, sub], i) => (
          <BlurFade key={l} delay={i * 0.05}><Stat label={l} sub={sub}><NumberTicker value={n} /></Stat></BlurFade>
        ))}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <BlurFade delay={0.1}><TaskList tasks={tasks} /></BlurFade>
        <div className="space-y-6">
          <BlurFade delay={0.15}>
            <Card>
              <CardHead title="Upcoming events" />
              {upcoming.length === 0 ? <p className="p-5 text-sm text-muted">No published events.</p> : (
                <ul className="divide-y divide-line">
                  {upcoming.slice(0, 4).map((e) => (
                    <li key={e.id}><Link to={`/brand/events/${e.id}`} className="flex items-center justify-between px-5 py-3 text-sm hover:bg-soft"><span><span className="block font-medium">{e.title}</span><span className="text-xs text-muted">{e.branch} · {e.mode === "walkin" ? "Walk-in" : "Invite-only"}</span></span><span className="text-xs text-muted">{fmtDate(e.date)}</span></Link></li>
                  ))}
                </ul>
              )}
            </Card>
          </BlurFade>
          {showMoney && (
            <BlurFade delay={0.2}>
              <Card className="p-5"><p className="text-xs text-muted">Value in active deals</p><p className="mt-1 text-2xl font-semibold"><NumberTicker value={held} prefix="₹" /></p><p className="mt-1 text-xs text-muted">{canAny(p, ["org.payments.amounts.view"]) ? `Within ${session.branch === "All branches" || !session.branch ? "all branches" : session.branch}.` : "Summary only for your role."}</p></Card>
            </BlurFade>
          )}
        </div>
      </div>
      <BlurFade delay={0.25}>
        <Card className="mt-6">
          <CardHead title="Deals in your view" action={<Link to="/brand/deals" className="draw text-xs text-muted">All deals</Link>} />
          {sc.deals.length === 0 ? <p className="p-5 text-sm text-muted">No deals in this view.</p> : (
            <ul className="divide-y divide-line">
              {sc.deals.map((d) => (
                <li key={d.id}><Link to={`/brand/deals/${d.id}`} className="flex items-center gap-4 px-5 py-3 text-sm hover:bg-soft">
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{d.title}</span><span className="text-xs text-muted">{creatorById(d.creatorId).name} · {d.branch} · owner {d.ownerName}</span></span>
                  {showMoney && <span className="hidden text-muted sm:block">{inr(dealTotal(d))}</span>}
                  <span className="hidden text-xs text-muted md:block">{fundingStatus(d).replace("_", " ")}</span>
                  <DealChip status={d.status} />
                </Link></li>
              ))}
            </ul>
          )}
        </Card>
      </BlurFade>
      <p className="mt-6 text-xs text-faint">{ORG.name} · Live data from the API, scoped to your role.</p>
    </>
  );
}
