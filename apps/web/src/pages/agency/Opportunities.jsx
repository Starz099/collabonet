import { useState } from "react";
import { useApp } from "../../store.jsx";
import { PageHeader, Tabs } from "../../components/ui.jsx";
import { canAny } from "../../lib/perms.js";
import { BriefsTab, EventsTab } from "../../features/agency/opportunities-list.jsx";
import { Locked } from "../../features/agency/StateViews.jsx";

export default function AgencyOpportunities() {
  const { session } = useApp();
  const events = canAny(session, ["org.opportunities.events.view"]);
  const [tab, setTab] = useState("briefs");
  return (
    <>
      <PageHeader title="Opportunities" sub="Open briefs from brands, shown with the same details creators see." />
      <Tabs className="[&_button]:min-h-10" value={tab} onChange={setTab} tabs={[{ key: "briefs", label: "Briefs" }, { key: "events", label: "Events", locked: !events }]} />
      {tab === "briefs" && <BriefsTab orgId={session.orgId} session={session} />}
      {tab === "events" && (events ? <EventsTab orgId={session.orgId} /> : <Locked what="see events" />)}
    </>
  );
}
