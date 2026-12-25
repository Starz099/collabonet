import { useEffect, useState } from "react";
import { useApp } from "../../store.jsx";
import { api } from "../../features/messaging/api.js";
import { auditEntry } from "../../features/workspace/adapters.js";
import { actionOutcome } from "../../features/creator-team/model.js";
import { fmtDate } from "../../lib/data.js";
import { Button, Card, Chip, Empty, PageHeader, Select, Tabs } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

function Feed({ entries, deals }) {
  if (!entries.length) return <Empty title="Nothing yet" text="Actions by you and your managers show here." />;
  return (
    <Card className="divide-y divide-line" data-testid="activity-feed">
      {entries.map((a) => (
        <div key={a.id} className="px-5 py-3.5 text-sm">
          <p>{a.byManager ? <Chip tone="warn">{a.label || a.actor}</Chip> : <b>{a.label || a.actor}</b>} {a.text}{a.detail ? <span className="text-muted">: {a.detail}</span> : null}</p>
          <p className="text-xs text-faint">{new Date(a.t).toLocaleString("en-IN")}{a.dealId ? ` · ${deals.find((d) => d.id === a.dealId)?.title || "deal"}` : ""}</p>
        </div>
      ))}
    </Card>
  );
}

// Where you applied, and what your managers did on your behalf. GET /creators/{id}/activity is scoped by
// the server: a manager without "every manager's actions" receives only their own entries.
export default function Activity() {
  const { state, session, act } = useApp();
  const me = session.creatorId;
  const [tab, setTab] = useState("feed");
  const [who, setWho] = useState("");
  const [filtered, setFiltered] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const managers = state.creatorSettings.managers.filter((m) => m.status !== "invited");
  useEffect(() => {
    if (!who) { setFiltered(null); setError(""); return; }
    let live = true;
    setFiltered(null); setError("");
    api(`/creators/${me}/activity?manager_id=${encodeURIComponent(who)}`)
      .then((r) => live && setFiltered(r.entries.map(auditEntry))).catch((e) => live && setError(e.message || "Could not load activity."));
    return () => { live = false; };
  }, [who, me, state.audit, attempt]);
  const feed = who ? filtered || [] : state.audit;
  const apps = state.applications.filter((a) => a.creatorId === me);
  const mine = session.isManager ? state.confirmations : [];
  const waiting = mine.filter((c) => c.status === "pending");
  const tabs = [{ key: "feed", label: session.isManager ? "Your actions" : "Everything", count: state.audit.length }, { key: "apps", label: "Applications", count: apps.length }];
  if (session.isManager) tabs.splice(1, 0, { key: "queue", label: "Waiting for approval", count: waiting.length });
  return (
    <>
      <PageHeader title="Activity" sub={session.isManager ? "Your actions on the creator's behalf, and what waits for their approval." : "Where you applied, and what each manager did on your behalf."} />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      {tab === "feed" && (
        <div className="space-y-4">
          {!session.isManager && managers.length > 0 && (
            <label className="flex items-center gap-2 text-sm"><span className="text-muted">Show</span>
              <Select aria-label="Filter by manager" className="h-8 w-64" value={who} onChange={(e) => setWho(e.target.value)}>
                <option value="">Everyone</option>
                {managers.map((m) => <option key={m.id} value={m.id}>{m.name}{m.status === "revoked" ? " (revoked)" : ""}</option>)}
              </Select>
            </label>
          )}
          {error ? <Card className="p-5 text-sm text-bad">{error} <Button size="sm" variant="secondary" className="ml-2" onClick={() => { setError(""); setAttempt((n) => n + 1); }}>Retry</Button></Card>
            : who && filtered === null ? <Card className="p-5 text-sm text-muted">Loading…</Card> : <Feed entries={feed} deals={state.deals} />}
        </div>
      )}
      {tab === "queue" && (mine.length === 0 ? <Empty title="Nothing sent for approval" text="With Ask me first on, binding actions you take wait here until the creator approves them." /> : (
        <Card className="divide-y divide-line" data-testid="my-queue">
          {mine.map((c) => (
            <div key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5 text-sm">
              <span className="min-w-0 flex-1">{c.permissionLabel}{c.dealTitle ? ` · ${c.dealTitle}` : ""}<span className="block text-xs text-muted">{actionOutcome(c)} · {fmtDate(c.at)}</span></span>
              <Chip tone={c.status === "approved" ? "ok" : c.status === "pending" ? "warn" : "bad"}>{c.status}</Chip>
              {c.status === "pending" && <Button size="sm" variant="secondary" onClick={() => act("MANAGER_ACTION_CANCEL", { actionId: c.id })}>Withdraw</Button>}
            </div>
          ))}
        </Card>
      ))}
      {tab === "apps" && (apps.length === 0 ? <Empty title="No applications yet" /> : <Card className="divide-y divide-line">{apps.map((a) => <div key={a.id} className="flex items-center gap-3 px-5 py-3.5 text-sm"><span className="flex-1">{state.briefs.find((b) => b.id === a.briefId)?.title || a.briefTitle}<span className="block text-xs text-muted">{new Date(a.at).toLocaleDateString("en-IN")} · sent by {a.by}</span></span><StatusChip status={a.status} /></div>)}</Card>)}
      {!session.isManager && tab === "feed" && state.confirmations.some((c) => c.status === "pending") && <p className="mt-4 text-xs text-muted">Manager actions waiting for you are in Team & Manager, Waiting for you.</p>}
    </>
  );
}
