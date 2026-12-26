import { useEffect, useMemo, useState } from "react";
import { Lock } from "lucide-react";
import { useApp } from "../../store.jsx";
import { settings } from "./api.js";
import { stepUp } from "../account/step-up.js";
import OwnerPanel from "./OwnerPanel.jsx";
import { Button, Card, CardHead, Field, Input, PageHeader, Select, Tabs, Toggle } from "../../components/ui.jsx";
import { ErrorState, FormError, Skeleton, useResource } from "../team/common.jsx";

function SettingField({ item, value, onChange }) {
  const disabled = !item.editable;
  const label = <>{item.label}{item.requires_step_up && <Lock size={11} className="ml-1 inline text-faint" aria-label="Needs verification" />}</>;
  let control;
  if (item.kind === "bool") control = <Toggle checked={!!value} onChange={onChange} disabled={disabled} />;
  else if (item.kind === "int") control = <Input type="number" min={item.min ?? undefined} max={item.max ?? undefined} value={value ?? ""} disabled={disabled} onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />;
  else if (item.kind === "text") control = <Input value={value ?? ""} disabled={disabled} onChange={(e) => onChange(e.target.value)} />;
  else control = <Select value={value ?? ""} disabled={disabled} onChange={(e) => onChange(e.target.value)}>{(item.options || []).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</Select>;
  const hint = item.description || (item.kind === "int" && item.min != null ? `${item.min} to ${item.max}` : undefined);
  return <Field label={label} hint={hint}>{control}</Field>;
}

function GroupForm({ group, orgId, onSaved }) {
  const initial = useMemo(() => Object.fromEntries(group.settings.map((s) => [s.key, s.value])), [group]);
  const [draft, setDraft] = useState(initial);
  const [state, setState] = useState({ busy: false, error: null, saved: false });
  useEffect(() => setDraft(initial), [initial]);
  const changed = group.settings.filter((s) => s.editable && draft[s.key] !== initial[s.key]);
  const save = async () => {
    setState({ busy: true, error: null, saved: false });
    try {
      const values = Object.fromEntries(changed.map((s) => [s.key, draft[s.key]]));
      const proof = changed.some((s) => s.requires_step_up) ? await stepUp("security_change", "organization", orgId) : undefined;
      onSaved(await settings.save(orgId, values, proof));
      setState({ busy: false, error: null, saved: true });
    } catch (error) {
      setState({ busy: false, error, saved: false });
    }
  };
  return (
    <Card>
      <CardHead title={group.label} sub={group.description} />
      <div className="grid gap-4 p-5 sm:grid-cols-2">
        {group.settings.map((s) => <SettingField key={s.key} item={s} value={draft[s.key]} onChange={(v) => setDraft((d) => ({ ...d, [s.key]: v }))} />)}
      </div>
      <div className="flex items-center gap-3 border-t border-line px-5 py-3">
        <Button onClick={save} disabled={!changed.length || state.busy}>{state.busy ? "Saving…" : "Save changes"}</Button>
        {!group.settings.some((s) => s.editable) && <span className="text-xs text-muted">Your role can view these settings but not change them.</span>}
        {state.saved && <span role="status" className="text-sm text-ok">Saved.</span>}
        <FormError error={state.error} />
      </div>
    </Card>
  );
}

function NotificationRules({ data, orgId, onSaved }) {
  const { editable, rules } = data;
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const toggle = async (rule, enabled) => {
    setBusy(rule.type);
    setError(null);
    try { onSaved(await settings.saveRules(orgId, { [rule.type]: enabled })); } catch (e) { setError(e); } finally { setBusy(null); }
  };
  return (
    <Card>
      <CardHead title="Who is told about what" sub="People are told by ownership and by permission, never the whole team. Switch a kind off for the company here." />
      <ul className="divide-y divide-line">
        {rules.map((r) => (
          <li key={r.type} className="flex items-center gap-4 px-5 py-3">
            <span className="min-w-0 flex-1"><span className="block text-sm font-medium">{r.label}</span><span className="text-xs text-muted">Goes to: {r.routed_reason.replaceAll("_", " ")}</span></span>
            {!r.can_disable && <span className="text-xs text-muted">Always on</span>}
            <Toggle checked={r.enabled} disabled={!editable || !r.can_disable || busy === r.type} onChange={(v) => toggle(r, v)} />
          </li>
        ))}
      </ul>
      {!editable && <p className="border-t border-line px-5 py-3 text-xs text-muted">Your role can view routing but not change it.</p>}
      <div className="px-5 pb-3"><FormError error={error} /></div>
    </Card>
  );
}

// Company settings (flow v3, 10.17): general, retention, notification routing, and owner-only ownership actions.
export default function SettingsPage() {
  const { session, reload } = useApp();
  const orgId = session.orgId;
  const res = useResource(() => settings.get(orgId), [orgId]);
  const [tab, setTab] = useState("general");
  const [data, setData] = useState(null);
  useEffect(() => { if (res.data) setData(res.data); }, [res.data]);

  if (res.loading && !data) return <><PageHeader title="Settings" /><Skeleton /></>;
  if (res.error) return <><PageHeader title="Settings" /><ErrorState what="settings" error={res.error} onRetry={res.retry} /></>;
  if (!data) return null;
  const group = (key) => data.groups.find((g) => g.key === key);
  const tabs = [
    ...data.groups.map((g) => ({ key: g.key, label: g.label })),
    { key: "notifications", label: "Notifications" },
    ...(session.workspace?.owner ? [{ key: "owner", label: "Ownership" }] : []),
  ];
  return (
    <>
      <PageHeader title="Settings" sub="Company-wide defaults. Changes are logged. Some need a fresh verification." />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      {tab === "notifications" ? <NotificationRules data={data.notifications} orgId={orgId} onSaved={setData} />
        : tab === "owner" ? <OwnerPanel orgId={orgId} onChanged={reload} />
          : group(tab) && <GroupForm group={group(tab)} orgId={orgId} onSaved={setData} />}
    </>
  );
}
