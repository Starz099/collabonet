import { useMemo, useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../messaging/api.js";
import { roleStepUp } from "../account/step-up.js";
import { canAny } from "../../lib/perms.js";
import { Button, Card, Chip, Empty, Field, Input, Modal, Row, Select } from "../../components/ui.jsx";
import { FormError, TABLE } from "./common.jsx";

const ZONES = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
const LOCAL_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "";

// Branches (flow v3, section 7): create, edit, archive with a move target. The last active branch stays.
export default function Branches({ session, branches, includeArchived, setIncludeArchived, onChanged }) {
  const orgId = session.orgId;
  const [form, setForm] = useState(null);
  const [archiving, setArchiving] = useState(null);
  const can = (key) => canAny(session, [key]);
  const active = useMemo(() => branches.filter((b) => b.status === "active"), [branches]);
  const shown = includeArchived ? branches : active;

  return (
    <>
      <div className="mb-gutter-lg flex flex-wrap items-center gap-gutter-md">
        <label className="type-body-md flex h-10 items-center gap-gutter-sm rounded-full border border-card-border bg-surface-container-lowest px-gutter-lg text-on-surface"><input type="checkbox" className="accent-primary" checked={includeArchived} onChange={(e) => setIncludeArchived(e.target.checked)} />Show archived</label>
        {can("org.branches.branch.create") && <Button className="ml-auto h-10" onClick={() => setForm({ id: null, name: "", city: "", country: "", timezone: LOCAL_ZONE })}><Plus size={16} />New branch</Button>}
      </div>
      {!shown.length ? <Empty title="No branches to show" text="Every company starts with a main branch. Branches you can see appear here." /> : (
        <Card className="overflow-x-auto">
          <table className="type-body-md w-full">
            <thead><tr className={TABLE.head}>
              <th className={TABLE.th}>Branch</th><th className={TABLE.th}>Location</th><th className={TABLE.th}>Time zone</th>
              <th className={TABLE.th}>People</th><th className={TABLE.th}>Status</th><th className={TABLE.th} />
            </tr></thead>
            <tbody className={TABLE.body}>
              {shown.map((b) => {
                const last = b.status === "active" && active.length <= 1;
                return (
                  <tr key={b.id}>
                    <td className={`${TABLE.td} type-title-md`}>{b.name}</td>
                    <td className={TABLE.td}>{[b.city, b.country].filter(Boolean).join(", ") || "-"}</td>
                    <td className={`${TABLE.td} text-on-surface-variant`}>{b.timezone || "-"}</td>
                    <td className={TABLE.td} title="Home branch members · members with a role at this branch">{b.member_count} home · {b.assigned_member_count} with a role here</td>
                    <td className={TABLE.td}><Chip tone={b.status === "active" ? "highlight" : "muted"}>{b.status === "active" ? "Active" : "Archived"}</Chip></td>
                    <td className={`${TABLE.td} text-right whitespace-nowrap`}>
                      {b.status === "active" && can("org.branches.branch.edit") && <Button size="sm" variant="secondary" onClick={() => setForm({ id: b.id, name: b.name, city: b.city || "", country: b.country || "", timezone: b.timezone || "" })}>Edit</Button>}
                      {b.status === "active" && can("org.branches.branch.archive") && <Button size="sm" variant="ghost" className="ml-1" disabled={last} title={last ? "The last active branch cannot be archived." : undefined} onClick={() => setArchiving(b)}>Archive</Button>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}
      {form && <BranchForm orgId={orgId} value={form} onClose={() => setForm(null)} onDone={onChanged} />}
      {archiving && <ArchiveBranch orgId={orgId} branch={archiving} targets={active.filter((b) => b.id !== archiving.id)} onClose={() => setArchiving(null)} onDone={onChanged} />}
    </>
  );
}

function BranchForm({ orgId, value, onClose, onDone }) {
  const [draft, setDraft] = useState(value);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const country = draft.country.trim().toUpperCase();
  const valid = draft.name.trim().length >= 1 && /^[A-Z]{2}$/.test(country) && draft.timezone.trim();
  const save = async () => {
    setBusy(true); setError(null);
    try {
      const body = { name: draft.name.trim(), city: draft.city.trim() || null, country, timezone: draft.timezone.trim() };
      if (value.id) await api(`/organizations/${orgId}/branches/${value.id}`, "PATCH", body);
      else await api(`/organizations/${orgId}/branches`, "POST", body);
      await onDone();
      onClose();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={value.id ? `Edit ${value.name}` : "New branch"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy || !valid} onClick={save}>{busy ? "Saving…" : value.id ? "Save" : "Create branch"}</Button></>}>
      <div className="grid gap-3">
        <Field label="Name"><Input autoFocus value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-[1fr_110px]">
          <Field label="City (optional)"><Input value={draft.city} onChange={(e) => setDraft({ ...draft, city: e.target.value })} /></Field>
          <Field label="Country" hint="Two letters, like IN"><Input maxLength={2} value={draft.country} onChange={(e) => setDraft({ ...draft, country: e.target.value.toUpperCase() })} /></Field>
        </div>
        <Field label="Time zone" hint="IANA name, for example Asia/Kolkata">
          <Input list="branch-zones" value={draft.timezone} onChange={(e) => setDraft({ ...draft, timezone: e.target.value })} />
          <datalist id="branch-zones">{ZONES.map((z) => <option key={z} value={z} />)}</datalist>
        </Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function ArchiveBranch({ orgId, branch, targets, onClose, onDone }) {
  const [target, setTarget] = useState(targets.length === 1 ? targets[0].id : "");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const go = async () => {
    setBusy(true); setError(null);
    try {
      const step = await roleStepUp(orgId);
      const r = await api(`/organizations/${orgId}/branches/${branch.id}/archive`, "POST", { move_to_branch_id: target, step_up_event_id: step });
      setResult(r);
      await onDone();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  if (result) {
    return (
      <Modal open onClose={onClose} title={`${branch.name} is archived`} footer={<Button onClick={onClose}>Done</Button>}>
        <p className="mb-2 text-sm text-muted">Moved to {result.moved_to?.name}. Live deals keep their branch and stay readable.</p>
        <div className="divide-y divide-line rounded-lg border border-line px-3">
          <Row label="Members moved">{result.moved.members}</Row>
          <Row label="Briefs moved">{result.moved.briefs}</Row>
          <Row label="Events moved">{result.moved.events}</Row>
          <Row label="Budgets archived">{result.moved.budgets_archived}</Row>
          <Row label="Branch roles ended">{result.moved.role_assignments_ended || 0}</Row>
        </div>
        {result.needs_new_role?.length > 0 && (
          <div className="mt-3 text-sm">
            <p className="font-medium">These people lost a role at this branch. Give them a role at another branch in Members:</p>
            <ul className="mt-1 list-disc pl-5 text-muted">
              {result.needs_new_role.map((r) => <li key={`${r.member_id}-${r.role}`}>{r.name}: {r.role}</li>)}
            </ul>
          </div>
        )}
      </Modal>
    );
  }
  return (
    <Modal open onClose={onClose} title={`Archive ${branch.name}?`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" disabled={busy || !target} onClick={go}>{busy ? "Archiving…" : "Verify and archive"}</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">Home members, open briefs and live events move to the branch you choose. Its budgets are archived. Role assignments at this branch stop counting.</p>
        <Field label="Move people and work to"><Select value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="">Choose a branch…</option>
          {targets.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </Select></Field>
        <FormError error={error} />
      </div>
    </Modal>
  );
}
