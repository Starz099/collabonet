import { useEffect, useMemo, useState } from "react";
import { Search, UserPlus } from "lucide-react";
import { api } from "../messaging/api.js";
import { roleStepUp } from "../account/step-up.js";
import { canAny } from "../../lib/perms.js";
import { dayFromNow } from "../../lib/dates.js";
import { Avatar, Button, Card, Chip, Empty, Field, Input, Modal, Row, Select, Textarea, Toggle } from "../../components/ui.jsx";
import { FormError, RowMenu, TABLE } from "./common.jsx";
import {
  EMAIL, FLAG_FIELDS, LIMIT_FIELDS, authorityChanges, authorityDraft, endOfDay, filterMembers, money,
  offboardSteps, permissionActions, statusLabel, statusTone,
} from "./model.js";

const END_FROM = () => dayFromNow(1);
const checkEnd = (day) => { if (day && day < END_FROM()) throw new Error("End dates must be in the future."); };

const P = {
  edit: "org.team.staff.edit", branch: "org.team.members.change_branch", roles: "org.team.members.assign_role",
  flags: "org.team.authority.set_flags", limits: "org.team.authority.set_limits", overrides: "org.team.overrides.manage",
  suspend: "org.team.members.suspend", reactivate: "org.team.members.reactivate", offboard: "org.team.members.offboard",
  create: "org.team.staff.create",
};
const LIMIT_LABEL = { approval_limit: "Approval limit", signing_limit: "Signing limit", release_limit: "Release limit", spend_limit: "Spend limit" };
const FLAG_LABEL = { is_authorized_signatory: "Authorised signatory", is_funder: "Funder" };

