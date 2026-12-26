import { useState } from "react";
import { Button, Field, Modal, Select, Textarea } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { brandsApi } from "./campaigns-api.js";
import { stafferLine } from "./model.js";
import { ActionError, ErrorView, Loading, useAction } from "./StateViews.jsx";

export function ApproachDialog({ orgId, brand, cooldownDays, onClose, onSent }) {
  const [message, setMessage] = useState("");
  const action = useAction();
  const send = async () => {
    if (!message.trim()) return action.run(async () => { throw Object.assign(new Error("Write a short message to the brand."), { status: 422 }); });
    const ok = await action.run(() => brandsApi.approach(orgId, { brand_org_id: brand.id, message: message.trim() }));
    if (ok) { onSent(); onClose(); }
  };
  return (
    <Modal open onClose={onClose} title={`Approach ${brand.name}`}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy} onClick={send}>{action.busy ? "Sending…" : "Send approach"}</Button></>}>
      <div className="space-y-3">
        <Field label="Message" hint={cooldownDays ? `If the brand declines, you can approach again after ${cooldownDays} days.` : undefined}>
          <Textarea value={message} maxLength={500} onChange={(e) => setMessage(e.target.value)} placeholder="Who you are and what you can do for them" />
        </Field>
        <ActionError error={action.error} />
      </div>
    </Modal>
  );
}

// Change who leads the relationship with a brand. The API answers with the colleague's name if pitches already go through them.
export function LeadDialog({ orgId, link, brandName, onClose, onDone }) {
  const staffers = useResource(() => brandsApi.staffers(orgId), [orgId]);
  const [member, setMember] = useState("");
  const action = useAction();
  const list = staffers.data?.staffers || [];
  const chosen = member || link.agency_lead_member_id || list[0]?.id || "";
  const save = async () => { if (await action.run(() => brandsApi.changeLead(orgId, link.id, chosen))) { onDone(); onClose(); } };
  return (
    <Modal open onClose={onClose} title={`Lead for ${brandName}`}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy || !chosen} onClick={save}>{action.busy ? "Saving…" : "Change lead"}</Button></>}>
      {staffers.loading && !staffers.data ? <Loading rows={2} /> : staffers.error ? <ErrorView what="your team" error={staffers.error} onRetry={staffers.retry} />
        : !list.length ? <p className="text-sm text-muted">No one on your team can hold brand relationships yet.</p>
          : (
            <div className="space-y-3">
              <p className="text-sm text-muted">Pitches to this brand go through the account lead.</p>
              <Field label="Account lead"><Select className="h-10" value={chosen} onChange={(e) => setMember(e.target.value)}>{list.map((s) => <option key={s.id} value={s.id}>{stafferLine(s)}</option>)}</Select></Field>
              <ActionError error={action.error} />
            </div>
          )}
    </Modal>
  );
}
