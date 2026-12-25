import { useState } from "react";
import { useApp } from "../../store.jsx";
import { creatorById } from "../../lib/data.js";
import { Card, Chip, Empty, PageHeader, Tabs } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

// Where you applied, and what your manager and everyone else did on your behalf.
export default function Activity() {
  const { state, session } = useApp();
  const me = session.creatorId;
  const [tab, setTab] = useState("feed");
  // GET /creators/{id}/activity is already scoped: a manager receives only their own actions.
  const feed = state.audit;
  const apps = state.applications.filter((a) => a.creatorId === me);
  const managerFeed = feed.filter((a) => a.byManager);
  return (
    <>
      <PageHeader title="Activity" sub={session.isManager ? "Your own actions on the creator's behalf." : "Where you applied, and what your manager and everyone else is doing."} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "feed", label: "Everything", count: feed.length }, { key: "mgr", label: "Manager actions", count: managerFeed.length }, { key: "apps", label: "Applications", count: apps.length }]} />
      {tab === "apps" ? (apps.length === 0 ? <Empty title="No applications yet" /> : <Card className="divide-y divide-line">{apps.map((a) => <div key={a.id} className="flex items-center gap-3 px-5 py-3.5 text-sm"><span className="flex-1">{state.briefs.find((b) => b.id === a.briefId)?.title || a.briefTitle}<span className="block text-xs text-muted">{new Date(a.at).toLocaleDateString("en-IN")} · sent by {a.by}</span></span><StatusChip status={a.status} /></div>)}</Card>) : (
        (tab === "feed" ? feed : managerFeed).length === 0 ? <Empty title="Nothing yet" /> : (
          <Card className="divide-y divide-line">
            {(tab === "feed" ? feed : managerFeed).map((a) => (
              <div key={a.id} className="px-5 py-3.5 text-sm">
                <p><b>{a.actor}</b> {a.byManager ? <Chip tone="warn">by Manager, on behalf of {creatorById(me).name}</Chip> : <span className="text-muted">({a.role})</span>} {a.text}</p>
                <p className="text-xs text-faint">{new Date(a.t).toLocaleString("en-IN")}{a.dealId ? ` · ${state.deals.find((d) => d.id === a.dealId)?.title || "deal"}` : ""}</p>
              </div>
            ))}
          </Card>
        )
      )}
    </>
  );
}