export default function Members({ session, members, branches, roles, currency, onChanged, onAdd }) {
  const orgId = session.orgId;
  const me = session.person?.id;
  const [branchId, setBranchId] = useState("");
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(null);
  const can = (key) => canAny(session, [key]);
  const shown = useMemo(() => filterMembers(members, { branchId, query, status }), [members, branchId, query, status]);
  const statuses = useMemo(() => [...new Set(members.map((m) => m.status))], [members]);
  const show = (kind, member) => setOpen({ kind, member });
  const close = () => setOpen(null);
  const done = async () => { await onChanged(); };

  const menu = (m) => {
    const locked = m.isOwner || m.id === me || m.status === "removed";
    const why = m.isOwner ? "The owner holds every permission." : m.id === me ? "You cannot change your own access." : m.status === "removed" ? "This person is offboarded." : undefined;
    return [
      { label: "Edit profile", hidden: !can(P.edit), disabled: m.status === "removed", onClick: () => show("profile", m) },
      { label: "Change branch", hidden: !can(P.branch), disabled: m.status === "removed", onClick: () => show("branch", m) },
      { label: "Roles", hidden: !can(P.roles), disabled: locked, title: why, onClick: () => show("roles", m) },
      { label: "Authority", hidden: !can(P.flags) && !can(P.limits), disabled: locked, title: why, onClick: () => show("authority", m) },
      { label: "Access", hidden: !can(P.overrides), disabled: m.isOwner || m.status === "removed", title: why, onClick: () => show("access", m) },
      { label: "Suspend", hidden: !can(P.suspend) || m.status !== "active", disabled: locked, title: why, onClick: () => show("suspend", m) },
      { label: "Reactivate", hidden: !can(P.reactivate) || m.status !== "suspended", disabled: m.isOwner || m.id === me, onClick: () => show("reactivate", m) },
      { label: "Offboard", danger: true, hidden: !can(P.offboard) || m.status === "removed", disabled: locked, title: why, onClick: () => show("offboard", m) },
    ];
  };

  return (
    <>
      <div className="mb-gutter-lg flex flex-wrap items-center gap-gutter-sm">
        <Select aria-label="Branch" className="w-auto min-w-32" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
          <option value="">All branches</option>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name}{b.status === "archived" ? " (archived)" : ""}</option>)}
        </Select>
        {statuses.length > 1 && <Select aria-label="Status" className="w-auto min-w-28" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Any status</option>
          {statuses.map((s) => <option key={s} value={s}>{statusLabel(s)}</option>)}
        </Select>}
        <label className="relative block w-full max-w-80 min-w-56 flex-1"><Search size={16} className="absolute top-3 left-3.5 text-on-surface-variant" /><Input aria-label="Search people" className="pl-10" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, username or role" /></label>
        {can(P.create) && <Button className="ml-auto h-10" onClick={onAdd}><UserPlus size={16} />Add employee</Button>}
      </div>

      {!members.length ? (
        <Empty title="No people yet" text="Add your first employee. They get a username and the roles you choose." action={can(P.create) && <Button onClick={onAdd}><UserPlus size={15} />Add employee</Button>} />
      ) : !shown.length ? (
        <Empty title="Nobody matches" text="Try another branch or search." action={<Button variant="secondary" onClick={() => { setBranchId(""); setQuery(""); setStatus(""); }}>Clear filters</Button>} />
      ) : (
        <Card className="overflow-x-auto">
          <table className="type-body-md w-full">
            <thead><tr className={TABLE.head}>
              <th className={TABLE.th}>Name</th><th className={TABLE.th}>Username</th><th className={TABLE.th}>Branch</th>
              <th className={TABLE.th}>Roles</th><th className={TABLE.th}>Status</th><th className={`w-10 ${TABLE.th}`} />
            </tr></thead>
            <tbody className={TABLE.body}>
              {shown.map((m) => (
                <tr key={m.id} data-member={m.username || m.id}>
                  <td className={TABLE.td}><div className="flex items-center gap-gutter-md"><Avatar name={m.name || "?"} size={36} className={m.status === "removed" ? "border-transparent bg-surface-container text-on-surface-variant" : "border-transparent bg-periwinkle-container text-on-periwinkle-container"} /><div>
                    <p className="type-title-md">{m.name} {m.isOwner && <Chip>Owner</Chip>}</p>
                    {m.jobTitle && <p className="type-body-sm text-on-surface-variant">{m.jobTitle}</p>}
                  </div></div></td>
                  <td className={`${TABLE.td} text-on-surface-variant`}>{m.username || m.email || "-"}</td>
                  <td className={TABLE.td}>{m.homeBranch || m.branch || "-"}</td>
                  <td className={TABLE.td}>{m.isOwner ? <span className="text-on-surface-variant">Every permission</span> : m.roles.length ? <div className="flex flex-wrap gap-1">{m.roles.map((r) => <Chip key={r.id + (r.branchId || "")} className="text-on-surface">{r.name}{r.branch ? ` · ${r.branch}` : ""}</Chip>)}</div> : <span>No roles yet</span>}</td>
                  <td className={TABLE.td}><Chip tone={m.status === "active" ? "highlight" : statusTone(m.status)}>{statusLabel(m.status)}</Chip></td>
                  <td className={`${TABLE.td} text-right`}><RowMenu label={`Actions for ${m.name}`} items={menu(m)} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="type-body-sm border-t border-card-border px-gutter-lg py-gutter-md text-on-surface-variant">Every change is checked against your own permissions. Role, authority and access changes need a fresh verification and are logged.</p>
        </Card>
      )}

      {open?.kind === "profile" && <ProfileModal orgId={orgId} member={open.member} onClose={close} onDone={done} />}
      {open?.kind === "branch" && <BranchModal orgId={orgId} member={open.member} branches={branches.filter((b) => b.status === "active")} onClose={close} onDone={done} />}
      {open?.kind === "roles" && <RolesModal orgId={orgId} member={open.member} roles={roles} branches={branches.filter((b) => b.status === "active")} onClose={close} onDone={done} />}
      {open?.kind === "authority" && <AuthorityModal session={session} member={open.member} currency={currency} onClose={close} onDone={done} />}
      {open?.kind === "access" && <AccessModal session={session} member={open.member} branches={branches.filter((b) => b.status === "active")} onClose={close} onDone={done} />}
      {(open?.kind === "suspend" || open?.kind === "reactivate") && <StatusModal orgId={orgId} member={open.member} action={open.kind} onClose={close} onDone={done} />}
      {open?.kind === "offboard" && <OffboardModal orgId={orgId} member={open.member} members={members} onClose={close} onDone={done} />}
    </>
  );
}

function useSubmit(onDone) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (fn) => {
    setBusy(true); setError(null);
    try { const r = await fn(); await onDone?.(r); return r; } catch (e) { setError(e); return null; } finally { setBusy(false); }
  };
  return { busy, error, setError, run };
}

