import { useState } from "react";
import { UserPlus } from "lucide-react";
import { useApp } from "../../store.jsx";
import { ORG, PEOPLE_LIST, ROLE_LABEL, fmtDate, inr } from "../../lib/data.js";
import { BRAND_MATRIX, authorize, brandCan, brandMay } from "../../lib/perms.js";
import { Avatar, Biometric, Button, Card, CardHead, Chip, Field, Input, Modal, PageHeader, Select, Tabs } from "../../components/ui.jsx";

const PERM_LABEL = {
  manageTeam: "Manage members and roles", setLimits: "Set budgets and limits", editPortfolio: "Edit Company Portfolio", discover: "Discover creators", claimInvite: "Claim and invite",
  draftBrief: "Draft briefs and events", publishBrief: "Publish briefs and events", handleApplications: "Accept or reject applications", chat: "Chat with creators", draftContract: "Draft and send contracts",
  signContract: "Sign contracts", fund: "Place protected hold", approveDeliverable: "Approve deliverables", release: "Release funds", raiseDispute: "Raise a dispute", resolveDispute: "Answer the AI outcome",
  writeReview: "Write the brand review", viewPayments: "View payment amounts", exportData: "Export roster or creator data", viewAudit: "View audit log",
};
const SYMBOL = { y: "Yes", c: "Condition", v: "View", n: "No" };
const TONE = { y: "ok", c: "warn", v: "info", n: "muted" };
const ORG_WIDE = ["owner", "brand_manager"];
const isEmail = (s) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s.trim());

