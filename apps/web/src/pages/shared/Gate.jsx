import { Lock } from "lucide-react";
import { useApp } from "../../store.jsx";
import { canAny } from "../../lib/perms.js";
import { Card, PageHeader } from "../../components/ui.jsx";
import { RequestAccess } from "../../features/creator-team/ManagerView.jsx";
import { lockedFor } from "../../features/creator-team/model.js";

// Route guard backed by the server's effective permissions. The API still checks every action.
export function Gate({ persona, keys, ownerOnly, name, children }) {
  const { session, state } = useApp();
  if (!session) return null;
  const allowed = !keys?.length || canAny(session, keys);
  if ((persona === "brand" || persona === "agency") && !allowed) {
    return (
      <>
        <PageHeader title={name} />
        <Card className="p-8 text-center">
          <Lock className="mx-auto mb-3 text-faint" size={22} />
          <p className="font-medium">Not part of your role</p>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted">{session.workspace?.role || "Your role"} does not include {name}. Ask an administrator to grant the matching permission.</p>
        </Card>
      </>
    );
  }
  if (persona === "creator" && session.isManager && (ownerOnly || !allowed)) {
    return (
      <>
        <PageHeader title={name} />
        <Card className="p-8 text-center">
          <Lock className="mx-auto mb-3 text-faint" size={22} />
          <p className="font-medium">Locked for your scope</p>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted">
            {ownerOnly ? "Payout, identity, security, dispute decisions and managers are creator-only. They are never shared with a manager." : `${name} is not in your manager role. Ask the creator to update your role.`} The server checks the same permission.
          </p>
          {!ownerOnly && <div className="mt-4 flex justify-center"><RequestAccess item={lockedFor(state.managerContext?.locked, keys)} /></div>}
        </Card>
      </>
    );
  }
  return children;
}