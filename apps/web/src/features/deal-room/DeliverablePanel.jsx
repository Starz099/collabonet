import { useState } from "react";
import { Button, Chip, Field, Input, Textarea } from "../../components/ui.jsx";
import { roomApi, uploadDraft, useAction, useConfig, useLoad } from "./api.js";
import { canSubmitItem, submitLabel } from "./creator.js";
import { isPastMoment, laterLocal, nowLocal, toLocalInput } from "../../lib/dates.js";
import { Locked, NO_ACCESS, Notice, Section, StatusChip, fmt } from "./shared.jsx";

export default function DeliverablePanel({ dealId, can, party }) {
  const list = useLoad(() => (can.deliverables_view ? roomApi.deliverables(dealId) : Promise.resolve({ deliverables: [] })), [dealId, can.deliverables_view]);
  if (!can.deliverables_view) return <Locked>Deliverables are not part of your role.</Locked>;
  return (
    <div className="space-y-gutter-lg">
      <Notice error={list.error} />
      {list.data?.deliverables.map((item) => <Item key={item.id} dealId={dealId} item={item} can={can} party={party} onChanged={list.reload} />)}
      {list.data && !list.data.deliverables.length && <Notice>Deliverables appear once the contract is signed.</Notice>}
    </div>
  );
}

