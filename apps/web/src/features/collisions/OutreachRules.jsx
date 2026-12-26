import { useState } from "react";
import { useApp } from "../../store.jsx";
import { api } from "../messaging/api.js";
import { Button, Card, Field, Input, Select } from "../../components/ui.jsx";
import { ErrorState, FormError, Skeleton, useResource } from "../team/common.jsx";

const NUMBERS = [
  ["claim_lock_minutes", "Claim lock (minutes)", "How long a creator stays held while someone writes an invite."],
  ["decline_cooldown_days", "Cooldown after a decline (days)", "No new invite for the same brief or event during this time."],
  ["owner_inactive_warning_days", "Inactivity warning (day)", "The owner is warned after this many days without activity."],
  ["owner_inactive_days", "Inactivity release (day)", "The creator is released after this many days without activity."],
  ["handoff_escalation_hours", "Handoff escalation (hours)", "An unanswered request moves to someone who can decide it."],
  ["preferred_contact_days", "Preferred contact (days)", "How long a previous owner is shown as the preferred contact."],
];
const LOCKS = { strict: "Strict: block and offer delegation", warn: "Warn: show who is in contact", off: "Off" };

export default function OutreachRules() {
  const { session, reload } = useApp();
  const path = `/organizations/${session.orgId}/outreach-rules`;
  const res = useResource(() => api(path), [path]);
  const [draft, setDraft] = useState({});
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  if (res.loading && !res.data) return <Skeleton rows={4} />;
  if (res.error) return <ErrorState what="the outreach rules" error={res.error} onRetry={res.retry} />;
  const { rules, lock_modes: modes, can_edit: canEdit } = res.data;
  const value = (key) => draft[key] ?? rules[key];
  const change = (key, v) => { setDraft({ ...draft, [key]: v }); setSaved(false); };

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, k === "manager_contact_lock" ? v : Number(v)]));
      await api(path, "PATCH", body);
      await Promise.all([res.retry(), reload()]);
      setDraft({});
      setSaved(true);
    } catch (err) {
      setError(err);
    }
    setBusy(false);
  };

  return (
    <Card className="p-5">
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        {NUMBERS.map(([key, label, hint]) => (
          <Field key={key} label={label} hint={hint}>
            <Input type="number" min="0" required disabled={!canEdit} value={value(key)} onChange={(e) => change(key, e.target.value)} />
          </Field>
        ))}
        <Field label="Manager contact lock" hint="Applies when a colleague already talks to the same manager about another creator.">
          <Select disabled={!canEdit} value={value("manager_contact_lock")} onChange={(e) => change("manager_contact_lock", e.target.value)}>
            {modes.map((m) => <option key={m} value={m}>{LOCKS[m] || m}</option>)}
          </Select>
        </Field>
        <div className="flex items-center gap-3 sm:col-span-2">
          {canEdit ? <Button type="submit" disabled={busy || !Object.keys(draft).length}>Save rules</Button> : <p className="text-sm text-muted">Your role can read these rules but not change them.</p>}
          {saved && <span role="status" className="text-sm text-ok">Saved.</span>}
          <FormError error={error} />
        </div>
      </form>
    </Card>
  );
}
