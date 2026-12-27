import { useEffect, useState } from "react";
import { api } from "../messaging/api.js";
import { roleStepUp } from "../account/step-up.js";
import { Button, Card, CardHead, Chip, Field, Input, Toggle } from "../../components/ui.jsx";
import { ErrorState, FormError, NoAccess, Skeleton, useResource } from "../team/common.jsx";
import { canAny } from "../../lib/perms.js";
import { failure } from "./api.js";

const toDraft = (data) => ({
  enabled: data.approvals_enabled,
  types: Object.fromEntries(data.types.map((t) => [t.approval_type, { enabled: t.enabled, threshold: t.threshold_amount ?? "", escalation: t.escalation_amount ?? "" }])),
});

// Which requests need approval, above what amount, and when only company-wide approvers decide (flow v3, 10.12).
// Types, labels and defaults come from the server; saving needs the policy permission and a fresh verification.
export default function ApprovalPolicy({ session }) {
  const orgId = session.orgId;
  const path = `/organizations/${orgId}/approval-policy`;
  const allowed = canAny(session, ["org.approvals.queue.view", "org.approvals.policy.edit"]);
  const res = useResource(() => (allowed ? api(path) : Promise.resolve(null)), [path, allowed]);
  const [draft, setDraft] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  useEffect(() => { if (res.data) setDraft(toDraft(res.data)); }, [res.data]);

  if (!allowed) return <NoAccess text="Your role cannot see the approval policy." />;
  if (res.loading && !res.data) return <Skeleton rows={4} />;
  if (res.error) return <ErrorState what="the approval policy" error={res.error} onRetry={res.retry} />;
  if (!draft) return null;
  const canEdit = res.data.can_edit && canAny(session, ["org.approvals.policy.edit"]);
  const set = (type, patch) => setDraft((d) => ({ ...d, types: { ...d.types, [type]: { ...d.types[type], ...patch } } }));
  const amount = (v) => (v === "" || v == null ? null : String(v));
  const save = async () => {
    setBusy(true); setError(null); setSaved(false);
    try {
      const proof = await roleStepUp(orgId);
      const next = await api(path, "PUT", {
        approvals_enabled: draft.enabled, step_up_event_id: proof,
        types: res.data.types.map((t) => ({ approval_type: t.approval_type, enabled: draft.types[t.approval_type].enabled,
          ...(t.amount_based ? { threshold_amount: amount(draft.types[t.approval_type].threshold), escalation_amount: amount(draft.types[t.approval_type].escalation) } : {}) })),
      });
      setDraft(toDraft(next)); setSaved(true); res.retry();
    } catch (e) { setError(failure(e)); } finally { setBusy(false); }
  };
  return (
    <Card className="@container overflow-hidden">
      <CardHead title="Approval policy" sub={canEdit ? "A solo company can leave approvals off. Turn them on when more people work here." : "Your role can read the policy but not change it."} />
      <div className="divide-y divide-card-border">
        <div className="flex items-center gap-gutter-md px-gutter-xl py-gutter-lg"><div className="flex-1"><p className="type-title-md">Require approvals</p><p className="type-body-sm text-on-surface-variant">The master switch for this company.</p></div><Toggle checked={draft.enabled} disabled={!canEdit} onChange={(v) => setDraft({ ...draft, enabled: v })} /></div>
        {res.data.types.map((t) => {
          const v = draft.types[t.approval_type];
          return (
            <div key={t.approval_type} className="space-y-gutter-md px-gutter-xl py-gutter-lg">
              <div className="flex items-center gap-gutter-md"><div className="min-w-0 flex-1"><p className="type-title-md">{t.label}</p><p className="type-body-sm break-words text-on-surface-variant">Decided by holders of <code>{t.decide_permission}</code></p></div>
                {t.customized && <Chip tone="info">Customised</Chip>}{t.configurable ? <Toggle checked={v.enabled} disabled={!canEdit} onChange={(on) => set(t.approval_type, { enabled: on })} /> : <Chip tone="muted">Always on</Chip>}</div>
              {t.amount_based && (
                <div className="grid gap-gutter-md @min-[560px]:grid-cols-2">
                  {t.configurable && <Field label="Needs approval above" hint="Leave empty to approve every request."><Input type="number" min="0" step="0.01" value={v.threshold} disabled={!canEdit || !v.enabled} onChange={(e) => set(t.approval_type, { threshold: e.target.value })} /></Field>}
                  <Field label="Only company-wide approvers above" hint="Branch-level approvers cannot decide above this."><Input type="number" min="0" step="0.01" value={v.escalation} disabled={!canEdit || !v.enabled} onChange={(e) => set(t.approval_type, { escalation: e.target.value })} /></Field>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {canEdit && <div className="flex flex-wrap items-center gap-gutter-md border-t border-card-border bg-surface-container-low px-gutter-xl py-gutter-md"><Button disabled={busy} onClick={save}>{busy ? "Saving" : "Save policy"}</Button>{saved && <span className="type-body-md text-ok">Saved.</span>}<FormError error={error} /></div>}
    </Card>
  );
}
