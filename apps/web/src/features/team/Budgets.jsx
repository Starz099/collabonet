import { useMemo, useState } from "react";
import { Plus } from "lucide-react";
import { api } from "../messaging/api.js";
import { roleStepUp } from "../account/step-up.js";
import { canAny } from "../../lib/perms.js";
import { isPastDay, today } from "../../lib/dates.js";
import { Button, Card, CardHead, Chip, Empty, Field, Input, Modal, Select } from "../../components/ui.jsx";
import { ErrorState, FormError, NoAccess, Skeleton, useResource } from "./common.jsx";
import { budgetGroups, money, parseLimit } from "./model.js";

// Budget editor (flow v3, section 7): per branch or company-wide, never above the setter's own spend limit.
export default function Budgets({ session, branches }) {
  const orgId = session.orgId;
  const [branchId, setBranchId] = useState("");
  const [archived, setArchived] = useState(false);
  const [form, setForm] = useState(null);
  const [archiving, setArchiving] = useState(null);
  const canView = canAny(session, ["org.branches.budgets.view", "org.branches.budgets.set"]);
  const canSet = canAny(session, ["org.branches.budgets.set"]);
  const res = useResource(() => api(`/organizations/${orgId}/budgets?include_archived=${archived}${branchId ? `&branch_id=${branchId}` : ""}`), [orgId, archived, branchId]);
  const groups = useMemo(() => budgetGroups(res.data?.budgets), [res.data]);
  const active = branches.filter((b) => b.status === "active");
  const base = res.data?.base_currency || "";

  if (!canView) return <NoAccess text="Your role cannot see budgets." />;
  return (
    <>
      <div className="mb-gutter-lg flex flex-wrap items-center gap-gutter-md">
        <Select aria-label="Branch" className="w-48" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
          <option value="">All budgets</option>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </Select>
        <label className="type-body-md flex h-10 items-center gap-gutter-sm rounded-full border border-card-border bg-surface-container-lowest px-gutter-lg text-on-surface"><input type="checkbox" className="accent-primary" checked={archived} onChange={(e) => setArchived(e.target.checked)} />Show archived</label>
        {res.data && <span className="type-body-md text-on-surface-variant">Your spend limit: <b className="text-on-surface">{money(res.data.my_spend_limit, base)}</b> · Base currency {base}</span>}
        {canSet && <Button className="ml-auto h-10" onClick={() => setForm({ id: null, branch_id: branchId, period_start: "", period_end: "", amount: "", currency: base })}><Plus size={15} />New budget</Button>}
      </div>
      {res.loading && !res.data ? <Skeleton rows={3} /> : res.error ? <ErrorState what="budgets" error={res.error} onRetry={res.retry} /> : !groups.length ? (
        <Empty title="No budgets yet" text="Set a budget for a branch or for the whole company. Spending above a budget needs approval." action={canSet && <Button onClick={() => setForm({ id: null, branch_id: branchId, period_start: "", period_end: "", amount: "", currency: base })}>New budget</Button>} />
      ) : (
        <div className="space-y-gutter-lg">
          {groups.map((g) => (
            <Card key={g.branchId || "company"} className="overflow-hidden">
              <CardHead title={g.branch} sub={`${g.budgets.length} budget${g.budgets.length === 1 ? "" : "s"}`} />
              <div className="divide-y divide-card-border">
                {g.budgets.map((b) => (
                  <div key={b.id} className="flex flex-wrap items-center gap-gutter-md px-gutter-xl py-gutter-md">
                    <div className="min-w-0 flex-1">
                      <p className="type-title-md tabular-nums">{money(b.amount, b.currency)}</p>
                      <p className="type-body-sm text-on-surface-variant">{b.period_start} to {b.period_end}{b.assigned_by_name ? ` · set by ${b.assigned_by_name}` : ""}</p>
                    </div>
                    {b.archived_at ? <Chip>Archived</Chip> : canSet && <>
                      <Button size="sm" variant="secondary" onClick={() => setForm({ id: b.id, branch_id: b.branch_id || "", period_start: b.period_start, period_end: b.period_end, amount: String(Number(b.amount)), currency: b.currency })}>Edit</Button>
                      <Button size="sm" variant="ghost" onClick={() => setArchiving(b)}>Archive</Button>
                    </>}
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
      {form && <BudgetForm orgId={orgId} value={form} branches={active} onClose={() => setForm(null)} onDone={res.retry} />}
      {archiving && <ArchiveBudget orgId={orgId} budget={archiving} onClose={() => setArchiving(null)} onDone={res.retry} />}
    </>
  );
}

function BudgetForm({ orgId, value, branches, onClose, onDone }) {
  const [draft, setDraft] = useState(value);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    const amount = parseLimit(draft.amount);
    if (!amount.ok || amount.value == null || Number(amount.value) <= 0) { setError("Enter an amount above zero."); return; }
    if (!draft.period_start || !draft.period_end) { setError("Choose the start and end of the period."); return; }
    if (draft.period_end < draft.period_start) { setError("The period must end on or after its start."); return; }
    // A running budget keeps its start date when only its amount changes.
    if ((draft.period_start !== value.period_start && isPastDay(draft.period_start)) || (draft.period_end !== value.period_end && isPastDay(draft.period_end))) { setError("The period cannot be in the past."); return; }
    const currency = draft.currency.trim().toUpperCase();
    if (currency && !/^[A-Z]{3}$/.test(currency)) { setError("Use a three-letter currency code."); return; }
    setBusy(true); setError(null);
    try {
      const step = await roleStepUp(orgId);
      const body = { period_start: draft.period_start, period_end: draft.period_end, amount: amount.value, currency: currency || null, step_up_event_id: step };
      if (value.id) await api(`/organizations/${orgId}/budgets/${value.id}`, "PATCH", { ...body, currency: currency || undefined });
      else await api(`/organizations/${orgId}/budgets`, "POST", { ...body, branch_id: draft.branch_id || null });
      await onDone();
      onClose();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={value.id ? "Edit budget" : "New budget"}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={busy} onClick={save}>{busy ? "Saving…" : "Verify and save"}</Button></>}>
      <div className="grid gap-3">
        <Field label="Applies to"><Select value={draft.branch_id} disabled={!!value.id} onChange={(e) => setDraft({ ...draft, branch_id: e.target.value })}>
          <option value="">Company-wide</option>
          {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </Select></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="From"><Input type="date" min={today()} value={draft.period_start} onChange={(e) => setDraft({ ...draft, period_start: e.target.value })} /></Field>
          <Field label="To"><Input type="date" min={draft.period_start && draft.period_start > today() ? draft.period_start : today()} value={draft.period_end} onChange={(e) => setDraft({ ...draft, period_end: e.target.value })} /></Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-[1fr_100px]">
          <Field label="Amount"><Input inputMode="decimal" value={draft.amount} onChange={(e) => setDraft({ ...draft, amount: e.target.value })} /></Field>
          <Field label="Currency"><Input maxLength={3} value={draft.currency} onChange={(e) => setDraft({ ...draft, currency: e.target.value.toUpperCase() })} /></Field>
        </div>
        <FormError error={error} />
      </div>
    </Modal>
  );
}

function ArchiveBudget({ orgId, budget, onClose, onDone }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true); setError(null);
    try {
      const step = await roleStepUp(orgId);
      await api(`/organizations/${orgId}/budgets/${budget.id}/archive`, "POST", { step_up_event_id: step });
      await onDone();
      onClose();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title="Archive this budget?"
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant="danger" disabled={busy} onClick={go}>{busy ? "Archiving…" : "Verify and archive"}</Button></>}>
      <p className="type-body-md text-on-surface-variant">{money(budget.amount, budget.currency)} for {budget.branch || "the whole company"}, {budget.period_start} to {budget.period_end}. It stays in the history.</p>
      <div className="mt-3"><FormError error={error} /></div>
    </Modal>
  );
}
