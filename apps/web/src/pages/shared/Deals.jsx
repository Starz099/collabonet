import { useState } from "react";
import { Link } from "react-router-dom";
import { Lock } from "lucide-react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { brandScope } from "../../lib/scope.js";
import { brandCan, canSeeDeal, creatorCan } from "../../lib/perms.js";
import { dealTotal, nextAction, STAGES, stageOf } from "../../lib/deal.js";
import { inr } from "../../lib/data.js";
import { Card, Empty, PageHeader, Tabs } from "../../components/ui.jsx";
import { DealChip } from "../../components/bits.jsx";

export default function Deals() {
  const { state, session } = useApp();
  const [tab, setTab] = useState("all");
  const isBrand = session.persona === "brand";
  const base = isBrand ? "/brand" : "/creator";
  const all = isBrand ? brandScope(state, session).deals : state.deals.filter((d) => canSeeDeal(session, d));
  const groups = { all: all, live: all.filter((d) => ["draft", "negotiating", "signing", "pending_funding"].includes(d.status)), active: all.filter((d) => ["active", "disputed"].includes(d.status)), done: all.filter((d) => ["completed", "closed"].includes(d.status)) };
  const list = groups[tab];
  const showAmount = isBrand ? brandCan(session.person, "viewPayments") !== "n" : creatorCan(state, session, "contract") === "y";
  return (
    <>
      <PageHeader title="Deals" sub="One workspace per contract. Chat, contract, deliverables, payments, activity and reviews all live in the deal." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "all", label: "All", count: groups.all.length }, { key: "live", label: "Contract and funding", count: groups.live.length }, { key: "active", label: "In execution", count: groups.active.length }, { key: "done", label: "Completed", count: groups.done.length }]} />
      {list.length === 0 ? <Empty title="No deals here" text={isBrand ? "Accept an application or an invite, then open the deal room from the thread." : "Deals start when a brand accepts your application, or you accept an invite."} /> : (
        <Card className="divide-y divide-line">
          {list.map((d) => {
            const cr = creatorById(d.creatorId);
            const na = nextAction(d);
            return (
              <Link key={d.id} to={`${base}/deals/${d.id}`} className="grid items-center gap-3 px-5 py-4 transition-colors hover:bg-soft md:grid-cols-[1.4fr_1fr_6rem_8rem]">
                <div className="min-w-0"><p className="truncate text-sm font-medium">{d.title}</p><p className="truncate text-xs text-muted">{d.number || d.id} · {isBrand ? `${cr.name} · ${d.branch} · owner ${d.ownerName}` : `${d.orgName}, ${d.branch} · contact ${d.ownerName}`}</p></div>
                <p className="truncate text-xs text-muted">Stage {stageOf(d) + 1}/6 · {STAGES[stageOf(d)]}. {na.text}</p>
                <p className="text-sm text-muted">{showAmount ? inr(dealTotal(d)) : <span className="flex items-center gap-1 text-xs"><Lock size={11} />Hidden</span>}</p>
                <div className="md:text-right"><DealChip status={d.status} /></div>
              </Link>
            );
          })}
        </Card>
      )}
    </>
  );
}
