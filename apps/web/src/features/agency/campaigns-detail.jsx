import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, Chip, Confirm } from "../../components/ui.jsx";
import { useResource } from "../team/common.jsx";
import { canAny } from "../../lib/perms.js";
import { campaignsApi } from "./campaigns-api.js";
import DealsSection from "./campaigns-deals.jsx";
import FeePanel from "./campaigns-fee.jsx";
import FindCreators from "./campaigns-find.jsx";
import { pitchTone } from "./campaigns-model.js";
import { Res } from "./campaigns-states.jsx";
import SlotTable from "./campaigns-slots.jsx";
import { humanize } from "./model.js";
import { ActionError, useAction } from "./StateViews.jsx";

export default function CampaignDetail({ orgId, id, session }) {
  const res = useResource(() => campaignsApi.get(orgId, id), [orgId, id]);
  return (
    <Res res={res} what="this campaign">
      {(d) => <Body d={d} orgId={orgId} id={id} session={session} reload={res.retry} />}
    </Res>
  );
}

function Body({ d, orgId, id, session, reload }) {
  const nav = useNavigate();
  const [finding, setFinding] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const leave = useAction();
  const { campaign, brief, slots } = d;
  const live = campaign.status === "active";
  const can = {
    search: canAny(session, ["org.campaigns.creators.search"]),
    invite: canAny(session, ["org.campaigns.creators.invite"]),
    propose: canAny(session, ["org.campaigns.creators.propose"]),
    remove: canAny(session, ["org.campaigns.creators.remove"]),
    feeSet: canAny(session, ["org.campaigns.fee.set"]),
    deals: canAny(session, ["org.campaigns.deals.view"]),
    leave: canAny(session, ["org.campaigns.mandate.end"]),
  };
  const messageTo = campaign.thread_id ? `/agency/inbox/${campaign.thread_id}` : null;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Link className="inline-flex min-h-10 items-center text-sm text-accent" to="/agency/campaigns?tab=campaigns">All campaigns</Link>
        <Chip tone={pitchTone(campaign.status)}>Brand mandate: {humanize(campaign.status)}</Chip>
        <span className="text-sm text-muted">{campaign.brand_name}</span>
      </div>
      <div>
        <h2 className="break-words text-xl font-semibold">{campaign.brief_title}</h2>
        {brief?.description && <p className="mt-1 line-clamp-3 break-words text-sm text-muted">{brief.description}</p>}
      </div>
      <div className="flex flex-wrap gap-2">
        {live && can.search && can.invite && <Button className="min-h-10" onClick={() => setFinding(true)}>Find creators</Button>}
        {messageTo && <Link className="inline-flex min-h-10 items-center rounded-lg border border-line px-3 text-sm" to={messageTo}>Message brand</Link>}
        {live && can.leave && <Button className="min-h-10" variant="danger" onClick={() => setLeaving(true)}>Leave campaign</Button>}
      </div>
      <ActionError error={leave.error} />
      <SlotTable slots={slots} brief={brief} campaign={campaign} can={can}
        onPropose={async (s) => { await campaignsApi.propose(orgId, id, s.id); reload(); }}
        onRemove={async (s) => { await campaignsApi.remove(orgId, id, s.id); reload(); }} />
      <FeePanel campaign={campaign} canView={d.can_fee} canSet={can.feeSet} orgId={orgId} onChanged={reload} />
      <DealsSection orgId={orgId} campaignId={id} canView={can.deals} messageTo={messageTo} />
      {finding && <FindCreators orgId={orgId} campaignId={id} currency={brief?.currency} onInvited={reload} onClose={() => setFinding(false)} />}
      <Confirm open={leaving} onClose={() => setLeaving(false)} danger cta="Leave campaign" title="Leave this campaign?"
        text="Creators who are not yet approved are cancelled and told. Approved deals continue between the brand and the creator, and you keep a read-only record. This needs a fresh verification."
        onConfirm={() => leave.run(async () => { await campaignsApi.leave(orgId, id); nav("/agency/campaigns?tab=campaigns"); })} />
    </div>
  );
}
