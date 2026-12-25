import { lazy, Suspense, useEffect } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Landing from "./pages/Landing.jsx";
import Shell from "./components/Shell.jsx";
import AccountPage from "./features/account/AccountPage.jsx";
import {useAuth} from "./features/account/AuthContext.jsx";
import {routeDecision} from "./features/account/access.js";
import { ORG, CREATOR } from "./lib/perms.js";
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
import {useApp} from "./store.jsx";



const Inbox = lazy(() => import("./pages/shared/Inbox.jsx"));

// Signed in (a Neon account, or a seeded persona in local demo mode) with a workspace on this side:
// load that workspace from the API and render the shell. The API enforces every permission again.
function RequirePersona({ persona }) {
  const loc = useLocation();
  const auth=useAuth();
  const app=useApp();
  const {setSide}=app;
  useEffect(()=>{setSide(persona);},[persona,setSide]);
  if(auth.status==="loading")return <p className="p-6">Checking account…</p>;
  if(auth.status!=="ready")return <Navigate to={"/start?next="+encodeURIComponent(loc.pathname)} replace/>;
  if(!auth.account.sides?.includes(persona))return <Navigate to="/workspace" replace/>;
  const workspace=auth.account.workspaces.find(w=>w.side===persona);
  if(workspace&&!workspace.owner&&!(workspace.effective||[]).length)return <div className="p-8"><h1 className="text-xl font-semibold">No access yet</h1><p className="mt-2">Your membership in {workspace.name} has no roles. Ask an administrator to assign a role. You can still open the workspace, but every action is denied.</p><Link className="mt-4 inline-block text-accent" to="/workspace">Back to workspaces</Link></div>;
  const section=loc.pathname.split("/")[2]||"";
  const decision=routeDecision(auth.account,persona,section==="dashboard"?"":section);
  if(decision==="denied")return <div className="p-8"><h1 className="text-xl font-semibold">Access denied</h1><p className="mt-2">Your role does not include this part of the workspace.</p><Link className="mt-4 inline-block text-accent" to={`/${persona}/dashboard`}>Back to the dashboard</Link></div>;
  if(app.status==="error"&&!app.ready)return <div className="p-8"><h1 className="text-xl font-semibold">Could not load the workspace</h1><p className="mt-2 text-sm text-muted">{app.error}</p><button className="mt-4 rounded bg-ink px-3 py-2 text-white" onClick={app.reload}>Retry</button></div>;
  if(!app.ready||!app.session||app.session.persona!==persona)return <p className="p-6">Loading workspace…</p>;
  return <Shell/>;
}

const B = ({ keys, name, children }) => <Gate persona="brand" keys={keys} name={name}>{children}</Gate>;
const C = ({ keys, name, ownerOnly, children }) => <Gate persona="creator" keys={keys} ownerOnly={ownerOnly} name={name}>{children}</Gate>;

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/start" element={<AccountPage />} />
      <Route path="/workspace" element={<AccountPage workspace />} />
      <Route path="/demo" element={<Navigate to="/start" replace />} />
      <Route path="/messages/:threadId?" element={<Suspense fallback={<p>Loading inbox…</p>}><Inbox /></Suspense>} />
      <Route path="/brand/inbox/:threadId?" element={<Suspense fallback={<p>Loading inbox…</p>}><Inbox side="brand" /></Suspense>} />
      <Route path="/creator/inbox/:threadId?" element={<Suspense fallback={<p>Loading inbox…</p>}><Inbox side="creator" /></Suspense>} />

      <Route path="/brand" element={<RequirePersona persona="brand" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<BrandHome />} />
        <Route path="discover" element={<B keys={[ORG.discover]} name="Discover Creators"><Discover /></B>} />
        <Route path="briefs" element={<B keys={[ORG.briefs]} name="Briefs"><BriefList /></B>} />
        <Route path="briefs/:id" element={<B keys={[ORG.briefs]} name="Briefs"><BriefDetail /></B>} />
        <Route path="events" element={<B keys={[ORG.events]} name="Events"><EventList /></B>} />
        <Route path="events/:id" element={<B keys={[ORG.events]} name="Events"><EventDetail /></B>} />
        <Route path="roster" element={<B keys={[ORG.roster, ORG.outreachStatus]} name="Roster"><Roster /></B>} />
        <Route path="deals" element={<Deals />} />
        <Route path="deals/:id" element={<DealWorkspace />} />
        <Route path="calendar" element={<Calendar />} />
        <Route path="portfolio" element={<Portfolio />} />
        <Route path="approvals" element={<B keys={[ORG.approvals]} name="Approvals"><Approvals /></B>} />
        <Route path="team" element={<B keys={[ORG.team, ORG.roles]} name="Team & Access"><Team /></B>} />
      </Route>

      <Route path="/creator" element={<RequirePersona persona="creator" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<CreatorHome />} />
        <Route path="find-work" element={<C keys={[CREATOR.briefs]} name="Find Work"><FindWork /></C>} />
        <Route path="invites" element={<C keys={[CREATOR.invites]} name="Invites & Applications"><Invites /></C>} />
        <Route path="network" element={<C keys={[CREATOR.network]} name="Network"><Network /></C>} />
        <Route path="deals" element={<Deals />} />
        <Route path="deals/:id" element={<DealWorkspace />} />
        <Route path="calendar" element={<Calendar />} />
        <Route path="profile" element={<C keys={[CREATOR.profile]} name="Profile"><Profile /></C>} />
        <Route path="team" element={<C ownerOnly name="Team & Manager"><CreatorTeam /></C>} />
        <Route path="activity" element={<Activity />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
