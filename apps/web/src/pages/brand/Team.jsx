import { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { useApp } from "../../store.jsx";
import { api } from "../../features/messaging/api.js";
import { roleStepUp } from "../../features/account/step-up.js";
import { ORG, fmtDate } from "../../lib/data.js";
import { canAny } from "../../lib/perms.js";
import RoleBuilder from "../../features/team/RoleBuilder.jsx";
import { Avatar, Button, Card, Chip, Field, Input, Modal, PageHeader, Select, Tabs } from "../../components/ui.jsx";

const isEmail = (s) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s.trim());

export default function Team() {
  const { state, session, act, reload } = useApp();
  const p = session.person;
  const [tab, setTab] = useState("members");
  const [roles, setRoles] = useState([]);
  const [branches, setBranches] = useState([]);
  const [editing, setEditing] = useState(null);
  const [roleDraft, setRoleDraft] = useState({});
  const [add, setAdd] = useState(false);
  const [invite, setInvite] = useState({ email: "", role_id: "", branch_id: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const members = state.members;

  useEffect(() => {
    api(`/organizations/${session.orgId}/roles`).then((r) => setRoles(r.roles)).catch((e) => setError(e.message));
    api(`/organizations/${session.orgId}/membership`).then((m) => setBranches(m.organization?.branches || [])).catch(() => setBranches([]));
  }, [session.orgId, state.members.length]);

  const openRoles = async (member) => {
    setError("");
    const effective = await api(`/organizations/${session.orgId}/members/${member.id}/effective`);
    const draft = {};
    for (const role of roles) draft[role.id] = { checked: false, branch_id: "", valid_until: "" };
    for (const role of effective.roles) draft[role.id] = { checked: true, branch_id: role.branch_id || "", valid_until: role.valid_until || "" };
    setRoleDraft(draft);
    setEditing(member);
  };

  const saveRoles = async () => {
    setBusy(true); setError("");
    try {
      const step = await roleStepUp(editing.id, "org_member");
      const assignments = Object.entries(roleDraft).filter(([, v]) => v.checked).map(([role_id, v]) => ({
        role_id, branch_id: v.branch_id || null, valid_until: v.valid_until || null,
      }));
      await api(`/organizations/${session.orgId}/members/${editing.id}/roles`, "PUT", {
        roles: assignments, step_up_event_id: step,
      });
      setEditing(null);
      await reload();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  const sendInvite = async () => {
    setBusy(true); setError("");
    try {
      const step = await roleStepUp(session.orgId);
      await api(`/organizations/${session.orgId}/team/invites`, "POST", {
        email: invite.email.trim(), role_id: invite.role_id, branch_id: invite.branch_id || null,
        step_up_event_id: step,
      });
      setAdd(false);
      setInvite({ email: "", role_id: "", branch_id: "" });
      await reload();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="Team & Access" sub="People, custom roles and the audit log. Nobody can grant a permission they do not hold or change their own roles."
        actions={canAny(session, ["org.team.staff.create"]) && <Button onClick={() => setAdd(true)}><UserPlus size={15} />Add member</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: "members", label: "Members", count: members.length },
        { key: "roles", label: "Roles & permissions" },
        { key: "limits", label: "Limits & flags" },
        { key: "rules", label: "Outreach rules" },
        { key: "audit", label: "Audit log", disabled: !canAny(session, ["org.audit.activity.view"]) },
      ]} />
      {error && <p className="mt-3 text-sm text-bad">{error}</p>}

      {tab === "members" && (
        <Card className="divide-y divide-line">
          {members.map((m) => (
            <div key={m.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
              <Avatar name={m.name} />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{m.name} {m.isOwner && <Chip tone="accent">Owner</Chip>}</p>
                <p className="text-xs text-muted">{m.roles?.length ? m.roles.map((r) => r.name).join(" + ") : m.role} · {m.branch}</p>
              </div>
              <Chip tone={m.status === "active" ? "ok" : m.status === "invited" ? "info" : "bad"}>{m.status}</Chip>
              <Button size="sm" variant="secondary" disabled={m.status !== "active" || m.isOwner}
                onClick={() => openRoles(m)}>Roles</Button>
              <Button size="sm" variant="ghost" disabled={m.status !== "active" || m.isOwner}
                onClick={() => act("TEAM_OFFBOARD", { memberId: m.id })}>Offboard</Button>
            </div>
          ))}
          <p className="px-5 py-3 text-xs text-muted">Every role assignment is checked against the assigner's own permissions. Assignments can end on a date, and role changes require a fresh verification.</p>
        </Card>
      )}

      {tab === "roles" && <RoleBuilder />}

      {tab === "limits" && (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="px-5 py-3 font-medium">Person</th><th className="px-3 py-3 font-medium">Role</th><th className="px-3 py-3 font-medium">Branch</th><th className="px-3 py-3 font-medium">Status</th></tr></thead>
            <tbody className="divide-y divide-line">
              {members.map((m) => <tr key={m.id}><td className="px-5 py-2.5"><p className="font-medium">{m.name}</p></td><td className="px-3 py-2.5">{m.role}</td><td className="px-3 py-2.5">{m.branch}</td><td className="px-3 py-2.5">{m.status}</td></tr>)}
            </tbody>
          </table>
          <p className="border-t border-line px-5 py-3 text-xs text-muted">Limits and flags are personal authority on top of roles. They are set through the authority API.</p>
        </Card>
      )}

      {tab === "rules" && (
        <Card className="divide-y divide-line px-5">
          {[["Soft claim lock", `${ORG.claimMinutes} minutes`], ["Cooldown after a decline", `${ORG.cooldownDays} days`], ["Handoff request escalates after", "24 hours: Branch Manager, then Brand Manager"], ["Owner inactive", "Warning on day 5, released on day 7"], ["Previous owner stays preferred contact", "90 days, as a soft hint"]].map(([l, v]) => (
            <div key={l} className="flex items-center justify-between py-3 text-sm"><span className="text-muted">{l}</span><span className="font-medium">{v}</span></div>
          ))}
        </Card>
      )}

      {tab === "audit" && (
        <Card className="divide-y divide-line">
          {state.audit.map((a) => (
            <div key={a.id} className="px-5 py-3 text-sm"><p><b>{a.actor}</b> <span className="text-muted">({a.role}{a.onBehalfOf ? `, on behalf of ${a.onBehalfOf}` : ""})</span> {a.text}</p><p className="text-xs text-faint">{fmtDate(a.t)}{a.dealId ? ` · ${a.dealId}` : ""} · Web</p></div>
          ))}
        </Card>
      )}

      <Modal open={add} onClose={() => setAdd(false)} title="Add a member"
        footer={<><Button variant="secondary" onClick={() => setAdd(false)}>Cancel</Button><Button disabled={!isEmail(invite.email) || !invite.role_id || busy} onClick={sendInvite}>Send invite</Button></>}>
        <div className="space-y-3">
          <Field label="Work email"><Input type="email" autoComplete="off" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} placeholder="name@company.com" /></Field>
          <Field label="Role"><Select value={invite.role_id} onChange={(e) => setInvite({ ...invite, role_id: e.target.value })}>
            <option value="">Choose a role…</option>
            {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </Select></Field>
          <Field label="Branch"><Select value={invite.branch_id} onChange={(e) => setInvite({ ...invite, branch_id: e.target.value })}>
            <option value="">All branches</option>
            {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </Select></Field>
        </div>
      </Modal>

      <Modal open={!!editing} onClose={() => setEditing(null)} title={`Roles for ${editing?.name || ""}`} wide
        footer={<><Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button><Button disabled={busy} onClick={saveRoles}>{busy ? "Saving…" : "Save roles"}</Button></>}>
        <div className="space-y-3">
          <p className="text-sm text-muted">A person can hold several roles. Each assignment can have its own branch and end date.</p>
          {roles.map((role) => {
            const value = roleDraft[role.id] || { checked: false, branch_id: "", valid_until: "" };
            return (
              <div key={role.id} className="grid items-center gap-2 rounded-lg border border-line p-3 sm:grid-cols-[1fr_160px_180px]">
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={value.checked} onChange={(e) => setRoleDraft({ ...roleDraft, [role.id]: { ...value, checked: e.target.checked } })} />{role.name}<span className="text-xs text-faint">{role.permissions.length} permissions</span></label>
                <Input type="date" value={value.valid_until ? value.valid_until.slice(0, 10) : ""} onChange={(e) => setRoleDraft({ ...roleDraft, [role.id]: { ...value, valid_until: e.target.value ? new Date(e.target.value + "T23:59:59Z").toISOString() : "" } })} />
                <Select value={value.branch_id} onChange={(e) => setRoleDraft({ ...roleDraft, [role.id]: { ...value, branch_id: e.target.value } })}>
                  <option value="">All branches</option>
                  {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                </Select>
              </div>
            );
          })}
        </div>
      </Modal>
    </>
  );
}