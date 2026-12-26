import { useEffect } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Landing from "./pages/Landing.jsx";
import Shell from "./components/Shell.jsx";
import AccountPage from "./features/account/AccountPage.jsx";
import { useAuth } from "./features/account/AuthContext.jsx";
import { routeDecision, personasOf, personaOf } from "./features/account/access.js";
import { useApp } from "./store.jsx";

// Signed in (a Neon account, or a seeded persona in local demo mode) with a workspace on this side:
// load that workspace from the API and render the shell. The API enforces every permission again.
//
// The persona's own pages are no longer children of this route: the shell owns
// a tab for each open view and mounts the route subtree inside it (see
// components/tabs/TabHost.jsx). This route therefore matches the whole persona
// subtree with "/*" and keeps the shell mounted across in-tab navigation.
function RequirePersona({ persona }) {
  const loc = useLocation();
  const auth = useAuth();
  const app = useApp();
  const { setSide } = app;
  useEffect(() => { setSide(persona); }, [persona, setSide]);
  if (auth.status === "loading") return <p className="p-6">Checking account…</p>;
  if (auth.status !== "ready") return <Navigate to={"/start?next=" + encodeURIComponent(loc.pathname)} replace />;
  if (!personasOf(auth.account).includes(persona)) return <Navigate to="/workspace" replace />;
  const workspace = auth.account.workspaces.find((w) => personaOf(w) === persona);
  if (workspace && !workspace.owner && !(workspace.effective || []).length) return <div className="p-8"><h1 className="text-xl font-semibold">No access yet</h1><p className="mt-2">Your membership in {workspace.name} has no roles. Ask an administrator to assign a role. You can still open the workspace, but every action is denied.</p><Link className="mt-4 inline-block text-accent" to="/workspace">Back to workspaces</Link></div>;
  const section = loc.pathname.split("/")[2] || "";
  const decision = routeDecision(auth.account, persona, section === "dashboard" ? "" : section);
  if (decision === "denied") return <div className="p-8"><h1 className="text-xl font-semibold">Access denied</h1><p className="mt-2">Your role does not include this part of the workspace.</p><Link className="mt-4 inline-block text-accent" to={`/${persona}/dashboard`}>Back to the dashboard</Link></div>;
  if (app.status === "error" && !app.ready) return <div className="p-8"><h1 className="text-xl font-semibold">Could not load the workspace</h1><p className="mt-2 text-sm text-muted">{app.error}</p><button className="mt-4 rounded bg-ink px-3 py-2 text-white" onClick={app.reload}>Retry</button></div>;
  if (!app.ready || !app.session || app.session.persona !== persona) return <p className="p-6">Loading workspace…</p>;
  return <Shell />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/start" element={<AccountPage />} />
      <Route path="/workspace" element={<AccountPage workspace />} />
      <Route path="/demo" element={<Navigate to="/start" replace />} />
      <Route path="/messages/:threadId?" element={<Navigate to="/workspace" replace />} />

      <Route path="/brand/*" element={<RequirePersona persona="brand" />} />
      <Route path="/agency/*" element={<RequirePersona persona="agency" />} />
      <Route path="/creator/*" element={<RequirePersona persona="creator" />} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
