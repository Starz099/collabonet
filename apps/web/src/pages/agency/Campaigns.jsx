import { useLocation, useNavigate, useParams } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { PageHeader, Tabs } from "../../components/ui.jsx";
import { canAny } from "../../lib/perms.js";
import CampaignDetail from "../../features/agency/campaigns-detail.jsx";
import { CampaignsTab, InvitesTab, PitchesTab } from "../../features/agency/campaigns-lists.jsx";
import { parseTab } from "../../features/agency/campaigns-model.js";
import { Locked } from "../../features/agency/StateViews.jsx";

// /agency/campaigns?tab=pitches|invites|campaigns
export default function AgencyCampaigns() {
  const { session } = useApp();
  const { search } = useLocation();
  const nav = useNavigate();
  const pitches = canAny(session, ["org.pitches.list.view"]);
  const campaigns = canAny(session, ["org.campaigns.list.view"]);
  const allowed = [pitches && "pitches", pitches && "invites", campaigns && "campaigns"].filter(Boolean);
  const tab = parseTab(search, allowed.length ? allowed : ["pitches"]);
  const openId = new URLSearchParams(search).get("pitch");
  const orgId = session.orgId;
  return (
    <>
      <PageHeader title="Pitches & Campaigns" sub="The brand signs and pays the creator. Your agency is named as the source with its fee terms; fees are settled outside CollaboNet." />
      <Tabs className="[&_button]:min-h-10" value={tab} onChange={(t) => nav(`/agency/campaigns?tab=${t}`, { replace: true })}
        tabs={[{ key: "pitches", label: "Pitches", locked: !pitches }, { key: "invites", label: "Invites", locked: !pitches }, { key: "campaigns", label: "Campaigns", locked: !campaigns }]} />
      {tab === "pitches" && (pitches ? <PitchesTab orgId={orgId} session={session} openId={openId} /> : <Locked what="see pitches" />)}
      {tab === "invites" && (pitches ? <InvitesTab orgId={orgId} session={session} /> : <Locked what="see invitations" />)}
      {tab === "campaigns" && (campaigns ? <CampaignsTab orgId={orgId} /> : <Locked what="see campaigns" />)}
    </>
  );
}

export function AgencyCampaignDetail() {
  const { session } = useApp();
  const { id } = useParams();
  return (
    <>
      <PageHeader title="Campaign" sub="Creators, fees and deals for a campaign the brand awarded to your agency." />
      <CampaignDetail orgId={session.orgId} id={id} session={session} />
    </>
  );
}
