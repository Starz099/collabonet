import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { PageHeader, Tabs } from "../../components/ui.jsx";
import { DealsTab, OpportunitiesTab } from "../../features/agency/TalentDeals.jsx";

export default function AgencyTalentDetail() {
  const { session } = useApp();
  const { creatorId } = useParams();
  const [params] = useSearchParams();
  const [tab, setTab] = useState(params.get("tab") === "invites" ? "invites" : "deals");
  return (
    <>
      <PageHeader title="Talent deals" sub="What this creator has chosen to share with your agency." actions={<Link to="/agency/talent" className="inline-flex min-h-10 items-center text-sm text-accent">Back to talent</Link>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "deals", label: "Deals" }, { key: "invites", label: "Invites & applications" }]} />
      {tab === "deals" ? <DealsTab orgId={session.orgId} creatorId={creatorId} /> : <OpportunitiesTab orgId={session.orgId} creatorId={creatorId} />}
    </>
  );
}

