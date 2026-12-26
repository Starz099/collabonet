// Route subtrees for each persona, lifted out of App.jsx so every tab can mount
// its own instance inside its own router.
//
// Paths are absolute because a tab's MemoryRouter is seeded with a full
// application path (for example "/brand/briefs/123"), not a path relative to a
// parent route. Permission gates are unchanged: each route still carries the
// same <Gate> wrapper and key list it had before.
import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ORG, CREATOR, BRAND_AGENCY_KEYS } from "../lib/perms.js";
import { Gate } from "../pages/shared/Gate.jsx";
import Deals from "../pages/shared/Deals.jsx";
import DealWorkspace from "../pages/shared/DealWorkspace.jsx";
import Calendar from "../pages/shared/Calendar.jsx";
import BrandHome from "../pages/brand/Home.jsx";
import Discover from "../pages/brand/Discover.jsx";
import { BriefList, BriefDetail } from "../pages/brand/Briefs.jsx";
import { EventList, EventDetail } from "../pages/brand/Events.jsx";
import Roster from "../pages/brand/Roster.jsx";
import Approvals from "../pages/brand/Approvals.jsx";
import Team from "../pages/brand/Team.jsx";
import BrandAgencies from "../pages/brand/Agencies.jsx";
import Portfolio from "../pages/brand/Portfolio.jsx";
import DisputeRoom from "../pages/brand/DisputeRoom.jsx";
import AgencyDashboard from "../pages/agency/Dashboard.jsx";
import AgencyFindCreators from "../pages/agency/FindCreators.jsx";
import AgencyTalent from "../pages/agency/Talent.jsx";
import AgencyTalentDetail from "../pages/agency/TalentDetail.jsx";
import AgencyOpportunities from "../pages/agency/Opportunities.jsx";
import AgencyBrands from "../pages/agency/Brands.jsx";
import AgencyCampaigns, { AgencyCampaignDetail } from "../pages/agency/Campaigns.jsx";
import CreatorAgency from "../pages/creator/Agency.jsx";
import CreatorHome from "../pages/creator/Home.jsx";
import Invites from "../pages/creator/Invites.jsx";
import Network from "../pages/creator/Network.jsx";
import Profile from "../pages/creator/Profile.jsx";
import CreatorTeam from "../pages/creator/Team.jsx";
import Activity from "../pages/creator/Activity.jsx";
import Earnings from "../pages/creator/Earnings.jsx";
import AuditPage from "../features/company/AuditPage.jsx";
import SettingsPage from "../features/company/SettingsPage.jsx";

const FindWork = lazy(() => import("../pages/creator/FindWork.jsx"));
const Inbox = lazy(() => import("../pages/shared/Inbox.jsx"));
const AgencyInbox = lazy(() => import("../pages/agency/Inbox.jsx"));

const B = ({ keys, name, children }) => <Gate persona="brand" keys={keys} name={name}>{children}</Gate>;
const A = ({ keys, name, children }) => <Gate persona="agency" keys={keys} name={name}>{children}</Gate>;
const C = ({ keys, name, ownerOnly, children }) => <Gate persona="creator" keys={keys} ownerOnly={ownerOnly} name={name}>{children}</Gate>;

const FindWorkFallback = () => (
  <div className="mx-auto max-w-[680px] space-y-4 pt-3" aria-busy="true">
    <div className="fw-shimmer h-11 rounded-xl" /><div className="fw-shimmer h-10 rounded-xl" />
    {[0, 1].map((i) => <div key={i} className="fw-shimmer h-96 rounded-2xl" />)}
  </div>
);
const InboxFallback = () => <p className="p-6">Loading inbox…</p>;

function BrandRoutes() {
  return (
    <Routes>
      <Route path="/brand" element={<Navigate to="/brand/dashboard" replace />} />
      <Route path="/brand/dashboard" element={<BrandHome />} />
      <Route path="/brand/discover" element={<B keys={[ORG.discover]} name="Discover Creators"><Discover /></B>} />
      <Route path="/brand/briefs" element={<B keys={[ORG.briefs]} name="Briefs"><BriefList /></B>} />
      <Route path="/brand/briefs/:id" element={<B keys={[ORG.briefs]} name="Briefs"><BriefDetail /></B>} />
      <Route path="/brand/events" element={<B keys={[ORG.events]} name="Events"><EventList /></B>} />
      <Route path="/brand/events/:id" element={<B keys={[ORG.events]} name="Events"><EventDetail /></B>} />
      <Route path="/brand/roster" element={<B keys={[ORG.roster]} name="Roster"><Roster /></B>} />
      <Route path="/brand/deals" element={<Deals />} />
      <Route path="/brand/deals/:id" element={<DealWorkspace />} />
      <Route path="/brand/deals/:id/dispute" element={<B keys={[ORG.disputeDetails]} name="Disputes"><DisputeRoom /></B>} />
      <Route path="/brand/inbox/:threadId?" element={<Suspense fallback={<InboxFallback />}><Inbox side="brand" /></Suspense>} />
      <Route path="/brand/calendar" element={<Calendar />} />
      <Route path="/brand/portfolio" element={<Portfolio />} />
      <Route path="/brand/approvals" element={<B keys={[ORG.approvals]} name="Approvals"><Approvals /></B>} />
      <Route path="/brand/agencies" element={<B keys={BRAND_AGENCY_KEYS} name="Agencies"><BrandAgencies /></B>} />
      <Route path="/brand/team" element={<B keys={[ORG.team, ORG.roles]} name="Team & Access"><Team /></B>} />
      <Route path="/brand/audit" element={<B keys={["org.audit.own.view", "org.audit.activity.view", "org.audit.money.view", "org.audit.security.view"]} name="Audit log"><AuditPage /></B>} />
      <Route path="/brand/settings" element={<B keys={["org.settings.general.view"]} name="Settings"><SettingsPage /></B>} />
      <Route path="*" element={<Navigate to="/brand/dashboard" replace />} />
    </Routes>
  );
}

