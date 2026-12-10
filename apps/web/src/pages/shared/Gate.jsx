import { Lock } from "lucide-react";
import { useApp } from "../../store.jsx";
import { PRESET_INFO, managerEntry, PRESET_RANK } from "../../lib/perms.js";
import { ROLE_LABEL } from "../../lib/data.js";
import { Button, Card, PageHeader } from "../../components/ui.jsx";

// Server-side style route guard: hidden for roles without access (brand), shown as locked with
// "Request access" for managers whose scope is too small (creator side).
export function Gate({ persona, roles, min, creatorOnly, name, children }) {
  const { session, state, act } = useApp();
  if (persona === "brand" && roles && !roles.includes(session.person.role)) {
    return (
      <>
        <PageHeader title={name} />
        <Card className="p-8 text-center">
          <Lock className="mx-auto mb-3 text-faint" size={22} />
          <p className="font-medium">Not part of your role</p>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted">{ROLE_LABEL[session.person.role]} does not have {name}. Navigation shows only what a role grants, and the server denies anything not listed.</p>
        </Card>
      </>
    );
  }
  if (persona === "creator" && session.isManager) {
    const m = managerEntry(state, session);
    const rank = m && m.status === "active" ? PRESET_RANK[m.preset] : 0;
    if (creatorOnly || rank < (min || 0)) {
      return (
        <>
          <PageHeader title={name} />
          <Card className="p-8 text-center">
            <Lock className="mx-auto mb-3 text-faint" size={22} />
            <p className="font-medium">Locked for your scope</p>
            <p className="mx-auto mt-1 max-w-md text-sm text-muted">
              {creatorOnly ? "Payout, identity, security, dispute decisions and managers are creator-only. They are never shared with a manager." : `${name} needs the ${min === 2 ? "Negotiator" : "Operator"} scope or higher. You have ${m ? PRESET_INFO[m.preset].label : "no active"} scope.`}
            </p>
            {!creatorOnly && <Button className="mt-4" variant="secondary" onClick={() => act("ACCESS_REQUEST", { item: name })}>Request access</Button>}
          </Card>
        </>
      );
    }
  }
  return children;
}
