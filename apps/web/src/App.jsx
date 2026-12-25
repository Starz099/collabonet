import { lazy, Suspense } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Landing from "./pages/Landing.jsx";
import Shell from "./components/Shell.jsx";
import AccountPage from "./features/account/AccountPage.jsx";
import {useAuth} from "./features/account/AuthContext.jsx";
import {routeDecision} from "./features/account/access.js";
import { Gate } from "./pages/shared/Gate.jsx";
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
import {demoMode} from "./auth.js";
import {useApp} from "./store.jsx";
import { LiveDiscovery, LiveProfile } from "./features/creators/LiveCreators.jsx";



const Inbox = lazy(() => import("./pages/shared/Inbox.jsx"));

const ROLES_ALL = ["owner", "brand_manager", "branch_manager", "marketing", "viewer"];

function RequirePersona({ persona }) {
  const loc = useLocation();
  const auth=useAuth();
  const app=useApp();
  if(demoMode){
    if(!app.session||app.session.persona!==persona)return <Navigate to={"/start?next="+encodeURIComponent(loc.pathname)} replace/>;
    return <Shell/>;
  }
  if(auth.status==="loading")return <p className="p-6">Checking account…</p>;
  if(auth.status!=="ready")return <Navigate to={"/start?next="+encodeURIComponent(loc.pathname)} replace/>;
  const section=loc.pathname.split("/")[2]||"";
  const decision=routeDecision(auth.account,persona,section==="dashboard"?"":section);
  if(decision==="workspace")return <Navigate to="/workspace" replace/>;
  if(decision==="allowed" && persona==="brand" && section==="discover")return <LiveDiscovery/>;
  if(decision==="allowed" && persona==="creator" && section==="profile")return <LiveProfile/>;
  return <div className="p-8"><h1 className="text-xl font-semibold">{decision==="denied"?"Access denied":"This module is not connected to the live API"}</h1><p className="mt-2">{decision==="denied"?"Your account does not have permission to access this workspace.":"This feature has no authenticated API yet, so it is unavailable to real accounts."}</p><Link className="mt-4 inline-block text-accent" to="/workspace">Back to your workspaces</Link></div>;
}

const B = ({ roles, name, children }) => <Gate persona="brand" roles={roles} name={name}>{children}</Gate>;
const C = ({ min, name, creatorOnly, children }) => <Gate persona="creator" min={min} creatorOnly={creatorOnly} name={name}>{children}</Gate>;

function DemoInboxRedirect(){
  const {session}=useApp();
  return <Navigate replace to={session?.persona==="creator"?"/creator/dashboard":"/brand/dashboard"}/>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/start" element={<AccountPage />} />
      <Route path="/workspace" element={<AccountPage workspace />} />
      <Route path="/demo" element={<Navigate to="/start" replace />} />
      <Route path="/messages/:threadId?" element={demoMode?<DemoInboxRedirect/>:<Suspense fallback={<p>Loading inbox…</p>}><Inbox /></Suspense>} />
      <Route path="/brand/inbox/:threadId?" element={demoMode?<DemoInboxRedirect/>:<Suspense fallback={<p>Loading inbox…</p>}><Inbox side="brand" /></Suspense>} />
      <Route path="/creator/inbox/:threadId?" element={demoMode?<DemoInboxRedirect/>:<Suspense fallback={<p>Loading inbox…</p>}><Inbox side="creator" /></Suspense>} />

      <Route path="/brand" element={<RequirePersona persona="brand" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<BrandHome />} />
        <Route path="discover" element={<B roles={ROLES_ALL} name="Discover Creators"><Discover /></B>} />
        <Route path="briefs" element={<B roles={ROLES_ALL} name="Briefs"><BriefList /></B>} />
        <Route path="briefs/:id" element={<B roles={ROLES_ALL} name="Briefs"><BriefDetail /></B>} />
        <Route path="events" element={<B roles={ROLES_ALL} name="Events"><EventList /></B>} />
        <Route path="events/:id" element={<B roles={ROLES_ALL} name="Events"><EventDetail /></B>} />
        <Route path="roster" element={<B roles={ROLES_ALL} name="Roster"><Roster /></B>} />
        <Route path="deals" element={<Deals />} />
        <Route path="deals/:id" element={<DealWorkspace />} />
        <Route path="calendar" element={<Calendar />} />
        <Route path="portfolio" element={<Portfolio />} />
        <Route path="approvals" element={<B roles={["owner", "brand_manager", "branch_manager", "finance"]} name="Approvals"><Approvals /></B>} />
        <Route path="team" element={<B roles={["owner", "brand_manager", "branch_manager"]} name="Team & Access"><Team /></B>} />
      </Route>

      <Route path="/creator" element={<RequirePersona persona="creator" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<CreatorHome />} />
        <Route path="find-work" element={<C min={2} name="Find Work"><FindWork /></C>} />
        <Route path="invites" element={<C min={1} name="Invites & Applications"><Invites /></C>} />
        <Route path="network" element={<C min={3} name="Network"><Network /></C>} />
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