function Item({ dealId, item, can, party, onChanged }) {
  const config = useConfig();
  const showFiles = can.files_view || can.draft_upload;
  const files = useLoad(() => (showFiles ? roomApi.files(dealId, item.id) : Promise.resolve({ files: [] })), [dealId, item.id, showFiles]);
  const ext = useLoad(() => roomApi.extensions(dealId, item.id), [dealId, item.id]);
  const refresh = async () => { files.reload(); ext.reload(); onChanged(); };
  const { run, busy, error, notice } = useAction(refresh);
  const [note, setNote] = useState("");
  const [due, setDue] = useState("");
  const [reason, setReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const minReason = config?.min_reason_length ?? 0;
  const accept = Object.keys(config?.upload_limits_mb || {}).join(",");
  const pending = ext.data?.extensions.find((r) => r.status === "pending");
  const working = ["not_started", "in_progress", "changes_requested"].includes(item.status);
  const canReject = can.review_reject && ["submitted", "under_review"].includes(item.status) && item.revisions_used >= item.rounds_included;
  const drafts = (files.data?.files || []).filter((f) => f.is_private_draft && !f.discarded);

  return (
    <Section title={item.title} sub={`Due ${item.due_at ? fmt(item.due_at) : "not set"}. Revisions ${item.revisions_used} of ${item.rounds_included} used.`} action={<StatusChip status={item.status} />}>
      <Notice error={error || files.error} />
      <Notice>{notice}</Notice>
      {showFiles && (
        <div className="space-y-gutter-sm border-t border-card-border pt-gutter-lg">
          <p className="type-title-md text-on-surface">Files</p>
          <ul className="type-body-md divide-y divide-card-border text-on-surface">
            {(files.data?.files || []).map((f) => (
              <li key={f.id} className="flex flex-wrap items-center justify-between gap-gutter-sm py-gutter-sm">
                <span>{f.name} <span className="type-body-sm text-on-surface-variant">{f.is_private_draft ? "private draft" : `submission ${f.submission_no}`}, scan {f.scan_status}</span></span>
                <span className="flex gap-gutter-xs">
                  <Button size="sm" variant="ghost" disabled={f.scan_status !== "clean" || busy} title={f.scan_status === "clean" ? "" : "Available after the safety scan"}
                    onClick={() => run(async () => { window.open((await roomApi.fileUrl(dealId, item.id, f.id)).url, "_blank", "noopener"); })}>Open</Button>
                  {f.is_private_draft && can.draft_upload && <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => roomApi.discardUpload(dealId, item.id, f.id))}>Remove</Button>}
                </span>
              </li>
            ))}
            {files.data && !files.data.files.length && <li className="type-body-sm py-gutter-sm text-on-surface-variant">No files yet.</li>}
          </ul>
          {can.draft_upload && working && (
            <div className="space-y-gutter-sm">
              <p className="type-body-sm text-on-surface-variant">Drafts stay private to your side until you submit them.</p>
              <div className="flex flex-wrap items-end gap-gutter-md">
                <Field label="Add a file"><input type="file" className="type-body-sm text-on-surface-variant file:mr-3 file:h-10 file:cursor-pointer file:rounded-full file:border file:border-card-border file:bg-surface-container-lowest file:px-4 file:text-on-surface" accept={accept} disabled={busy} onChange={(e) => { const file = e.target.files[0]; e.target.value = ""; if (file) run(() => uploadDraft(dealId, item.id, file, note)); }} /></Field>
                <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
              </div>
              {canSubmitItem(can, item) && drafts.length > 0 && <Button size="sm" disabled={busy || drafts.some((f) => !f.completed_at)} onClick={() => run(() => roomApi.submit(dealId, item.id, { file_ids: drafts.map((f) => f.id), note: note || null }))}>{submitLabel(item, drafts.length)}</Button>}
            </div>
          )}
        </div>
      )}
      <div className="space-y-gutter-sm border-t border-card-border pt-gutter-lg">
        <p className="type-title-md text-on-surface">Deadline</p>
        {ext.data?.extensions.map((r) => <p key={r.id} className="type-body-sm text-on-surface-variant"><StatusChip status={r.status} /> {r.requested_by_party} asked for {fmt(r.proposed_due_at)}: {r.reason}</p>)}
        {pending && pending.requested_by_party === "creator" && can.dates_extend && (
          <div className="flex flex-wrap gap-gutter-sm">
            <Button size="sm" disabled={busy} onClick={() => run(() => roomApi.decideExtension(dealId, item.id, pending.id, { decision: "accepted" }))}>Agree to the new date</Button>
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => roomApi.decideExtension(dealId, item.id, pending.id, { decision: "declined", note: null }))}>Decline</Button>
          </div>
        )}
        {pending && pending.requested_by_party === "creator" && can.extension_request && <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => roomApi.withdrawExtension(dealId, item.id, pending.id))}>Withdraw request</Button>}
        {(can.extension_request || can.dates_extend) && working && !pending && (
          <div className="grid items-end gap-gutter-sm @min-[640px]:grid-cols-[13rem_1fr_auto]">
            <Field label={party === "brand" ? "New date" : "Proposed date"} hint={config ? `Up to ${config.max_extension_days} days later` : ""}><Input type="datetime-local" min={laterLocal(nowLocal(), toLocalInput(item.due_at))} value={due} onChange={(e) => setDue(e.target.value)} /></Field>
            <Field label="Reason"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
            <Button disabled={busy || !due || isPastMoment(due) || reason.trim().length < minReason} onClick={() => run(async () => { await roomApi.requestExtension(dealId, item.id, { proposed_due_at: new Date(due).toISOString(), reason }); setDue(""); setReason(""); })}>{party === "brand" ? "Set date" : "Ask for more time"}</Button>
          </div>
        )}
      </div>
      {can.review_reject !== undefined && ["submitted", "under_review"].includes(item.status) && (
        <div className="space-y-gutter-sm border-t border-card-border pt-gutter-lg">
          <p className="type-title-md flex items-center gap-gutter-sm text-on-surface">Final reject <Chip tone="muted">after rounds are used</Chip></p>
          {rejecting ? (
            <div className="space-y-gutter-sm">
              <Textarea value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} placeholder="Why the work cannot be accepted" />
              <div className="flex flex-wrap gap-gutter-sm">
                <Button disabled={busy || rejectReason.trim().length < minReason} onClick={async () => { if (await run(() => roomApi.reject(dealId, item.id, rejectReason))) setRejecting(false); }}>Reject deliverable</Button>
                <Button variant="secondary" onClick={() => setRejecting(false)}>Back</Button>
              </div>
            </div>
          ) : (
            <Button variant="secondary" size="sm" disabled={!canReject} title={!can.review_reject ? NO_ACCESS : canReject ? "" : "Request changes until the included revision rounds are used"} onClick={() => setRejecting(true)}>Reject</Button>
          )}
        </div>
      )}
    </Section>
  );
}
