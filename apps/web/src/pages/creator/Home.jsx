import { Link } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { creatorById, inr, TODAY } from "../../lib/data.js";
import { creatorTasks } from "../../lib/scope.js";
import { creatorCan } from "../../lib/perms.js";
import { dealTotal, heldAmount, releasedAmount } from "../../lib/deal.js";
import { Card, CardHead, PageHeader, Stat } from "../../components/ui.jsx";
import { DealChip, StatusChip, TaskList } from "../../components/bits.jsx";
import { NumberTicker } from "../../components/magicui/number-ticker.jsx";
import { BlurFade } from "../../components/magicui/blur-fade.jsx";
import { LockedItems } from "../../features/creator-team/ManagerView.jsx";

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
  return (
    <>
      <PageHeader title={session.isManager ? `Working for ${cr.name}` : `Good day, ${cr.name.split(" ")[0]}`} sub="Invites, application statuses, deliverables due and payments." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[["Invites to answer", invites, "from brands"], ["Applications sent", apps.length, `${apps.filter((a) => a.status === "accepted").length} accepted`], ["Deliverables due", due, "not yet submitted"]].map(([l, n, s], i) => <BlurFade key={l} delay={i * 0.05}><Stat label={l} sub={s}><NumberTicker value={n} /></Stat></BlurFade>)}
        <BlurFade delay={0.15}><Stat label="Payments" sub={seeAmounts ? `${inr(inEscrow)} held` : "Amounts hidden"}>{seeAmounts ? <NumberTicker value={received} prefix="₹" /> : <span className="text-base text-muted">{seeStatus ? "Status only" : "Locked"}</span>}</Stat></BlurFade>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <BlurFade delay={0.1}><TaskList tasks={tasks} /></BlurFade>
        <BlurFade delay={0.15}>
          <Card>
            <CardHead title="Applications" action={<Link to="/creator/invites" className="draw text-xs text-muted">All</Link>} />
            {apps.length === 0 ? <p className="p-5 text-sm text-muted">No applications yet. Find open briefs in Find Work.</p> : <ul className="divide-y divide-line">{apps.slice(0, 4).map((a) => <li key={a.id} className="flex items-center justify-between px-5 py-3 text-sm"><span>{state.briefs.find((b) => b.id === a.briefId)?.title || a.briefTitle}</span><StatusChip status={a.status} /></li>)}</ul>}
          </Card>
        </BlurFade>
      </div>
      <BlurFade delay={0.2}>
        <Card className="mt-6">
          <CardHead title="Your deals" action={<Link to="/creator/deals" className="draw text-xs text-muted">All deals</Link>} />
          {deals.length === 0 ? <p className="p-5 text-sm text-muted">No deals yet.</p> : <ul className="divide-y divide-line">{deals.map((d) => <li key={d.id}><Link to={`/creator/deals/${d.id}`} className="flex items-center gap-4 px-5 py-3 text-sm hover:bg-soft"><span className="min-w-0 flex-1 truncate font-medium">{d.title}</span>{creatorCan(state, session, "contract") === "y" && <span className="text-muted">{inr(dealTotal(d))}</span>}<DealChip status={d.status} /></Link></li>)}</ul>}
        </Card>
      </BlurFade>
      {session.isManager && <BlurFade delay={0.25}><div className="mt-6"><LockedItems /></div></BlurFade>}
      <p className="mt-6 text-xs text-faint">Today is {TODAY}.</p>
    </>
  );
}
