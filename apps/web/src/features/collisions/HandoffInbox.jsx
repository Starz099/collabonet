import { useState } from "react";
import { useApp } from "../../store.jsx";
import { api } from "../messaging/api.js";
import { fmtDate } from "../../lib/data.js";
import { Button, Card, CardHead, Chip, Input } from "../../components/ui.jsx";
import { ErrorState, FormError, useResource } from "../team/common.jsx";

const ASKS = { ask_owner: "has a question about", handoff: "asks you to hand over", delegation: "asks for delegation on" };

// The relationship owner (or, after escalation, a decider) approves or refuses here.
export default function HandoffInbox() {
  const { session, reload } = useApp();
  const orgId = session.orgId;
  const res = useResource(() => api(`/organizations/${orgId}/handoff-requests`), [orgId]);
  const [notes, setNotes] = useState({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(null);

  if (res.error) return <ErrorState what="handoff requests" error={res.error} onRetry={res.retry} />;
  const incoming = res.data?.incoming || [];
  const outgoing = res.data?.outgoing || [];
  if (!incoming.length && !outgoing.length) return null;

  const decide = async (r, decision) => {
    setBusy(r.id);
    setError(null);
    try {
      const note = notes[r.id]?.trim();
      await api(`/organizations/${orgId}/outreach/${r.creator_id}/handoff-requests/${r.id}/decision`, "POST", { decision, ...(note ? { note } : {}) });
      await Promise.all([res.retry(), reload()]);
    } catch (e) {
      setError(e);
    }
    setBusy("");
  };

  return (
    <Card className="mb-4">
      <CardHead title="Handoff requests" sub="Only you see requests that wait for your answer." />
      <div className="divide-y divide-line">
        {incoming.map((r) => (
          <div key={r.id} className="space-y-2 px-5 py-3 text-sm">
            <p>
              <b>{r.requester_name}</b> {ASKS[r.kind]} <b>{r.creator_name}</b>{r.campaign_title ? ` for ${r.campaign_title}` : ""}
              {r.status === "escalated" && <Chip tone="warn" className="ml-2">Escalated, owner was {r.owner_name}</Chip>}
            </p>
            {r.reason && <p className="text-muted">{r.reason}</p>}
            <div className="flex flex-wrap items-center gap-2">
              <Input aria-label={`Note to ${r.requester_name}`} placeholder="Note (optional)" className="h-8 w-64 text-[13px]" value={notes[r.id] || ""} onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })} />
              <Button size="sm" disabled={busy === r.id} onClick={() => decide(r, "approved")}>Approve</Button>
              <Button size="sm" variant="secondary" disabled={busy === r.id} onClick={() => decide(r, "rejected")}>Refuse</Button>
            </div>
          </div>
        ))}
        {outgoing.map((r) => (
          <div key={r.id} className="flex flex-wrap items-center gap-2 px-5 py-2.5 text-sm text-muted">
            <span>Your request{r.status === "pending" || r.status === "escalated" ? ` to ${r.owner_name}` : ""} about {r.creator_name}, {fmtDate(r.created_at.slice(0, 10))}</span>
            <Chip tone={r.status === "approved" ? "ok" : r.status === "rejected" ? "muted" : "warn"} className="ml-auto">{r.status === "rejected" ? "refused" : r.status}</Chip>
          </div>
        ))}
        {error && <div className="px-5 py-2"><FormError error={error} /></div>}
      </div>
    </Card>
  );
}
