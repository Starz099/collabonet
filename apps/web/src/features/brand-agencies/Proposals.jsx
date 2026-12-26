import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { Avatar, Button, Card, Chip } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { ActionError, Resource, useAction } from "../agency/StateViews.jsx";
import { fmtAmount, fmtDay, humanize } from "../agency/model.js";
import { brandAgencyApi } from "./api.js";
import { HANDOFF_PATH, PERM, SLOT_TONE, conflictInfo } from "./model.js";
import { FeeBlock, ReasonDialog } from "./shared.jsx";

// The API sentence for a held approval, with the creator and the colleague named, and where to go next.
export function ConflictBanner({ creator, message }) {
  const info = conflictInfo(message);
  return (
    <div role="alert" data-testid="conflict" className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-warn">
      <p className="flex items-start gap-2"><AlertTriangle size={14} className="mt-0.5 shrink-0" /><span><strong>{creator}</strong>: {info.message}</span></p>
      {info.person && <Link className="inline-flex min-h-10 items-center text-accent underline" to={HANDOFF_PATH}>Open handoff inbox</Link>}
    </div>
  );
}

function ProposalCard({ orgId, p, canDecide, onDone }) {
  const [rejecting, setRejecting] = useState(false);
  const [held, setHeld] = useState(null);
  const [dealId, setDealId] = useState(p.deal_id);
  const act = useAction();
  const approve = async () => {
    setHeld(null);
    const ok = await act.run(async () => { const r = await brandAgencyApi.decideProposal(orgId, p.id, { decision: "approve" }); setDealId(r.deal_id || p.deal_id); await onDone(); });
    return ok;
  };
  const conflict = act.error?.status === 409 ? act.error.message : (p.blocked && p.status === "proposed" ? p.blocked_reason : null);
  const open = p.status === "proposed" && !dealId;
  return (
    <Card className="space-y-3 p-4" data-testid="proposal-card">
      <div className="flex items-center gap-3">
        <Avatar name={p.creator_name} size={40} />
        <div className="min-w-0 flex-1"><p className="truncate font-medium">{p.creator_name}</p><p className="truncate text-xs text-muted">{[p.creator_handle && `@${p.creator_handle}`, p.creator_city].filter(Boolean).join(" · ")}</p></div>
        <Chip tone={SLOT_TONE[p.status] || "muted"}>{humanize(p.status)}</Chip>
      </div>
      {p.creator_headline && <p className="text-sm">{p.creator_headline}</p>}
      {p.genres?.length > 0 && <div className="flex flex-wrap gap-1.5">{p.genres.map((g) => <Chip key={g}>{g}</Chip>)}</div>}
      <dl className="grid grid-cols-2 gap-2 text-sm">
        <div><dt className="text-xs text-muted">Brief</dt><dd>{p.brief_title}</dd></div>
        <div><dt className="text-xs text-muted">Sourced by</dt><dd>{p.agency_name}</dd></div>
        <div><dt className="text-xs text-muted">Agreed rate</dt><dd className="font-medium">{fmtAmount(p.proposed_rate, p.currency)}</dd></div>
        <div><dt className="text-xs text-muted">Proposed</dt><dd>{fmtDay(p.proposed_at)}</dd></div>
      </dl>
      <FeeBlock row={p} currency={p.currency} />
      {p.decision_reason && <p className="text-xs text-muted">Reason: {p.decision_reason}</p>}
      {conflict && <ConflictBanner creator={p.creator_name} message={conflict} />}
      {act.error && act.error.status !== 409 && <ActionError error={act.error} />}
      {dealId && (
        <p role="status" className="flex flex-wrap items-center gap-2 text-sm text-ok"><CheckCircle2 size={15} />Deal created
          <Link className="inline-flex min-h-10 items-center text-accent underline" to={`/brand/deals/${dealId}`}>Open the deal</Link></p>
      )}
      {open && canDecide && (
        <div className="sticky bottom-0 -mx-4 -mb-4 flex gap-2 border-t border-line bg-white px-4 py-3 sm:static sm:m-0 sm:border-0 sm:p-0">
          <Button className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={approve}>Approve</Button>
          <Button variant="danger" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => setRejecting(true)}>Reject</Button>
        </div>
      )}
      <ReasonDialog open={rejecting} onClose={() => setRejecting(false)} title={`Reject ${p.creator_name}`} cta="Reject creator" danger label="Reason (optional, shared with the agency)"
        onSubmit={async (reason) => { await brandAgencyApi.decideProposal(orgId, p.id, { decision: "reject", reason: reason || null }); await onDone(); }} />
    </Card>
  );
}

export default function Proposals({ orgId, can }) {
  const res = useResource(() => brandAgencyApi.proposals(orgId), [orgId]);
  return (
    <Resource res={res} what="proposed creators" isEmpty={(d) => !d.proposals.length} empty={{ title: "No creators proposed yet", text: "Creators an agency puts forward for your briefs appear here for your approval." }}>
      {(d) => <div className="space-y-3">{d.proposals.map((p) => <ProposalCard key={p.id} orgId={orgId} p={p} canDecide={can(PERM.creatorDecide)} onDone={res.retry} />)}</div>}
    </Resource>
  );
}
