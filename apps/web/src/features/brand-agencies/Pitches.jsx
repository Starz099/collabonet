import { useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquare } from "lucide-react";
import { Button, Card, Chip } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { ActionError, Resource, useAction } from "../agency/StateViews.jsx";
import { fmtDay, humanize } from "../agency/model.js";
import { brandAgencyApi } from "./api.js";
import { PERM, PITCH_TONE, threadPath } from "./model.js";
import { FeeBlock, ReasonDialog, THREAD_LINK } from "./shared.jsx";

// A fee change the agency asked for on a live mandate. Accepting it makes every creator who agreed agree again.
export function FeeChangeCard({ orgId, pitch, onDone, canDecide }) {
  const c = pitch.pending_fee_change;
  const act = useAction();
  if (!c) return null;
  const decide = (decision) => act.run(async () => { await brandAgencyApi.decideFee(orgId, pitch.id, decision); await onDone(); });
  return (
    <div className="space-y-gutter-sm rounded-lg border border-amber-200 bg-amber-50 p-gutter-md" data-testid="fee-change">
      <p className="type-title-md text-warn">{pitch.agency_name} asked to change its fee</p>
      <FeeBlock row={{ fee: { payer: c.fee_payer, creator_percent: c.creator_fee_percent, brand_terms: c.brand_fee_terms } }} currency={pitch.currency} title="Proposed fee terms" />
      <p className="type-body-sm text-on-surface-variant">If you accept, creators who already agreed are asked to agree again.</p>
      {canDecide && <div className="flex gap-2"><Button className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => decide("accept")}>Accept change</Button><Button variant="secondary" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => decide("reject")}>Reject</Button></div>}
      <ActionError error={act.error} />
    </div>
  );
}

function PitchCard({ orgId, p, can, onDone }) {
  const [declining, setDeclining] = useState(false);
  const act = useAction();
  const [thread, setThread] = useState(p.thread_id);
  const canDecide = can(PERM.pitchDecide);
  const discuss = () => act.run(async () => { const r = await brandAgencyApi.discuss(orgId, p.id); setThread(r.thread_id); await onDone(); });
  const award = () => act.run(async () => { await brandAgencyApi.decidePitch(orgId, p.id, { decision: "award" }); await onDone(); });
  return (
    <Card className="space-y-gutter-md p-gutter-xl" data-testid="pitch-card">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1"><p className="type-title-lg text-on-surface">{p.agency_name}</p><p className="type-body-sm truncate text-on-surface-variant">{p.brief_title}</p></div>
        <Chip tone={PITCH_TONE[p.status] || "muted"}>{humanize(p.status)}</Chip>
      </div>
      {p.approach && <div><p className="type-label-md text-on-surface-variant">Approach</p><p className="type-body-md whitespace-pre-line text-on-surface">{p.approach}</p></div>}
      {p.timeline && <div><p className="type-label-md text-on-surface-variant">Timeline</p><p className="type-body-md whitespace-pre-line text-on-surface">{p.timeline}</p></div>}
      <FeeBlock row={p} />
      <p className="type-body-sm text-on-surface-variant">{[p.agency_lead_name && `Agency lead ${p.agency_lead_name}`, p.submitted_at && `Submitted ${fmtDay(p.submitted_at)}`].filter(Boolean).join(" · ")}</p>
      <FeeChangeCard orgId={orgId} pitch={p} onDone={onDone} canDecide={canDecide} />
      <ActionError error={act.error} />
      <div className="sticky bottom-0 -mx-5 -mb-5 flex flex-wrap items-center gap-gutter-sm border-t border-card-border bg-surface-container-lowest px-5 py-3 sm:static sm:m-0 sm:border-0 sm:p-0">
        {p.status === "submitted" && canDecide && <>
          <Button className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={award}>Award</Button>
          <Button variant="secondary" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={discuss}>Open discussion</Button>
          <Button variant="danger" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => setDeclining(true)}>Decline</Button>
        </>}
        {thread && <Link className={THREAD_LINK} to={threadPath(thread)}><MessageSquare size={16} />Open the thread with {p.agency_name}</Link>}
      </div>
      <ReasonDialog open={declining} onClose={() => setDeclining(false)} title="Decline this pitch" cta="Decline pitch" danger label="Note to the agency (optional)"
        onSubmit={async (note) => { await brandAgencyApi.decidePitch(orgId, p.id, { decision: "decline", note: note || null }); await onDone(); }} />
    </Card>
  );
}

export default function Pitches({ orgId, can }) {
  const res = useResource(() => brandAgencyApi.pitches(orgId), [orgId]);
  const show = (d) => d.pitches.filter((p) => p.status !== "active" || p.pending_fee_change);
  return (
    <Resource res={res} what="agency pitches" isEmpty={(d) => !show(d).length} empty={{ title: "No pitches to review", text: "When an agency pitches for one of your briefs, it appears here. Live campaigns are under Campaigns." }}>
      {(d) => <div className="space-y-gutter-md">{show(d).map((p) => <PitchCard key={p.id} orgId={orgId} p={p} can={can} onDone={res.retry} />)}</div>}
    </Resource>
  );
}
