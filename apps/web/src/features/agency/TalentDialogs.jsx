import { useState } from "react";
import { Button, Field, Modal, Select, Textarea } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { agencyApi } from "./api.js";
import { stafferLine } from "./model.js";
import { ActionError, ErrorView, Loading, useAction } from "./StateViews.jsx";

// Propose a different staffer. The current one stays until the creator accepts.
export function SwapDialog({ orgId, row, onClose, onDone }) {
  const staffers = useResource(() => agencyApi.staffers(orgId), [orgId]);
  const [pick, setPick] = useState("");
  const [message, setMessage] = useState("");
  const action = useAction();
  const list = (staffers.data?.staffers || []).filter((s) => s.id !== row.staffer_member_id);
  const chosen = pick || list[0]?.id || "";
  const send = async () => { if (await action.run(() => agencyApi.proposeSwap(row.id, { staffer_member_id: chosen, message: message.trim() || null }))) { onDone(); onClose(); } };
  return (
    <Modal open onClose={onClose} title={`Swap the staffer for ${row.creator_name}`}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy || !chosen} onClick={send}>{action.busy ? "Sending…" : "Propose swap"}</Button></>}>
      {staffers.loading && !staffers.data ? <Loading rows={2} /> : staffers.error ? <ErrorView what="your team" error={staffers.error} onRetry={staffers.retry} />
        : !list.length ? <p className="text-sm text-muted">No other team member can be proposed right now.</p> : (
          <div className="space-y-3">
            <Field label="New staffer"><Select className="h-10" value={chosen} onChange={(e) => setPick(e.target.value)}>{list.map((s) => <option key={s.id} value={s.id}>{stafferLine(s)}</option>)}</Select></Field>
            <Field label="Message to the creator (optional)"><Textarea value={message} maxLength={500} onChange={(e) => setMessage(e.target.value)} /></Field>
            <ActionError error={action.error} />
          </div>
        )}
    </Modal>
  );
}

// Ending asks for a fresh verification (step-up, purpose role_change). Live deals and chat history stay with the creator.
export function EndDialog({ orgId, row, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const action = useAction();
  const end = async () => { if (await action.run(() => agencyApi.endAsAgency(orgId, row.id, reason.trim()))) { onDone(); onClose(); } };
  return (
    <Modal open onClose={onClose} title={`End representation of ${row.creator_name}?`}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" variant="danger" disabled={action.busy} onClick={end}>{action.busy ? "Verifying…" : "Verify and end"}</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">Your staffer's access to this creator ends. Running deals and chat history stay with the creator. You will be asked to verify this change.</p>
        <Field label="Reason (optional)"><Textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} /></Field>
        <ActionError error={action.error} />
      </div>
    </Modal>
  );
}
