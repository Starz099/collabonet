import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Copy } from "lucide-react";
import { api } from "../messaging/api.js";
import { roleStepUp } from "../account/step-up.js";
import { useAuth } from "../account/AuthContext.jsx";
import { demoMode } from "../../auth.js";
import { Button, Empty, Field, Input, Modal, Row, Select } from "../../components/ui.jsx";
import { FormError } from "./common.jsx";
import { dayFromNow } from "../../lib/dates.js";
import { rolePermissions, staffBody, staffStepError } from "./model.js";

const STEPS = ["Person", "Sign-in", "Access", "Confirm"];
const blank = () => ({ full_name: "", job_title: "", contact_email: "", username: "", suggestedFor: "", branch_id: "", roles: [] });

// Add employee (flow v3, 21.2). The company creates the account; there is no email invite.
export default function AddEmployee({ session, branches, roles, canListRoles, onClose, onCreated, onCreateRole }) {
  const orgId = session.orgId;
  const auth = useAuth();
  const nav = useNavigate();
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState(() => ({ ...blank(), branch_id: branches.length === 1 ? branches[0].id : "" }));
  const [suggesting, setSuggesting] = useState(false);
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);
  const [copied, setCopied] = useState(false);
  const set = (patch) => { setError(null); setDraft((d) => ({ ...d, ...patch })); };

  // Step 2: suggest a username from the name (once per name; the person can edit it).
  useEffect(() => {
    if (step !== 1 || draft.suggestedFor === draft.full_name.trim()) return;
    setSuggesting(true);
    api(`/organizations/${orgId}/staff/username-suggestion?full_name=${encodeURIComponent(draft.full_name.trim())}`)
      .then((r) => setDraft((d) => ({ ...d, username: r.username, suggestedFor: d.full_name.trim() })))
      .catch(setError).finally(() => setSuggesting(false));
  }, [step, orgId, draft.full_name, draft.suggestedFor]);

  // Step 3: a dry run of the chosen roles shows what the person will be able to do.
  const chosen = draft.roles.map((r) => r.role_id);
  useEffect(() => {
    if (step < 2 || !chosen.length) { setPreview(null); return; }
    const permissions = rolePermissions(roles, chosen);
    // Branch-scoped grants need a branch to preview against: the first assignment's, else the home branch.
    const branchId = draft.roles.find((r) => r.branch_id)?.branch_id || draft.branch_id || null;
    const timer = setTimeout(() => {
      api(`/organizations/${orgId}/roles/preview`, "POST", { role_id: null, branch_id: branchId, permissions })
        .then(setPreview).catch((e) => setPreview({ summary: "", errors: [e.message] }));
    }, 200);
    return () => clearTimeout(timer);
  }, [step, orgId, roles, chosen.join(","), draft.branch_id, draft.roles.map((r) => r.branch_id).join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const next = () => {
    const problem = staffStepError(draft, step + 1);
    if (problem) { setError(problem); return; }
    setStep(step + 1);
  };
  const toggleRole = (role, checked) => set({ roles: checked ? [...draft.roles, { role_id: role.id, branch_id: "", valid_until: "" }] : draft.roles.filter((r) => r.role_id !== role.id) });
  const setRole = (id, patch) => set({ roles: draft.roles.map((r) => (r.role_id === id ? { ...r, ...patch } : r)) });

  const create = async () => {
    const problem = staffStepError(draft, 3);
    if (problem) { setError(problem); return; }
    setBusy(true); setError(null);
    try {
      const proof = await roleStepUp(orgId);
      const row = await api(`/organizations/${orgId}/staff`, "POST", staffBody(draft, proof));
      setCreated(row);
      await onCreated(row);
    } catch (e) {
      setError(e);
      if (e.status === 409 && /username/i.test(e.message)) setStep(1);
    } finally { setBusy(false); }
  };

  const switchTo = async () => {
    setBusy(true); setError(null);
    try {
      await auth.signInDemo(created.username);
      nav("/brand/dashboard", { replace: true });
    } catch (e) { setError(e); setBusy(false); }
  };

  const branchName = (id) => branches.find((b) => b.id === id)?.name || "";
  const roleName = (id) => roles.find((r) => r.id === id)?.name || "";

  if (created) {
    return (
      <Modal open onClose={onClose} title="Employee added" footer={<><Button variant="secondary" onClick={onClose}>Done</Button>{demoMode && <Button disabled={busy} onClick={switchTo}>{busy ? "Switching…" : "Switch to this person"}</Button>}</>}>
        <div className="space-y-3">
          <p className="text-sm">{created.name} can now sign in with this username:</p>
          <div className="flex items-center gap-2 rounded-lg border border-line bg-soft px-3 py-2">
            <code className="flex-1 text-sm font-medium" data-testid="new-username">{created.username}</code>
            <Button size="sm" variant="secondary" onClick={() => { navigator.clipboard?.writeText(created.username).then(() => setCopied(true)).catch(() => {}); }}>{copied ? <Check size={13} /> : <Copy size={13} />}{copied ? "Copied" : "Copy"}</Button>
          </div>
          <p className="text-sm text-muted">Password sign-in is not built yet. For now, staff sign in by choosing their name in the demo persona picker.</p>
          <FormError error={error} />
        </div>
      </Modal>
    );
  }

  return (
    <Modal open onClose={onClose} title="Add employee" wide
      footer={<>
        {step > 0 && <Button variant="secondary" onClick={() => { setError(null); setStep(step - 1); }}>Back</Button>}
        {step < 3 ? <Button onClick={next} disabled={suggesting}>Next</Button> : <Button disabled={busy} onClick={create}>{busy ? "Creating…" : "Verify and create"}</Button>}
      </>}>
      <ol className="mb-5 flex gap-2 text-xs">
        {STEPS.map((s, i) => <li key={s} className={`flex-1 rounded-full border px-2 py-1 text-center ${i === step ? "border-ink font-medium text-ink" : i < step ? "border-line bg-soft text-muted" : "border-line text-faint"}`}>{i + 1} {s}</li>)}
      </ol>

      {step === 0 && <div className="grid gap-3">
        <Field label="Full name"><Input autoFocus value={draft.full_name} onChange={(e) => set({ full_name: e.target.value })} placeholder="First and last name" /></Field>
        <Field label="Job title (optional)"><Input value={draft.job_title} onChange={(e) => set({ job_title: e.target.value })} /></Field>
        <Field label="Contact email" hint="Their Gmail or another address they read. Used for notices, not for sign-in."><Input type="email" autoComplete="off" value={draft.contact_email} onChange={(e) => set({ contact_email: e.target.value })} placeholder="name@gmail.com" /></Field>
      </div>}

      {step === 1 && <div className="grid gap-3">
        <Field label="Username" hint="Suggested from the name and company. You can change it: 3 to 40 lowercase letters, digits, dots, dashes or underscores.">
          <Input value={draft.username} disabled={suggesting} onChange={(e) => set({ username: e.target.value.toLowerCase() })} placeholder={suggesting ? "Suggesting…" : ""} />
        </Field>
        <p className="rounded-lg bg-soft px-3 py-2 text-sm text-muted">No password yet. Password sign-in for staff is a later step. Until then, staff sign in by choosing their name in the demo persona picker.</p>
      </div>}

      {step === 2 && <div className="grid gap-4">
        <Field label="Home branch"><Select value={draft.branch_id} onChange={(e) => set({ branch_id: e.target.value })}>
          <option value="">Choose a branch…</option>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name}{b.city ? ` · ${b.city}` : ""}</option>)}
        </Select></Field>
        <div>
          <div className="mb-2 flex items-center justify-between"><p className="text-xs font-medium text-muted">Roles</p>{onCreateRole && <button className="text-xs text-accent" onClick={onCreateRole}>+ Create a role</button>}</div>
          {!canListRoles ? <p className="text-sm text-muted">Your role cannot see the role list, so this person starts with no roles.</p>
            : !roles.length ? <Empty title="No roles yet" text="Create a role first, or add the person now and assign roles later. With no roles they can sign in but cannot do anything." />
              : <div className="space-y-2">{roles.map((role) => {
                const picked = draft.roles.find((r) => r.role_id === role.id);
                return (
                  <div key={role.id} className="grid items-center gap-2 rounded-lg border border-line p-3 sm:grid-cols-[1fr_160px_170px]">
                    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!picked} onChange={(e) => toggleRole(role, e.target.checked)} />{role.name}<span className="text-xs text-faint">{role.permissions?.length || 0} permissions</span></label>
                    {picked && <Select aria-label={`${role.name} branch`} value={picked.branch_id} onChange={(e) => setRole(role.id, { branch_id: e.target.value })}>
                      <option value="">{role.branch || "All branches"}</option>
                      {!role.branch && branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                    </Select>}
                    {picked && <Input aria-label={`${role.name} end date`} type="date" min={dayFromNow(1)} value={picked.valid_until} onChange={(e) => setRole(role.id, { valid_until: e.target.value })} />}
                  </div>
                );
              })}</div>}
        </div>
        {chosen.length > 0 && <div className="rounded-lg border border-line bg-soft p-3 text-sm">
          <p className="text-xs font-medium uppercase tracking-wide text-faint">Preview</p>
          <p className="mt-1">{preview ? preview.summary ? `${draft.full_name.trim().split(" ")[0]} will be able to: ${preview.summary}` : "" : "Working out what they can do…"}</p>
          {preview?.errors?.map((e) => <p key={e} className="mt-1 text-bad">{e}</p>)}
          {preview?.warnings?.map((w) => <p key={w} className="mt-1 text-warn">{w}</p>)}
        </div>}
      </div>}

      {step === 3 && <div className="space-y-3">
        <div className="divide-y divide-line rounded-lg border border-line px-3">
          <Row label="Full name">{draft.full_name.trim()}</Row>
          {draft.job_title.trim() && <Row label="Job title">{draft.job_title.trim()}</Row>}
          <Row label="Contact email">{draft.contact_email.trim()}</Row>
          <Row label="Username">{draft.username.trim()}</Row>
          <Row label="Home branch">{branchName(draft.branch_id)}</Row>
          <Row label="Roles">{draft.roles.length ? draft.roles.map((r) => `${roleName(r.role_id)}${r.branch_id ? ` (${branchName(r.branch_id)})` : ""}${r.valid_until ? ` until ${r.valid_until}` : ""}`).join(", ") : "None yet"}</Row>
        </div>
        <p className="text-sm text-muted">Creating an account needs a fresh verification. It is logged and the person appears in Members right away.</p>
      </div>}

      <div className="mt-3"><FormError error={error} /></div>
    </Modal>
  );
}