export default function Team() {
  const { state, session, act } = useApp();
  const p = session.person;
  const [tab, setTab] = useState("members");
  const [add, setAdd] = useState(false);
  const [nm, setNm] = useState({ email: "", role: "marketing", branch: p.branch || ORG.branches[0] || "All branches" });
  const [role, setRole] = useState({ name: "", perms: [] });
  const [bio, setBio] = useState(null);
  const members = state.members.filter((m) => p.role !== "branch_manager" || m.branch === p.branch);
  const roleCheck = authorize(state, session, { type: "CUSTOM_ROLE_SAVE" });
  const person = (id) => PEOPLE_LIST.find((x) => x.id === id);
  const audit = state.audit.filter((a) => {
    if (p.role !== "branch_manager") return true;
    const d = state.deals.find((x) => x.id === a.dealId);
    return d && d.branch === p.branch;
  });
  return (
    <>
      <PageHeader title="Team & Access" sub={p.role === "branch_manager" ? `Your branch: ${p.branch}. You manage Marketing and Viewer members here.` : "Branches, members, roles, limits and the audit log."} actions={brandMay(p, "manageTeam") && <Button onClick={() => setAdd(true)}><UserPlus size={15} />Add member</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "members", label: "Members", count: members.length }, { key: "roles", label: "Roles & permissions" }, { key: "limits", label: "Limits & flags" }, { key: "rules", label: "Outreach rules" }, { key: "audit", label: "Audit log", disabled: brandCan(p, "viewAudit") === "n" }]} />

      {tab === "members" && (
        <Card className="divide-y divide-line">
          {members.map((m) => (
            <div key={m.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
              <Avatar name={m.name} />
              <div className="min-w-0 flex-1"><p className="text-sm font-medium">{m.name}</p><p className="text-xs text-muted">{m.branch}{m.invite ? ` · invited${m.invitedBy ? ` by ${m.invitedBy}` : ""}${m.expires ? `, expires ${fmtDate(m.expires)}` : ""}` : ""}</p></div>
              <Chip tone={m.status === "active" ? "ok" : m.status === "invited" ? "info" : "bad"}>{m.status}</Chip>
              <Select className="h-8 w-48 text-[13px]" value={m.customRoleId ? `custom:${m.customRoleId}` : m.role} disabled={m.status !== "active"} onChange={(e) => {
                const v = e.target.value;
                if (v.startsWith("custom:")) setBio({ memberId: m.id, role: "viewer", customRoleId: v.slice(7) }); else setBio({ memberId: m.id, role: v });
              }}>
                {Object.entries(ROLE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                {state.customRoles.map((r) => <option key={r.id} value={`custom:${r.id}`}>{r.name} (custom)</option>)}
              </Select>
              <Button size="sm" variant="ghost" disabled={m.status !== "active" || m.role === "owner"} onClick={() => act("TEAM_OFFBOARD", { memberId: m.id })}>Offboard</Button>
            </div>
          ))}
          <p className="px-5 py-3 text-xs text-muted">Nobody grants above their own role. Only Owners change Owners, and another active Owner must remain. Role changes need 2FA, alert the Owners and are logged. Offboarding suspends the person, ends sessions and queues their engagements for reassignment.</p>
        </Card>
      )}

      {tab === "roles" && (
        <div className="space-y-6">
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="px-5 py-3 font-medium">Action</th>{Object.keys(ROLE_LABEL).map((r) => <th key={r} className="px-3 py-3 font-medium">{ROLE_LABEL[r]}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">
                {Object.keys(BRAND_MATRIX).map((k) => (
                  <tr key={k}><td className="px-5 py-2.5">{PERM_LABEL[k]}</td>{Object.keys(ROLE_LABEL).map((r) => <td key={r} className="px-3 py-2.5"><Chip tone={TONE[BRAND_MATRIX[k][r]]}>{SYMBOL[BRAND_MATRIX[k][r]]}</Chip></td>)}</tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card>
            <CardHead title="Custom roles" sub="Name a role and choose its permissions. Anything not listed is denied by the server." />
            <div className="grid gap-5 p-5 lg:grid-cols-2">
              <div className="space-y-3">
                <Field label="Role name"><Input value={role.name} onChange={(e) => setRole({ ...role, name: e.target.value })} placeholder="Social Lead" /></Field>
                <div className="grid grid-cols-2 gap-x-4 gap-y-1.5">
                  {Object.keys(PERM_LABEL).map((k) => <label key={k} className="flex items-center gap-2 text-[13px]"><input type="checkbox" className="accent-[#0f6b5c]" checked={role.perms.includes(k)} onChange={(e) => setRole({ ...role, perms: e.target.checked ? [...role.perms, k] : role.perms.filter((x) => x !== k) })} />{PERM_LABEL[k]}</label>)}
                </div>
                <Button disabled={!roleCheck.ok} title={roleCheck.ok ? "" : roleCheck.reason} onClick={async () => { if (await act("CUSTOM_ROLE_SAVE", { name: role.name, perms: role.perms })) setRole({ name: "", perms: [] }); }}>Create role</Button>
              </div>
              <ul className="space-y-2">
                {state.customRoles.map((r) => <li key={r.id} className="rounded-lg border border-line p-3"><p className="text-sm font-medium">{r.name}</p>{r.description && <p className="mt-0.5 text-xs text-muted">{r.description}</p>}<p className="mt-1 text-xs text-muted">{r.perms.map((k) => PERM_LABEL[k]).join(", ") || "No permissions"}</p></li>)}
              </ul>
            </div>
          </Card>
        </div>
      )}

      {tab === "limits" && (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-line text-left text-xs text-muted"><th className="px-5 py-3 font-medium">Person</th><th className="px-3 py-3 font-medium">Flags</th><th className="px-3 py-3 font-medium">Approval limit</th><th className="px-3 py-3 font-medium">Signing limit</th><th className="px-3 py-3 font-medium">Release limit</th></tr></thead>
            <tbody className="divide-y divide-line">
              {PEOPLE_LIST.filter((x) => p.role !== "branch_manager" || x.branch === p.branch).map((x) => (
                <tr key={x.id}><td className="px-5 py-2.5"><p className="font-medium">{x.name}</p><p className="text-xs text-muted">{ROLE_LABEL[x.role]}</p></td>
                  <td className="px-3 py-2.5"><div className="flex gap-1.5">{x.flags.signatory && <Chip tone="accent">Authorized Signatory</Chip>}{x.flags.funder && <Chip tone="accent">Funder</Chip>}{!x.flags.signatory && !x.flags.funder && <span className="text-xs text-faint">None</span>}</div></td>
                  <td className="px-3 py-2.5">{inr(x.limits.approval)}</td><td className="px-3 py-2.5">{inr(x.limits.signing)}</td><td className="px-3 py-2.5">{inr(x.limits.release)}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-line px-5 py-3 text-xs text-muted">Roles say what a person can do. Limits say how much. Above a limit, the action goes to a second approver. Split duties apply above {inr(ORG.splitDutyAbove)}. Editing limits is not wired to the API yet.</p>
        </Card>
      )}

      {tab === "rules" && (
        <Card className="divide-y divide-line px-5">
          {[["Soft claim lock", `${ORG.claimMinutes} minutes`], ["Cooldown after a decline", `${ORG.cooldownDays} days`], ["Handoff request escalates after", "24 hours: Branch Manager, then Brand Manager"], ["Owner inactive", "Warning on day 5, released on day 7"], ["Previous owner stays preferred contact", "90 days, as a soft hint"]].map(([l, v]) => (
            <div key={l} className="flex items-center justify-between py-3 text-sm"><span className="text-muted">{l}</span><span className="font-medium">{v}</span></div>
          ))}
          <p className="py-3 text-xs text-muted">Defaults. A Brand Manager can tune them. Claims, conflicts and handoffs stay inside the brand. The creator only sees the one final invite.</p>
        </Card>
      )}

      {tab === "audit" && (
        <Card className="divide-y divide-line">
          {audit.map((a) => (
            <div key={a.id} className="px-5 py-3 text-sm"><p><b>{a.actor}</b> <span className="text-muted">({a.role}{a.onBehalfOf ? `, on behalf of ${a.onBehalfOf}` : ""})</span> {a.text}</p><p className="text-xs text-faint">{fmtDate(a.t)}{a.dealId ? ` · ${a.dealId}` : ""} · Web</p></div>
          ))}
        </Card>
      )}

      <Modal open={add} onClose={() => setAdd(false)} title="Add a member" footer={<><Button variant="secondary" onClick={() => setAdd(false)}>Cancel</Button><Button disabled={!isEmail(nm.email)} onClick={async () => { if (await act("TEAM_ADD_MEMBER", nm)) { setAdd(false); setNm({ ...nm, email: "" }); } }}>Send invite</Button></>}>
        <div className="space-y-3">
          <Field label="Work email"><Input type="email" required autoComplete="off" value={nm.email} onChange={(e) => setNm({ ...nm, email: e.target.value })} placeholder="name@company.com" /></Field>
          <Field label="Role"><Select value={nm.role} onChange={(e) => setNm({ ...nm, role: e.target.value })}>{Object.entries(ROLE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select></Field>
          {p.role !== "branch_manager" && <Field label="Branch" hint={ORG_WIDE.includes(nm.role) ? "Owners and Brand Managers work across all branches." : undefined}><Select value={nm.branch} disabled={ORG_WIDE.includes(nm.role)} onChange={(e) => setNm({ ...nm, branch: e.target.value })}><option>All branches</option>{ORG.branches.map((b) => <option key={b}>{b}</option>)}</Select></Field>}
        </div>
      </Modal>
      <Biometric open={!!bio} onClose={() => setBio(null)} title="Confirm role change" detail="Role changes need a second factor. The Owners are alerted and the change is logged." onConfirm={() => act("TEAM_SET_ROLE", bio)} />
    </>
  );
}
