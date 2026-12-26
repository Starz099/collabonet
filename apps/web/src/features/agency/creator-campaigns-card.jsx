import { useState } from "react";
import { AlertTriangle, Lock } from "lucide-react";
import { Button, Card, Chip } from "../../components/ui.jsx";
import { FeeBlock, ReasonDialog } from "../brand-agencies/shared.jsx";
import { creatorCampaignApi } from "../brand-agencies/api.js";
import { SLOT_TONE } from "../brand-agencies/model.js";
import { ActionError, useAction } from "./StateViews.jsx";
import { expiryText, fmtAmount, humanize } from "./model.js";

export const ONLY_CREATOR = "Only the creator can agree to be put forward";
const list = (keys) => (keys?.length ? keys.map(humanize).join(", ") : "nothing");

// What the agency sees of the deal, from the API's agency_sees lists.
function AgencySees({ sees }) {
  if (!sees) return null;
  return (
    <div className="rounded-lg bg-soft px-3 py-2 text-xs" data-testid="agency-sees">
      <p className="font-medium text-muted">What the agency sees of your deal</p>
      <p>While it is active: {list(sees.while_active)}.</p>
      <p>After it ends: {list(sees.after_end)}.</p>
      <p>Never: {list(sees.never)}.</p>
    </div>
  );
}

export default function CampaignInviteCard({ creatorId, invite, isOwner, onChanged }) {
  const [mode, setMode] = useState(null);
  const act = useAction();
  const waiting = invite.status === "consented" || invite.status === "proposed";
  const canAgree = invite.status === "invited" || invite.needs_agreement_again;
  const expiry = invite.status === "invited" ? expiryText(invite.expires_at) : "";
  const agree = () => act.run(async () => { await creatorCampaignApi.agree(creatorId, invite.id, invite.fee.version); await onChanged(); });
  return (
    <Card className="space-y-3 p-4" data-testid="campaign-invite">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1"><p className="font-medium">{invite.brief_title}</p><p className="text-sm text-muted">{invite.brand_name} · via {invite.agency_name}</p></div>
        <Chip tone={SLOT_TONE[invite.status] || (invite.status === "invited" ? "warn" : "muted")}>{invite.stage_label || humanize(invite.status)}</Chip>
      </div>
      {invite.invite_message && <p className="text-sm">{invite.invite_message}</p>}
      <p className="text-sm">Your rate <strong>{fmtAmount(invite.proposed_rate, invite.currency)}</strong>{expiry && <span className="text-muted"> · {expiry}</span>}</p>
      <FeeBlock row={invite} currency={invite.currency} />
      <AgencySees sees={invite.agency_sees} />
      {invite.needs_agreement_again && (
        <p role="alert" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-warn"><AlertTriangle size={14} className="mt-0.5 shrink-0" />The fee terms changed, agree again.</p>
      )}
      <ActionError error={act.error} />
      {!isOwner && (canAgree || waiting) && (
        <p role="status" className="flex items-start gap-2 rounded-lg border border-line bg-soft px-3 py-2 text-sm text-muted"><Lock size={14} className="mt-0.5 shrink-0" />{ONLY_CREATOR}.</p>
      )}
      {isOwner && (canAgree || waiting) && (
        <div className="sticky bottom-0 -mx-4 -mb-4 flex flex-wrap gap-2 border-t border-line bg-white px-4 py-3 sm:static sm:m-0 sm:border-0 sm:p-0">
          {canAgree && <Button className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={agree}>{invite.needs_agreement_again ? "Agree again" : "Agree to be put forward"}</Button>}
          {invite.status === "invited" && <Button variant="secondary" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => setMode("decline")}>Decline</Button>}
          {waiting && <Button variant="secondary" className="min-h-10 flex-1 sm:flex-none" disabled={act.busy} onClick={() => setMode("withdraw")}>Withdraw</Button>}
        </div>
      )}
      <ReasonDialog open={mode === "decline"} onClose={() => setMode(null)} title="Decline this invite" cta="Decline" danger
        onSubmit={async (r) => { await creatorCampaignApi.decline(creatorId, invite.id, r); await onChanged(); }} />
      <ReasonDialog open={mode === "withdraw"} onClose={() => setMode(null)} title="Withdraw before the brand approves" cta="Withdraw" danger
        text="You can withdraw until the brand approves you. After approval the contract terms apply."
        onSubmit={async (r) => { await creatorCampaignApi.withdraw(creatorId, invite.id, r); await onChanged(); }} />
    </Card>
  );
}
