import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useApp } from "./store.jsx";
import Shell from "./components/Shell.jsx";
import Landing from "./pages/Landing.jsx";
import Start from "./pages/Start.jsx";
import { Gate } from "./pages/shared/Gate.jsx";
import Inbox from "./pages/shared/Inbox.jsx";
import Deals from "./pages/shared/Deals.jsx";
import DealWorkspace from "./pages/shared/DealWorkspace.jsx";
import Calendar from "./pages/shared/Calendar.jsx";
import BrandHome from "./pages/brand/Home.jsx";
import Discover from "./pages/brand/Discover.jsx";
import { BriefList, BriefDetail } from "./pages/brand/Briefs.jsx";
import { EventList, EventDetail } from "./pages/brand/Events.jsx";
import Roster from "./pages/brand/Roster.jsx";
import Approvals from "./pages/brand/Approvals.jsx";
import Team from "./pages/brand/Team.jsx";
import Portfolio from "./pages/brand/Portfolio.jsx";
import CreatorHome from "./pages/creator/Home.jsx";
import FindWork from "./pages/creator/FindWork.jsx";
import Invites from "./pages/creator/Invites.jsx";
import Network from "./pages/creator/Network.jsx";
import Profile from "./pages/creator/Profile.jsx";
import CreatorTeam from "./pages/creator/Team.jsx";
import Activity from "./pages/creator/Activity.jsx";

const LiveInbox = lazy(() => import("./features/messaging/LiveInbox.jsx"));

const ROLES_ALL = ["owner", "brand_manager", "branch_manager", "marketing", "viewer"];

function RequirePersona({ persona }) {
  const { session } = useApp();
  const loc = useLocation();
  if (!session) return <Navigate to="/start" state={{ from: loc.pathname }} replace />;
  if (session.persona !== persona) return <Navigate to={session.persona === "brand" ? "/brand" : "/creator"} replace />;
  return <Shell />;
}

const B = ({ roles, name, children }) => <Gate persona="brand" roles={roles} name={name}>{children}</Gate>;
const C = ({ min, name, creatorOnly, children }) => <Gate persona="creator" min={min} creatorOnly={creatorOnly} name={name}>{children}</Gate>;

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/start" element={<Start />} />
      {import.meta.env.VITE_NEON_AUTH_URL && <Route path="/messages/:threadId?" element={<Suspense fallback={<p>Loading inbox…</p>}><LiveInbox /></Suspense>} />}

      <Route path="/brand" element={<RequirePersona persona="brand" />}>
        <Route index element={<BrandHome />} />
        <Route path="discover" element={<B roles={ROLES_ALL} name="Discover Creators"><Discover /></B>} />
        <Route path="briefs" element={<B roles={ROLES_ALL} name="Briefs"><BriefList /></B>} />
        <Route path="briefs/:id" element={<B roles={ROLES_ALL} name="Briefs"><BriefDetail /></B>} />
        <Route path="events" element={<B roles={ROLES_ALL} name="Events"><EventList /></B>} />
        <Route path="events/:id" element={<B roles={ROLES_ALL} name="Events"><EventDetail /></B>} />
        <Route path="roster" element={<B roles={ROLES_ALL} name="Roster"><Roster /></B>} />
        <Route path="inbox" element={<B roles={ROLES_ALL} name="Inbox"><Inbox /></B>} />
        <Route path="inbox/:threadId" element={<B roles={ROLES_ALL} name="Inbox"><Inbox /></B>} />
        <Route path="deals" element={<Deals />} />
        <Route path="deals/:id" element={<DealWorkspace />} />
        <Route path="calendar" element={<Calendar />} />
        <Route path="portfolio" element={<Portfolio />} />
        <Route path="approvals" element={<B roles={["owner", "brand_manager", "branch_manager", "finance"]} name="Approvals"><Approvals /></B>} />
        <Route path="team" element={<B roles={["owner", "brand_manager", "branch_manager"]} name="Team & Access"><Team /></B>} />
      </Route>

      <Route path="/creator" element={<RequirePersona persona="creator" />}>
        <Route index element={<CreatorHome />} />
        <Route path="find-work" element={<C min={2} name="Find Work"><FindWork /></C>} />
        <Route path="invites" element={<C min={1} name="Invites & Applications"><Invites /></C>} />
        <Route path="network" element={<C min={3} name="Network"><Network /></C>} />
        <Route path="inbox" element={<C min={2} name="Inbox"><Inbox /></C>} />
        <Route path="inbox/:threadId" element={<C min={2} name="Inbox"><Inbox /></C>} />
        <Route path="deals" element={<Deals />} />
        <Route path="deals/:id" element={<DealWorkspace />} />
        <Route path="calendar" element={<Calendar />} />
        <Route path="profile" element={<C min={3} name="Profile"><Profile /></C>} />
        <Route path="team" element={<C creatorOnly name="Team & Manager"><CreatorTeam /></C>} />
        <Route path="activity" element={<Activity />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
