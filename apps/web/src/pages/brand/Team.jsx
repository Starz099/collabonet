import { useCallback, useMemo, useState } from "react";
import { useApp } from "../../store.jsx";
import { api } from "../../features/messaging/api.js";
import { fmtDate } from "../../lib/data.js";
import { canAny } from "../../lib/perms.js";
import RoleBuilder from "../../features/team/RoleBuilder.jsx";
import Members from "../../features/team/Members.jsx";
import AddEmployee from "../../features/team/AddEmployee.jsx";
import Branches from "../../features/team/Branches.jsx";
import Budgets from "../../features/team/Budgets.jsx";
import Reassignments from "../../features/team/Reassignments.jsx";
import { ErrorState, NoAccess, Skeleton, useResource } from "../../features/team/common.jsx";
import { staffRow } from "../../features/team/model.js";
import { Card, Empty, PageHeader, Tabs } from "../../components/ui.jsx";

// Team & Access (flow v3, 21.1). Everything shown comes from the API; controls follow /me permissions.
export default function Team() {
  const { state, session, reload } = useApp();
  const orgId = session.orgId;
  const [tab, setTab] = useState("members");
  const [adding, setAdding] = useState(false);
  const [archivedBranches, setArchivedBranches] = useState(false);
  const can = (keys) => canAny(session, keys);
  const canMembers = can(["org.team.members.view"]);
  const canRoles = can(["org.team.roles.view"]);

  const team = useResource(() => (canMembers ? api(`/organizations/${orgId}/team`) : Promise.resolve({ members: [] })), [orgId, canMembers]);
  const branchRes = useResource(() => api(`/organizations/${orgId}/branches?include_archived=true`), [orgId]);
  const roleRes = useResource(() => (canRoles ? api(`/organizations/${orgId}/roles`) : Promise.resolve({ roles: [] })), [orgId, canRoles]);
  const org = useResource(() => api(`/organizations/${orgId}/membership`).then((m) => m.organization), [orgId]);

  const members = useMemo(() => (team.data?.members || []).map(staffRow), [team.data]);
  const allBranches = branchRes.data?.branches || [];
  const activeBranches = allBranches.filter((b) => b.status === "active");
  const roles = roleRes.data?.roles || [];
  const refresh = useCallback(async () => { await Promise.all([team.retry(), branchRes.retry(), reload()]); }, [team.retry, branchRes.retry, reload]); // eslint-disable-line react-hooks/exhaustive-deps
  const rules = [
    org.data?.claim_lock_minutes != null && ["Soft claim lock", `${org.data.claim_lock_minutes} minutes`],
    org.data?.decline_cooldown_days != null && ["Cooldown after a decline", `${org.data.decline_cooldown_days} days`],
  ].filter(Boolean);

  const tabs = [
    { key: "members", label: "Members", count: team.data ? members.filter((m) => m.status !== "removed").length : undefined, disabled: !canMembers },
    { key: "roles", label: "Roles", disabled: !canRoles },
    { key: "branches", label: "Branches", count: branchRes.data ? activeBranches.length : undefined },
    { key: "budgets", label: "Budgets", disabled: !can(["org.branches.budgets.view", "org.branches.budgets.set"]) },
    { key: "reassignments", label: "Reassignments", count: team.data?.reassignments?.length || undefined, disabled: !can(["org.team.reassignment.decide"]) },
    { key: "audit", label: "Activity", disabled: !can(["org.audit.activity.view"]) },
    ...(rules.length ? [{ key: "rules", label: "Outreach rules" }] : []),
  ];

  return (
    <>
      <PageHeader title="Team & Access" sub="People, branches, roles and budgets. Nobody can grant a permission they do not hold or change their own access." />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />

      {tab === "members" && (!canMembers ? <NoAccess text="Your role cannot see the team." />
        : team.loading && !team.data ? <Skeleton />
          : team.error ? <ErrorState what="the team" error={team.error} onRetry={team.retry} />
            : <Members session={session} members={members} branches={allBranches} roles={roles} currency={org.data?.base_currency || ""} onChanged={refresh} onAdd={() => setAdding(true)} />)}

      {tab === "roles" && <RoleBuilder />}

      {tab === "branches" && (branchRes.loading && !branchRes.data ? <Skeleton rows={3} />
        : branchRes.error ? <ErrorState what="branches" error={branchRes.error} onRetry={branchRes.retry} />
          : <Branches session={session} branches={allBranches} includeArchived={archivedBranches} setIncludeArchived={setArchivedBranches} onChanged={refresh} />)}

      {tab === "budgets" && <Budgets session={session} branches={allBranches} />}

      {tab === "reassignments" && <Reassignments session={session} members={members} onChanged={refresh} />}

      {tab === "audit" && (!state.audit.length ? <Empty title="No activity yet" text="Changes to people, roles, branches and budgets are logged here." /> : (
        <Card className="divide-y divide-line">
          {state.audit.map((a) => (
            <div key={a.id} className="px-5 py-3 text-sm"><p><b>{a.actor}</b> <span className="text-muted">({a.role}{a.onBehalfOf ? `, on behalf of ${a.onBehalfOf}` : ""})</span> {a.text}</p><p className="text-xs text-faint">{fmtDate(a.t)}{a.dealId ? ` · ${a.dealId}` : ""}</p></div>
          ))}
        </Card>
      ))}

      {tab === "rules" && (
        <Card className="divide-y divide-line px-5">
          {rules.map(([l, v]) => <div key={l} className="flex items-center justify-between py-3 text-sm"><span className="text-muted">{l}</span><span className="font-medium">{v}</span></div>)}
        </Card>
      )}

      {adding && <AddEmployee session={session} branches={activeBranches} roles={roles} canListRoles={canRoles}
        onClose={() => setAdding(false)} onCreated={refresh}
        onCreateRole={canRoles && can(["org.team.roles.create"]) ? () => { setAdding(false); setTab("roles"); } : null} />}
    </>
  );
}
