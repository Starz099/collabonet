import { useState } from "react";
import { useLocation } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { PageHeader, Tabs } from "../../components/ui.jsx";
import { canAny } from "../../lib/perms.js";
import TalentList from "../../features/agency/TalentList.jsx";
import SentRequests from "../../features/agency/SentRequests.jsx";
import { Locked } from "../../features/agency/StateViews.jsx";

export default function AgencyTalent() {
  const { session } = useApp();
  const roster = canAny(session, ["org.talent.roster.view"]);
  const requests = canAny(session, ["org.talent.requests.view"]);
  const { pathname } = useLocation();
  const [tab, setTab] = useState(!roster || pathname.endsWith("/requests") ? "requests" : "talent");
  return (
    <>
      <PageHeader title="Talent" sub="The creators you represent and the requests you have sent." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "talent", label: "Talent list", disabled: !roster }, { key: "requests", label: "Requests", disabled: !requests }]} />
      {tab === "talent" && (roster ? <TalentList orgId={session.orgId} session={session} /> : <Locked what="see the talent list" />)}
      {tab === "requests" && (requests ? <SentRequests orgId={session.orgId} session={session} /> : <Locked what="see sent requests" />)}
    </>
  );
}
