import { lazy, Suspense, useEffect } from "react";
import { useApp } from "../../store.jsx";
import { useAuth } from "../../features/account/AuthContext.jsx";
import { agencyInboxWorkspaces, personaOf } from "../../features/account/access.js";

const Inbox = lazy(() => import("../shared/Inbox.jsx"));

// /agency/inbox/:threadId?  Lists only threads of the active agency workspace.
export default function AgencyInbox() {
  const auth = useAuth();
  const { workspace, setSide } = useApp();
  useEffect(() => { setSide("agency"); }, [setSide]);
  const allowed = agencyInboxWorkspaces(auth.account);
  const active = workspace && personaOf(workspace) === "agency" ? allowed.find((w) => w.id === workspace.id) : null;
  const id = (active || allowed[0])?.id;
  return <Suspense fallback={<p className="p-6">Loading inbox…</p>}><Inbox side="agency" workspaceId={id} /></Suspense>;
}
