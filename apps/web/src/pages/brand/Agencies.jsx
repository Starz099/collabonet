import { useSearchParams } from "react-router-dom";
import { useApp } from "../../store.jsx";
import { can as holds } from "../../lib/perms.js";
import { Empty, PageHeader, Tabs } from "../../components/ui.jsx";
import { FEE_NOTE, allowedTabs, parseTab } from "../../features/brand-agencies/model.js";
import Directory from "../../features/brand-agencies/Directory.jsx";
import Requests from "../../features/brand-agencies/Requests.jsx";
import Pitches from "../../features/brand-agencies/Pitches.jsx";
import Proposals from "../../features/brand-agencies/Proposals.jsx";
import Campaigns from "../../features/brand-agencies/Campaigns.jsx";

const VIEWS = { directory: Directory, requests: Requests, pitches: Pitches, proposals: Proposals, campaigns: Campaigns };

// Agencies a brand works with: find them, answer approaches, review pitches and proposed creators, run campaigns.
export default function Agencies() {
  const { session } = useApp();
  const [params, setParams] = useSearchParams();
  const can = (key) => holds(session, key);
  const tabs = allowedTabs(can);
  const tab = parseTab(params.toString(), tabs.map((t) => t.key));
  if (!tab) return <Empty title="Not part of your role" text="Ask an administrator for access to agencies." />;
  const View = VIEWS[tab];
  return (
    <div className="min-w-0 max-w-full overflow-x-hidden">
      <PageHeader title="Agencies" />
      <Tabs value={tab} onChange={(t) => setParams({ tab: t })} tabs={tabs.map(({ key, label }) => ({ key, label }))} />
      <View orgId={session.orgId} can={can} />
      <p className="type-body-sm mt-gutter-lg text-on-surface-variant">{FEE_NOTE}</p>
    </div>
  );
}