function ProfileModal({ orgId, member, onClose, onDone }) {
  const [draft, setDraft] = useState({ full_name: member.name, job_title: member.jobTitle, contact_email: "" });
  const [loaded, setLoaded] = useState(null);
  const { busy, error, setError, run } = useSubmit(onDone);
  useEffect(() => {
    api(`/organizations/${orgId}/staff/${member.id}`).then((s) => { setLoaded(s); setDraft({ full_name: s.name || "", job_title: s.job_title || "", contact_email: s.contact_email || "" }); }).catch(setError);
  }, [orgId, member.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const staff = member.isStaff;
  const save = () => run(async () => {
    const body = {};
    if ((draft.job_title || "") !== (loaded?.job_title || "")) body.job_title = draft.job_title.trim() || null;
    if (staff && draft.full_name.trim() !== (loaded?.name || "")) body.full_name = draft.full_name.trim();
    if (staff && draft.contact_email.trim() && draft.contact_email.trim() !== (loaded?.contact_email || "")) body.contact_email = draft.contact_email.trim();
    if (!Object.keys(body).length) throw new Error("Nothing changed.");
    await api(`/organizations/${orgId}/staff/${member.id}`, "PATCH", body);
    onClose();
  });
  const invalid = staff && (!draft.full_name.trim() || (draft.contact_email.trim() && !EMAIL.test(draft.contact_email.trim())));
  return (
    <Modal open onClose={onClose} title={`Edit ${member.name}`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy || !loaded || invalid} onClick={save}>{busy ? "Saving…" : "Save"}</Button></>}>
      <div className="space-y-3">
        {!staff && <p className="text-sm text-muted">This person signs in with their own account, so only the job title can be changed here.</p>}
        <Field label="Full name"><Input value={draft.full_name} disabled={!staff} onChange={(e) => setDraft({ ...draft, full_name: e.target.value })} /></Field>
        <Field label="Job title"><Input value={draft.job_title} onChange={(e) => setDraft({ ...draft, job_title: e.target.value })} /></Field>
        {staff && <Field label="Contact email" hint={loaded && !loaded.contact_email ? "Hidden: your role cannot see contact details. Enter a new one to replace it." : undefined}><Input type="email" value={draft.contact_email} onChange={(e) => setDraft({ ...draft, contact_email: e.target.value })} /></Field>}
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function BranchModal({ orgId, member, branches, onClose, onDone }) {
  const [branchId, setBranchId] = useState(member.homeBranchId || "");
  const { busy, error, run } = useSubmit(onDone);
  const save = () => run(async () => { await api(`/organizations/${orgId}/staff/${member.id}`, "PATCH", { home_branch_id: branchId }); onClose(); });
  return (
    <Modal open onClose={onClose} title={`Change ${member.name}'s branch`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy || !branchId || branchId === member.homeBranchId} onClick={save}>{busy ? "Saving…" : "Move"}</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">The home branch decides where their own briefs, events and budgets belong. Role assignments keep their own branch.</p>
        <Field label="Home branch"><Select value={branchId} onChange={(e) => setBranchId(e.target.value)}>
          <option value="">Choose a branch…</option>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name}{b.city ? ` · ${b.city}` : ""}</option>)}
        </Select></Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function RolesModal({ orgId, member, roles, branches, onClose, onDone }) {
  const [draft, setDraft] = useState(null);
  const { busy, error, setError, run } = useSubmit(onDone);
  useEffect(() => {
    api(`/organizations/${orgId}/members/${member.id}/effective`).then((effective) => {
      const next = {};
      for (const role of roles) next[role.id] = { checked: false, branch_id: "", valid_until: "" };
      for (const role of effective.roles || []) next[role.id] = { checked: true, branch_id: role.branch_id || "", valid_until: role.valid_until ? role.valid_until.slice(0, 10) : "" };
      setDraft(next);
    }).catch(setError);
  }, [orgId, member.id, roles]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = () => run(async () => {
    Object.values(draft).forEach((v) => v.checked && checkEnd(v.valid_until));
    const step = await roleStepUp(member.id, "org_member");
    const assignments = Object.entries(draft).filter(([, v]) => v.checked).map(([role_id, v]) => ({ role_id, branch_id: v.branch_id || null, valid_until: endOfDay(v.valid_until) }));
    await api(`/organizations/${orgId}/members/${member.id}/roles`, "PUT", { roles: assignments, step_up_event_id: step });
    onClose();
  });
  return (
    <Modal open onClose={onClose} title={`Roles for ${member.name}`} wide
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy || !draft} onClick={save}>{busy ? "Saving…" : "Save roles"}</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">A person can hold several roles. Each assignment can have its own branch and end date.</p>
        {!roles.length && <Empty title="No roles yet" text="Create your first role in the Roles tab, or start from a template." />}
        {draft && roles.map((role) => {
          const value = draft[role.id] || { checked: false, branch_id: "", valid_until: "" };
          const set = (patch) => setDraft({ ...draft, [role.id]: { ...value, ...patch } });
          return (
            <div key={role.id} className="grid items-center gap-2 rounded-lg border border-line p-3 sm:grid-cols-[1fr_160px_180px]">
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={value.checked} onChange={(e) => set({ checked: e.target.checked })} />{role.name}<span className="text-xs text-faint">{role.permissions?.length || 0} permissions</span></label>
              <Input aria-label="Ends on" type="date" min={END_FROM()} value={value.valid_until} onChange={(e) => set({ valid_until: e.target.value })} />
              <Select aria-label="Branch" value={value.branch_id} onChange={(e) => set({ branch_id: e.target.value })}>
                <option value="">{role.branch ? role.branch : "All branches"}</option>
                {!role.branch && branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </Select>
            </div>
          );
        })}
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function AuthorityModal({ session, member, currency, onClose, onDone }) {
  const orgId = session.orgId;
  const flags = canAny(session, [P.flags]);
  const limits = canAny(session, [P.limits]);
  const [draft, setDraft] = useState(() => authorityDraft(member.authority));
  const { busy, error, setError, run } = useSubmit(onDone);
  const save = () => run(async () => {
    const { body, errors } = authorityChanges(member.authority, draft, { flags, limits });
    if (errors.length) throw new Error(errors[0]);
    if (!Object.keys(body).length) throw new Error("Nothing changed.");
    const step = await roleStepUp(member.id, "org_member");
    await api(`/organizations/${orgId}/members/${member.id}/authority`, "PUT", { ...body, step_up_event_id: step });
    onClose();
  });
  return (
    <Modal open onClose={onClose} title={`Authority for ${member.name}`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy} onClick={save}>{busy ? "Saving…" : "Save"}</Button></>}>
      <div className="space-y-4">
        <p className="text-sm text-muted">Personal authority sits on top of roles. Nobody can set a limit above their own.</p>
        {flags && <div className="divide-y divide-line rounded-lg border border-line">
          {FLAG_FIELDS.map((f) => <div key={f} className="flex items-center justify-between px-3 py-2.5 text-sm"><span>{FLAG_LABEL[f]}</span><Toggle checked={draft[f]} onChange={(v) => { setError(null); setDraft({ ...draft, [f]: v }); }} /></div>)}
        </div>}
        {limits && <div className="grid gap-3 sm:grid-cols-2">
          {LIMIT_FIELDS.map((f) => <Field key={f} label={`${LIMIT_LABEL[f]}${currency ? ` (${currency})` : ""}`} hint={`Now: ${money(member.authority?.[f], currency)}. Empty means no limit.`}>
            <Input inputMode="decimal" value={draft[f]} onChange={(e) => setDraft({ ...draft, [f]: e.target.value })} placeholder="No limit" />
          </Field>)}
        </div>}
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function AccessModal({ session, member, branches, onClose, onDone }) {
  const orgId = session.orgId;
  const kind = session.workspace?.kind || "brand";
  const [list, setList] = useState(null);
  const [history, setHistory] = useState(false);
  const [actions, setActions] = useState([]);
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState({ key: "", effect: "allow", scope: "organization", branch_id: "", valid_until: "", reason: "" });
  const { busy, error, setError, run } = useSubmit();
  const load = () => api(`/organizations/${orgId}/members/${member.id}/overrides?include_revoked=${history}`).then((r) => setList(r.overrides)).catch(setError);
  useEffect(() => { load(); }, [history]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api(`/permissions?side=org&kind=${kind}`).then((r) => setActions(permissionActions(r.modules))).catch(setError); }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    return actions.filter((a) => !q || `${a.description} ${a.key}`.toLowerCase().includes(q)).slice(0, 200);
  }, [actions, query]);
  const action = actions.find((a) => a.key === draft.key);
  const scopes = action?.scopes || [];
  const add = () => run(async () => {
    checkEnd(draft.valid_until);
    const step = await roleStepUp(member.id, "org_member");
    await api(`/organizations/${orgId}/members/${member.id}/overrides`, "POST", {
      key: draft.key, effect: draft.effect, scope: draft.scope, branch_id: draft.branch_id || null,
      valid_until: endOfDay(draft.valid_until), reason: draft.reason.trim() || null, step_up_event_id: step,
    });
    setDraft({ ...draft, key: "", reason: "", valid_until: "" });
    await load(); await onDone();
  });
  const revoke = (o) => run(async () => {
    const step = await roleStepUp(member.id, "org_member");
    await api(`/organizations/${orgId}/members/${member.id}/overrides/${o.id}?step_up_event_id=${step}`, "DELETE");
    await load(); await onDone();
  });
  return (
    <Modal open onClose={onClose} title={`Personal access for ${member.name}`} wide footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      <div className="space-y-4">
        <p className="text-sm text-muted">Allow or deny one permission for this person only, on top of their roles. A deny always wins. Add an end date for temporary access.</p>
        <div className="flex items-center justify-between"><p className="text-sm font-medium">Current rules</p>
          <label className="flex items-center gap-2 text-xs text-muted"><input type="checkbox" checked={history} onChange={(e) => setHistory(e.target.checked)} />Show revoked and expired</label></div>
        {!list ? <p className="text-sm text-muted">Loading…</p> : !list.length ? <p className="rounded-lg border border-dashed border-line px-3 py-4 text-center text-sm text-muted">No personal rules. Roles decide this person's access.</p> : (
          <div className="divide-y divide-line rounded-lg border border-line">
            {list.map((o) => (
              <div key={o.id} className="flex flex-wrap items-center gap-2 px-3 py-2 text-sm">
                <Chip tone={o.effect === "deny" ? "bad" : "ok"}>{o.effect === "deny" ? "Deny" : "Allow"}</Chip>
                <div className="min-w-0 flex-1"><p>{o.description || o.key}</p><p className="text-[11px] text-faint">{o.key} · {o.scope}{o.branch ? ` · ${o.branch}` : ""}{o.valid_until ? ` · until ${new Date(o.valid_until).toLocaleDateString()}` : ""}{o.granted_by_name ? ` · by ${o.granted_by_name}` : ""}{o.reason ? ` · ${o.reason}` : ""}</p></div>
                {o.active ? <Button size="sm" variant="ghost" disabled={busy} onClick={() => revoke(o)}>Revoke</Button> : <Chip>{o.revoked_at ? "Revoked" : "Expired"}</Chip>}
              </div>
            ))}
          </div>
        )}
        <div className="grid gap-3 rounded-lg border border-line p-3">
          <p className="text-sm font-medium">Add a rule</p>
          <Input aria-label="Search permissions" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search permissions, for example send file" />
          <Select aria-label="Permission" value={draft.key} onChange={(e) => { const a = actions.find((x) => x.key === e.target.value); setDraft({ ...draft, key: e.target.value, scope: a?.scopes.includes(draft.scope) ? draft.scope : a?.scopes.at(-1) || "organization" }); }}>
            <option value="">Choose a permission…</option>
            {matches.map((a) => <option key={a.key} value={a.key}>{a.description} ({a.key})</option>)}
          </Select>
          <div className="grid gap-3 sm:grid-cols-4">
            <Field label="Effect"><Select value={draft.effect} onChange={(e) => setDraft({ ...draft, effect: e.target.value })}><option value="allow">Allow</option><option value="deny">Deny</option></Select></Field>
            <Field label="Scope"><Select value={draft.scope} onChange={(e) => setDraft({ ...draft, scope: e.target.value })} disabled={!scopes.length}>{scopes.map((s) => <option key={s} value={s}>{s}</option>)}</Select></Field>
            <Field label="Branch"><Select value={draft.branch_id} onChange={(e) => setDraft({ ...draft, branch_id: e.target.value })}><option value="">Any</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select></Field>
            <Field label="Ends on"><Input type="date" min={END_FROM()} value={draft.valid_until} onChange={(e) => setDraft({ ...draft, valid_until: e.target.value })} /></Field>
          </div>
          <Field label="Reason (optional)"><Input value={draft.reason} onChange={(e) => setDraft({ ...draft, reason: e.target.value })} /></Field>
          <FormError error={error} />
          <div><Button disabled={busy || !draft.key} onClick={add}>{busy ? "Saving…" : "Add rule"}</Button></div>
        </div>
      </div>
    </Modal>
  );
}

function StatusModal({ orgId, member, action, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const { busy, error, run } = useSubmit(onDone);
  const suspend = action === "suspend";
  const go = () => run(async () => {
    const step = await roleStepUp(member.id, "org_member");
    await api(`/organizations/${orgId}/members/${member.id}/${action}`, "POST", { step_up_event_id: step, reason: reason.trim() || null });
    onClose();
  });
  return (
    <Modal open onClose={onClose} title={suspend ? `Suspend ${member.name}?` : `Reactivate ${member.name}?`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={suspend ? "danger" : "primary"} disabled={busy} onClick={go}>{busy ? "Working…" : suspend ? "Suspend" : "Reactivate"}</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">{suspend ? "They are signed out and cannot sign in until reactivated. Roles, deals and claims stay as they are." : "They can sign in again with the roles they had."}</p>
        <Field label="Reason (optional)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function OffboardModal({ orgId, member, members, onClose, onDone }) {
  const [backup, setBackup] = useState("");
  const [reason, setReason] = useState("");
  const [result, setResult] = useState(null);
  const { busy, error, run } = useSubmit();
  const candidates = members.filter((m) => m.id !== member.id && m.status === "active");
  const go = () => run(async () => {
    const step = await roleStepUp(member.id, "org_member");
    const r = await api(`/organizations/${orgId}/members/${member.id}/offboard`, "POST", { step_up_event_id: step, reason: reason.trim() || null, backup_member_id: backup || null });
    setResult(r);
    await onDone();
  });
  if (result) {
    return (
      <Modal open onClose={onClose} title={`${member.name} is offboarded`} footer={<Button onClick={onClose}>Done</Button>}>
        <div className="space-y-2">
          <p className="text-sm text-muted">{result.backup_used ? "Relationships and deals you may reassign went to the backup." : "Nothing was moved to a backup."} {result.queued ? `${result.queued} item${result.queued === 1 ? "" : "s"} wait in the Reassignments tab.` : ""}</p>
          <div className="divide-y divide-line rounded-lg border border-line px-3">
            {offboardSteps(result.steps).map((s) => <Row key={s.key} label={s.label}>{s.value}</Row>)}
          </div>
        </div>
      </Modal>
    );
  }
  return (
    <Modal open onClose={onClose} title={`Offboard ${member.name}?`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" disabled={busy} onClick={go}>{busy ? "Offboarding…" : "Offboard"}</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">This is final. Sessions end, sign-in is blocked, roles and personal access are removed. Chat history and the audit log keep their name.</p>
        <Field label="Backup for live deals" hint="Without a backup, live deals and creator relationships wait in the Reassignments queue.">
          <Select value={backup} onChange={(e) => setBackup(e.target.value)}>
            <option value="">No backup: queue everything</option>
            {candidates.map((m) => <option key={m.id} value={m.id}>{m.name}{m.homeBranch ? ` · ${m.homeBranch}` : ""}</option>)}
          </Select>
        </Field>
        <Field label="Reason (optional)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}
