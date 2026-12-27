import { useState } from "react";
import { Button, Field, Modal, Select, Textarea } from "../../components/ui.jsx";
import { roomApi, useAction, useConfig, useLoad } from "./api.js";
import { Locked, NO_ACCESS, Notice, Section, fmt } from "./shared.jsx";

const CANCELLABLE = ["draft", "negotiating", "pending_signature", "pending_funding"];

export default function PeoplePanel({ dealId, can, onChanged }) {
  const config = useConfig();
  const deal = useLoad(() => roomApi.deal(dealId), [dealId]);
  const people = useLoad(() => (can.people_view ? roomApi.people(dealId) : Promise.resolve(null)), [dealId, can.people_view]);
  const activity = useLoad(() => (can.activity_view ? roomApi.activity(dealId) : Promise.resolve(null)), [dealId, can.activity_view]);
  const after = async () => { people.reload(); activity.reload(); deal.reload(); onChanged?.(); };
  const { run, busy, error, clear } = useAction(after);
  const [owner, setOwner] = useState("");
  const [backup, setBackup] = useState(null);
  const [member, setMember] = useState("");
  const [role, setRole] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  const data = people.data;
  const status = deal.data?.status;
  const minReason = config?.min_reason_length ?? 0;
  const roles = config?.assignable_participant_roles || [];

  return (
    <div className="space-y-gutter-lg">
      <Notice error={error || people.error || activity.error} />
      {can.people_view && data && (
        <>
          <Section title="Owner and backup" sub="The owner runs the deal. The backup covers when the owner is away.">
            <div className="grid gap-gutter-md @min-[560px]:grid-cols-2">
              <Field label="Owner">
                <Select value={owner || data.owner_member_id} disabled={!can.owner_change} title={can.owner_change ? "" : NO_ACCESS} onChange={(e) => setOwner(e.target.value)}>
                  {data.candidates.length ? data.candidates.map((c) => <option key={c.id} value={c.id}>{c.name}</option>) : <option value={data.owner_member_id}>Current owner</option>}
                </Select>
              </Field>
              <Field label="Backup">
                <Select value={backup === null ? (data.backup_owner_member_id || "") : backup} disabled={!can.owner_change} title={can.owner_change ? "" : NO_ACCESS} onChange={(e) => setBackup(e.target.value)}>
                  <option value="">No backup</option>
                  {data.candidates.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </Select>
              </Field>
            </div>
            <Button disabled={!can.owner_change || busy || (!owner && (backup === null || backup === (data.backup_owner_member_id || "")))} title={can.owner_change ? "" : NO_ACCESS}
              onClick={() => run(async () => { await roomApi.changeOwners(dealId, { ...(owner ? { owner_member_id: owner } : {}), ...(backup !== null && backup !== (data.backup_owner_member_id || "") ? { backup_owner_member_id: backup || null } : {}) }); setOwner(""); setBackup(null); })}>Save owner and backup</Button>
          </Section>
          <Section title="People on this deal">
            <ul className="divide-y divide-card-border">
              {data.participants.map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-gutter-md py-gutter-md">
                  <span className="type-title-md text-on-surface">{p.name} <span className="type-body-sm text-on-surface-variant">{p.party}, {p.role.replace(/_/g, " ")}</span></span>
                  {p.party === "brand" && roles.includes(p.role) && <Button size="sm" variant="ghost" disabled={!can.participants_edit || busy} title={can.participants_edit ? "" : NO_ACCESS} onClick={() => run(() => roomApi.removeParticipant(dealId, p.id))}>Remove</Button>}
                </li>
              ))}
            </ul>
            {data.signatures.length > 0 && <p className="type-body-sm text-on-surface-variant">Signed by {data.signatures.map((s) => `${s.signer_name} (${s.capacity.replace(/_/g, " ")})`).join(", ")}.</p>}
            {can.participants_edit && (
              <div className="flex flex-wrap items-end gap-gutter-sm border-t border-card-border pt-gutter-lg">
                <Field label="Add a company member"><Select value={member} onChange={(e) => setMember(e.target.value)}><option value="">Choose</option>{data.candidates.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
                <Field label="Role"><Select value={role || roles[0] || ""} onChange={(e) => setRole(e.target.value)}>{roles.map((r) => <option key={r} value={r}>{r}</option>)}</Select></Field>
                <Button disabled={!member || busy} onClick={() => run(async () => { await roomApi.addParticipant(dealId, { member_id: member, role: role || roles[0] }); setMember(""); })}>Add</Button>
              </div>
            )}
          </Section>
        </>
      )}
      {!can.people_view && <Locked>People and access is not part of your role.</Locked>}
      {can.deal_cancel !== undefined && (
        <Section title="Cancel this deal" sub="Possible only before the deal becomes active."
          action={<Button variant="secondary" className="disabled:bg-surface-container" disabled={!can.deal_cancel || !CANCELLABLE.includes(status)} title={!can.deal_cancel ? NO_ACCESS : CANCELLABLE.includes(status) ? "" : "Only before activation"} onClick={() => { clear(); setCancelling(true); }}>Cancel deal</Button>} />
      )}
      {can.activity_view && (
        <Section title="Activity" sub="Everything done on this deal, newest first.">
          <ul className="type-body-md max-h-72 divide-y divide-card-border overflow-auto text-on-surface">
            {(activity.data?.activity || []).map((a) => <li key={a.id} className="flex justify-between gap-gutter-md py-gutter-sm"><span>{a.action.replace(/[._]/g, " ")} <span className="type-body-sm text-on-surface-variant">by {a.actor_name || "the system"}</span></span><span className="type-body-sm shrink-0 text-on-surface-variant tabular-nums">{fmt(a.occurred_at)}</span></li>)}
            {activity.data && !activity.data.activity.length && <li className="type-body-sm py-gutter-sm text-on-surface-variant">Nothing recorded yet.</li>}
          </ul>
        </Section>
      )}
      <Modal open={cancelling} onClose={() => setCancelling(false)} title="Cancel this deal"
        footer={<><Button variant="secondary" onClick={() => setCancelling(false)}>Keep the deal</Button>
          <Button disabled={busy || reason.trim().length < minReason} onClick={async () => { if (await run(() => roomApi.cancel(dealId, reason))) { setCancelling(false); setReason(""); } }}>Cancel deal</Button></>}>
        <Field label="Reason" hint={`At least ${minReason} characters. The creator is told.`}><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <Notice error={error} />
      </Modal>
    </div>
  );
}