function AgencyRoutes() {
  return (
    <Routes>
      <Route path="/agency" element={<Navigate to="/agency/dashboard" replace />} />
      <Route path="/agency/dashboard" element={<A keys={["org.dashboard.home.view"]} name="Dashboard"><AgencyDashboard /></A>} />
      <Route path="/agency/find-creators" element={<A keys={["org.talent.creators.search"]} name="Find Creators"><AgencyFindCreators /></A>} />
      <Route path="/agency/talent" element={<A keys={["org.talent.roster.view", "org.talent.requests.view"]} name="Talent"><AgencyTalent /></A>} />
      <Route path="/agency/talent/:creatorId" element={<A keys={["org.talent.roster.view", "org.talent.requests.view"]} name="Talent"><AgencyTalentDetail /></A>} />
      <Route path="/agency/opportunities" element={<A keys={["org.opportunities.briefs.view"]} name="Opportunities"><AgencyOpportunities /></A>} />
      <Route path="/agency/brands" element={<A keys={["org.brands.directory.view"]} name="Brands"><AgencyBrands /></A>} />
      <Route path="/agency/campaigns" element={<A keys={["org.pitches.list.view", "org.campaigns.list.view"]} name="Pitches & Campaigns"><AgencyCampaigns /></A>} />
      <Route path="/agency/campaigns/:id" element={<A keys={["org.campaigns.list.view"]} name="Campaigns"><AgencyCampaignDetail /></A>} />
      <Route path="/agency/inbox/:threadId?" element={<Suspense fallback={<InboxFallback />}><AgencyInbox /></Suspense>} />
      <Route path="/agency/team" element={<A keys={[ORG.team, ORG.roles]} name="Team & Access"><Team /></A>} />
      <Route path="/agency/branches" element={<A keys={["org.branches.list.view"]} name="Branches"><Team initialTab="branches" /></A>} />
      <Route path="/agency/portfolio" element={<A keys={["org.portfolio.draft.view", "org.portfolio.basics.edit"]} name="Agency Portfolio"><Portfolio /></A>} />
      <Route path="*" element={<Navigate to="/agency/dashboard" replace />} />
    </Routes>
  );
}

function CreatorRoutes() {
  return (
    <Routes>
      <Route path="/creator" element={<Navigate to="/creator/dashboard" replace />} />
      <Route path="/creator/dashboard" element={<CreatorHome />} />
      <Route path="/creator/find-work/*" element={<C keys={[CREATOR.briefs]} name="Find Work"><Suspense fallback={<FindWorkFallback />}><FindWork /></Suspense></C>} />
      <Route path="/creator/invites" element={<C keys={[CREATOR.invites]} name="Invites & Applications"><Invites /></C>} />
      <Route path="/creator/network" element={<C keys={[CREATOR.network]} name="Network"><Network /></C>} />
      <Route path="/creator/inbox/:threadId?" element={<Suspense fallback={<InboxFallback />}><Inbox side="creator" /></Suspense>} />
      <Route path="/creator/deals" element={<Deals />} />
      <Route path="/creator/deals/:id" element={<DealWorkspace />} />
      <Route path="/creator/calendar" element={<Calendar />} />
      <Route path="/creator/profile" element={<C keys={[CREATOR.profile]} name="Profile"><Profile /></C>} />
      <Route path="/creator/team" element={<C ownerOnly name="Team & Manager"><CreatorTeam /></C>} />
      <Route path="/creator/agency" element={<C ownerOnly name="Agency"><CreatorAgency /></C>} />
      <Route path="/creator/earnings" element={<C keys={[CREATOR.earnings]} name="Earnings"><Earnings /></C>} />
      <Route path="/creator/activity" element={<Activity />} />
      <Route path="*" element={<Navigate to="/creator/dashboard" replace />} />
    </Routes>
  );
}

export default function PersonaRoutes({ persona }) {
  if (persona === "brand") return <BrandRoutes />;
  if (persona === "agency") return <AgencyRoutes />;
  return <CreatorRoutes />;
}
