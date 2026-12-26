import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { owner } from "./api.js";
import { stepUp } from "../account/step-up.js";
import { Button, Card, CardHead, Field, Input, Select } from "../../components/ui.jsx";
import { ErrorState, FormError, Skeleton, useResource } from "../team/common.jsx";

// Owner-only: hand the company to someone else, or close it. Both ask for the company name and a fresh verification.
export default function OwnerPanel({ orgId, onChanged }) {
  const res = useResource(() => owner.panel(orgId), [orgId]);
  const navigate = useNavigate();
  const [transfer, setTransfer] = useState({ member: "", role: "", name: "" });
  const [close, setClose] = useState({ name: "", reason: "" });
  const [state, setState] = useState({ busy: null, error: null, done: null });
  const panel = res.data;

  if (res.loading && !panel) return <Skeleton rows={2} />;
  if (res.error) return <ErrorState what="ownership" error={res.error} onRetry={res.retry} />;

  const run = (key, work, done) => async () => {
    setState({ busy: key, error: null, done: null });
    try {
      await work();
      setState({ busy: null, error: null, done });
    } catch (error) {
      setState({ busy: null, error, done: null });
    }
  };
  const doTransfer = run("transfer", async () => {
    const proof = await stepUp("owner_change", "organization", orgId);
    await owner.transfer(orgId, { new_owner_member_id: transfer.member, confirm_name: transfer.name,
      ...(transfer.role ? { previous_owner_role_id: transfer.role } : {}), step_up_event_id: proof });
    await onChanged?.();
    navigate("/workspace");
  }, "Ownership transferred.");
  const doClose = run("close", async () => {
    const proof = await stepUp("owner_change", "organization", orgId);
    await owner.close(orgId, { confirm_name: close.name, reason: close.reason || undefined, step_up_event_id: proof });
    await onChanged?.();
    navigate("/workspace");
  }, "Company closed.");
  const blockers = panel.blockers.filter((b) => b.count > 0);

  return (
    <div className="space-y-6">
      <Card>
        <CardHead title="Transfer ownership" sub="The new owner gets every permission. You stay in the company with the role you choose, or none." />
        <div className="grid gap-4 p-5 sm:grid-cols-2">
          <Field label="New owner">
            <Select value={transfer.member} onChange={(e) => setTransfer({ ...transfer, member: e.target.value })}>
              <option value="">Choose a person</option>
              {panel.candidates.map((c) => <option key={c.member_id} value={c.member_id}>{c.name}{c.job_title ? `, ${c.job_title}` : ""}</option>)}
            </Select>
          </Field>
          <Field label="Your role afterwards" hint="Optional.">
            <Select value={transfer.role} onChange={(e) => setTransfer({ ...transfer, role: e.target.value })}>
              <option value="">No role</option>
              {panel.roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select>
          </Field>
          <Field label={`Type "${panel.company_name}" to confirm`} className="sm:col-span-2"><Input value={transfer.name} onChange={(e) => setTransfer({ ...transfer, name: e.target.value })} /></Field>
        </div>
        <div className="border-t border-line px-5 py-3">
          <Button disabled={!transfer.member || !transfer.name || state.busy} onClick={doTransfer}>{state.busy === "transfer" ? "Transferring…" : "Transfer ownership"}</Button>
        </div>
      </Card>

      <Card>
        <CardHead title="Close the company" sub="Closing ends everyone's access. Records and the audit log are kept." />
        <div className="space-y-4 p-5">
          {blockers.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm">
              <p className="font-medium text-warn">Finish these first</p>
              <ul className="mt-1 list-disc pl-5 text-muted">{blockers.map((b) => <li key={b.key}>{b.label}: {b.count}</li>)}</ul>
            </div>
          )}
          <Field label="Reason" hint="Optional."><Input value={close.reason} maxLength={200} onChange={(e) => setClose({ ...close, reason: e.target.value })} /></Field>
          <Field label={`Type "${panel.company_name}" to confirm`}><Input value={close.name} onChange={(e) => setClose({ ...close, name: e.target.value })} /></Field>
        </div>
        <div className="border-t border-line px-5 py-3">
          <Button variant="danger" disabled={!close.name || blockers.length > 0 || state.busy} onClick={doClose}>{state.busy === "close" ? "Closing…" : "Close company"}</Button>
        </div>
      </Card>
      <FormError error={state.error} />
      {state.done && <p role="status" className="text-sm text-ok">{state.done}</p>}
    </div>
  );
}
