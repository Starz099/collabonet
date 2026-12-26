import { Card, Toggle } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { creatorCampaignApi } from "../brand-agencies/api.js";
import { ActionError, Resource, useAction } from "./StateViews.jsx";
import CampaignInviteCard from "./creator-campaigns-card.jsx";

// Campaign invites from agencies: the switch and one card per invite. Only the creator can agree.
export default function CampaignInvites({ creatorId, isOwner }) {
  const res = useResource(() => creatorCampaignApi.list(creatorId), [creatorId]);
  const toggle = useAction();
  return (
    <section className="space-y-3" aria-label="Campaign invites">
      <h2 className="font-semibold">Campaign invites</h2>
      <Resource res={res} what="campaign invites">
        {(d) => (
          <>
            <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
              <div className="min-w-0 flex-1"><p className="font-medium">Open to campaign invites</p><p className="text-sm text-muted">Agencies with a brand mandate can invite you to be put forward for a brief. Nothing happens until you agree.</p></div>
              <span className="grid min-h-10 min-w-10 place-items-center"><Toggle checked={d.open_to_campaign_invites} disabled={toggle.busy || !isOwner} onChange={(v) => toggle.run(async () => { await creatorCampaignApi.setOpen(creatorId, v); await res.retry(); })} /></span>
              <div className="w-full"><ActionError error={toggle.error} /></div>
            </Card>
            {d.invites.length
              ? d.invites.map((i) => <CampaignInviteCard key={i.id} creatorId={creatorId} invite={i} isOwner={isOwner} onChanged={res.retry} />)
              : <Card className="p-5 text-sm text-muted">No campaign invites right now.</Card>}
          </>
        )}
      </Resource>
    </section>
  );
}
