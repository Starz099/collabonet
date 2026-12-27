import { useState } from "react";
import { api } from "../messaging/api.js";
import { stepUp } from "../account/step-up.js";
import { canAny } from "../../lib/perms.js";
import { Button, Card, Chip, Empty, Field, Input, Modal, Select } from "../../components/ui.jsx";
import { ErrorState, FormError, NoAccess, Skeleton, useResource } from "./common.jsx";

const FILTERS = [["queued", "Waiting"], ["assigned", "Assigned"], ["dismissed", "Dismissed"], ["all", "All"]];
const TONE = { queued: "warn", assigned: "ok", dismissed: "muted" };

// Work left by people who were offboarded or lost access (flow v3, 14.5): pick a new owner or dismiss.
export default function Reassignments({ session, members, onChanged }) {
  const orgId = session.orgId;
  const [status, setStatus] = useState("queued");
  const [assigning, setAssigning] = useState(null);
  const [dismissing, setDismissing] = useState(null);
  const allowed = canAny(session, ["org.team.reassignment.decide"]);
  const res = useResource(() => (allowed ? api(`/organizations/${orgId}/reassignments?status=${status}`) : Promise.resolve({ reassignments: [] })), [orgId, status, allowed]);
  const done = async () => { await res.retry(); await onChanged(); };
  if (!allowed) return <NoAccess text="Your role cannot reassign work." />;
  const list = res.data?.reassignments || [];
  return (
    <>
      <div className="mb-gutter-lg inline-flex max-w-full flex-wrap gap-1 rounded-full border border-card-border bg-surface-container-low p-1">
        {FILTERS.map(([key, label]) => <Button key={key} size="sm" variant={status === key ? "primary" : "ghost"} aria-pressed={status === key} onClick={() => setStatus(key)}>{label}</Button>)}
      </div>
      {res.loading && !res.data ? <Skeleton rows={3} /> : res.error ? <ErrorState what="the reassignment queue" error={res.error} onRetry={res.retry} /> : !list.length ? (
        <Empty title={status === "queued" ? "Nothing waiting" : "Nothing here"} text={status === "queued" ? "When someone is offboarded without a backup, their creator relationships and live deals wait here for a new owner." : "Try another filter."} />
      ) : (
        <Card className="divide-y divide-card-border overflow-hidden">
          {list.map((item) => (
            <div key={item.id} className="flex flex-wrap items-center gap-gutter-md px-gutter-xl py-gutter-lg">
              <div className="min-w-0 flex-1">
                <p className="type-title-md">{item.subject_type === "deal" ? item.deal_title || "Deal" : `Relationship with ${item.creator_name || "a creator"}`}</p>
                <p className="type-body-sm text-on-surface-variant">From {item.from_name}{item.branch ? ` · ${item.branch}` : ""}{item.creator_name && item.subject_type === "deal" ? ` · ${item.creator_name}` : ""}{item.deal_status ? ` · ${item.deal_status}` : ""}{item.claim_state ? ` · ${item.claim_state}` : ""} · {item.reason} · {new Date(item.created_at).toLocaleDateString()}</p>
                {item.assigned_to_name && <p className="type-body-sm text-on-surface-variant">Assigned to {item.assigned_to_name}</p>}
              </div>
              <Chip tone={TONE[item.status] || "info"}>{item.status}</Chip>
              {item.status === "queued" && <>
                <Button size="sm" onClick={() => setAssigning(item)}>Assign</Button>
                <Button size="sm" variant="ghost" onClick={() => setDismissing(item)}>Dismiss</Button>
              </>}
            </div>
          ))}
        </Card>
      )}
      {assigning && <AssignModal orgId={orgId} item={assigning} members={members.filter((m) => m.status === "active" && m.name !== assigning.from_name)} onClose={() => setAssigning(null)} onDone={done} />}
      {dismissing && <DismissModal orgId={orgId} item={dismissing} onClose={() => setDismissing(null)} onDone={done} />}
    </>
  );
}

function AssignModal({ orgId, item, members, onClose, onDone }) {
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true); setError(null);
    try {
      const step = await stepUp("owner_change", "creator", item.creator_id);
      await api(`/organizations/${orgId}/reassignments/${item.id}/assign`, "POST", { to_member_id: to, step_up_event_id: step, reason: reason.trim() || null });
      await onDone();
      onClose();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title="Pick a new owner"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy || !to} onClick={go}>{busy ? "Assigning…" : "Verify and assign"}</Button></>}>
      <div className="grid gap-3">
        <p className="type-body-md text-on-surface-variant">{item.subject_type === "deal" ? `${item.deal_title || "This deal"} with ${item.creator_name || "the creator"}` : `The relationship with ${item.creator_name || "this creator"}`} moves to the person you choose. The creator sees the new name.</p>
        <Field label="New owner"><Select value={to} onChange={(e) => setTo(e.target.value)}>
          <option value="">Choose a person…</option>
          {members.map((m) => <option key={m.id} value={m.id}>{m.name}{m.homeBranch ? ` · ${m.homeBranch}` : ""}</option>)}
        </Select></Field>
        <Field label="Reason (optional)"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function DismissModal({ orgId, item, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true); setError(null);
    try {
      await api(`/organizations/${orgId}/reassignments/${item.id}/dismiss`, "POST", { reason: reason.trim() || null });
      await onDone();
      onClose();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title="Dismiss this item?"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" disabled={busy} onClick={go}>{busy ? "Dismissing…" : "Dismiss"}</Button></>}>
      <div className="grid gap-3">
        <p className="type-body-md text-on-surface-variant">Use this when the relationship or deal no longer needs an owner. It stays in the history.</p>
        <Field label="Reason (optional)"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}
