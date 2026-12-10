import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useApp } from "../../store.jsx";
import { TODAY } from "../../lib/data.js";
import { brandScope } from "../../lib/scope.js";
import { canSeeDeal } from "../../lib/perms.js";
import { Button, Card, Chip, PageHeader } from "../../components/ui.jsx";
import { cn } from "../../lib/cn.js";

const KIND = { event: ["Event", "accent"], deliverable: ["Due", "warn"], brief: ["Brief deadline", "info"], invite: ["Invite expires", "muted"] };

// One unified calendar. Deliverable due dates switch on only when a deal is Active.
export default function Calendar() {
  const { state, session } = useApp();
  const isBrand = session.persona === "brand";
  const base = isBrand ? "/brand" : "/creator";
  const [cursor, setCursor] = useState(() => new Date(TODAY + "T00:00:00"));
  const items = useMemo(() => {
    const out = [];
    if (isBrand) {
      const sc = brandScope(state, session);
      sc.events.filter((e) => !["draft", "cancelled"].includes(e.status)).forEach((e) => out.push({ date: e.date, label: e.title, kind: "event", to: `${base}/events/${e.id}` }));
      sc.briefs.filter((b) => b.status === "open").forEach((b) => out.push({ date: b.deadline, label: b.title, kind: "brief", to: `${base}/briefs/${b.id}` }));
    } else {
      state.events.forEach((e) => { if (e.attendees.some((a) => a.creatorId === session.creatorId && a.status === "confirmed")) out.push({ date: e.date, label: e.title, kind: "event", to: `${base}/invites` }); });
      state.invites.filter((i) => i.creatorId === session.creatorId && i.status === "invited").forEach((i) => out.push({ date: i.expires, label: `Reply to ${i.kind} ${i.refId}`, kind: "invite", to: `${base}/invites` }));
    }
    state.deals.filter((d) => canSeeDeal(session, d) && d.status === "active" && (!isBrand || brandScope(state, session).deals.includes(d))).forEach((d) =>
      d.deliverables.filter((x) => !["approved", "rejected"].includes(x.status)).forEach((x) => out.push({ date: x.due, label: `${x.title}, ${d.title}`, kind: "deliverable", to: `${base}/deals/${d.id}` })));
    return out;
  }, [state, session, isBrand, base]);

  const y = cursor.getFullYear(), m = cursor.getMonth();
  const first = new Date(y, m, 1);
  const lead = (first.getDay() + 6) % 7;
  const days = new Date(y, m + 1, 0).getDate();
  const cells = [...Array(lead).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
  const iso = (d) => `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
  const month = items.filter((i) => i.date.startsWith(iso(1).slice(0, 7))).sort((a, b) => a.date.localeCompare(b.date));
  return (
    <>
      <PageHeader title="Calendar" sub="Events, brief deadlines and deliverable due dates in one place. Due dates appear once a deal is Active." actions={<div className="flex items-center gap-1"><Button size="sm" variant="secondary" onClick={() => setCursor(new Date(y, m - 1, 1))}><ChevronLeft size={14} /></Button><span className="w-32 text-center text-sm font-medium">{cursor.toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</span><Button size="sm" variant="secondary" onClick={() => setCursor(new Date(y, m + 1, 1))}><ChevronRight size={14} /></Button></div>} />
      <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Card className="overflow-hidden">
          <div className="grid grid-cols-7 border-b border-line bg-bg text-center text-xs text-muted">{["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="py-2">{d}</div>)}</div>
          <div className="grid grid-cols-7">
            {cells.map((d, i) => {
              const list = d ? items.filter((x) => x.date === iso(d)) : [];
              return (
                <div key={i} className={cn("min-h-20 border-b border-r border-line p-1.5 text-xs", !d && "bg-bg", d && iso(d) === TODAY && "bg-accent-soft")}>
                  {d && <span className={cn("mb-1 block", iso(d) === TODAY ? "font-semibold text-accent" : "text-muted")}>{d}</span>}
                  {list.slice(0, 2).map((x, k) => <Link key={k} to={x.to} className={cn("mb-0.5 block truncate rounded px-1 py-0.5 text-[11px]", x.kind === "event" ? "bg-accent-soft text-accent" : x.kind === "deliverable" ? "bg-amber-50 text-warn" : "bg-soft text-muted")}>{x.label}</Link>)}
                  {list.length > 2 && <span className="text-[11px] text-faint">+{list.length - 2} more</span>}
                </div>
              );
            })}
          </div>
        </Card>
        <Card>
          <div className="border-b border-line px-5 py-3.5 text-sm font-semibold">This month</div>
          {month.length === 0 ? <p className="p-5 text-sm text-muted">Nothing scheduled.</p> : (
            <ul className="divide-y divide-line">
              {month.map((x, i) => <li key={i}><Link to={x.to} className="flex items-center gap-3 px-5 py-3 text-sm hover:bg-soft"><span className="w-12 text-xs text-muted">{new Date(x.date + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</span><span className="min-w-0 flex-1 truncate">{x.label}</span><Chip tone={KIND[x.kind][1]}>{KIND[x.kind][0]}</Chip></Link></li>)}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
