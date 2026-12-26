import { useState } from "react";
import { Button, Field, Modal, Select, Textarea } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { agencyApi } from "./api.js";
import { stafferLine } from "./model.js";
import { ActionError, ErrorView, Loading, useAction } from "./StateViews.jsx";

// "Request" on a creator card: who on your team the creator would work with, a message, and an optional suggested role.
export default function RequestDialog({ orgId, creator, onClose, onSent }) {
  const staffers = useResource(() => agencyApi.staffers(orgId), [orgId]);
  const roles = useResource(() => agencyApi.suggestedRoles(orgId), [orgId]);
  const [staffer, setStaffer] = useState("");
  const [role, setRole] = useState("");
  const [message, setMessage] = useState("");
  const action = useAction();
  const list = staffers.data?.staffers || [];
  const chosen = staffer || list[0]?.id || "";
  const send = async () => {
    const ok = await action.run(() => agencyApi.sendRequest(orgId, { creator_id: creator.id, staffer_member_id: chosen, message: message.trim() || null, suggested_role_key: role || null }));
    if (ok) { onSent?.(); onClose(); }
  };
  const loading = (staffers.loading && !staffers.data) || (roles.loading && !roles.data);
  const error = staffers.error || roles.error;
  return (
    <Modal open onClose={onClose} title={`Request ${creator.display_name}`}
      footer={<><Button className="min-h-10" variant="secondary" onClick={onClose}>Cancel</Button><Button className="min-h-10" disabled={action.busy || !chosen || loading} onClick={send}>{action.busy ? "Sending…" : "Send request"}</Button></>}>
      {loading ? <Loading rows={2} /> : error ? <ErrorView what="the request form" error={error} onRetry={() => { staffers.retry(); roles.retry(); }} />
        : !list.length ? <p className="text-sm text-muted">No one on your team can be proposed as a creator's manager yet. Ask your administrator to allow a team member first.</p>
          : (
            <div className="space-y-3">
              <Field label="Who will work with the creator">
                <Select className="h-10" value={chosen} onChange={(e) => setStaffer(e.target.value)}>{list.map((s) => <option key={s.id} value={s.id}>{stafferLine(s)}</option>)}</Select>
              </Field>
              <Field label="Suggested role (optional)" hint="The creator can still change it. They decide what access your staffer gets.">
                <Select className="h-10" value={role} onChange={(e) => setRole(e.target.value)}>
                  <option value="">No suggestion</option>
                  {(roles.data?.templates || []).map((t) => <option key={t.key} value={t.key}>{t.name}{t.description ? `: ${t.description}` : ""}</option>)}
                </Select>
              </Field>
              <Field label="Message"><Textarea value={message} maxLength={500} onChange={(e) => setMessage(e.target.value)} placeholder="Why you would like to represent them" /></Field>
              <ActionError error={action.error} />
            </div>
          )}
    </Modal>
  );
}
