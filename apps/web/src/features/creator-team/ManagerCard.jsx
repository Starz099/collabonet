// One manager on the creator's Team page: role, toggles, access end date, per-deal and per-item overrides.
import { useCallback, useEffect, useState } from "react";
import { Lock } from "lucide-react";
import { api } from "../messaging/api.js";
import { useApp } from "../../store.jsx";
import { fmtDate } from "../../lib/data.js";
import { Avatar, Button, Card, Chip, Field, Input, Select, Toggle } from "../../components/ui.jsx";
import { dateInput, daysFromNow, endOfDayIso, moduleLabel } from "./model.js";

// The team's sees_* toggles are allow overrides of these catalog keys (apps/api network.TOGGLES); their
// labels come from the catalog.
const TOGGLE_KEYS = { amounts: "creator.money.amounts.view", earnings: "creator.money.earnings.view", disputes: "creator.disputes.details.view" };

function Overrides({ creatorId, manager, catalog, index }) {
  const { state, reload } = useApp();
  const [list, setList] = useState(null);
  const [ended, setEnded] = useState(false);
  const [error, setError] = useState("");
  const [f, setF] = useState({ key: "", effect: "allow", deal_id: "", item_key: "", until: daysFromNow(30) });
  const load = useCallback(() => api(`/creators/${creatorId}/managers/${manager.id}/overrides?include_ended=${ended}`)
    .then((r) => { setList(r.overrides); setError(""); }).catch((e) => { setList([]); setError(e.message); }), [creatorId, manager.id, ended]);
  useEffect(() => { load(); }, [load]);
  const deals = state.deals.filter((d) => d.creatorId === creatorId);

  const add = async () => {
    setError("");
    try {
      await api(`/creators/${creatorId}/managers/${manager.id}/overrides`, "POST", {
        key: f.key, effect: f.effect, ...(f.deal_id ? { deal_id: f.deal_id } : {}), ...(f.item_key.trim() ? { item_key: f.item_key.trim() } : {}),
        ...(f.until ? { valid_until: endOfDayIso(f.until) } : {}),
      });
      setF({ ...f, key: "", item_key: "" });
      await load(); reload();
    } catch (e) { setError(e.message); }
  };
  const end = async (o) => {
    setError("");
    try { await api(`/creators/${creatorId}/managers/${manager.id}/overrides/${o.id}`, "DELETE"); await load(); reload(); }
    catch (e) { setError(e.message); }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-sm font-medium">Per-deal and per-item access</p>
        <label className="flex items-center gap-1.5 text-xs text-muted"><input type="checkbox" checked={ended} onChange={(e) => setEnded(e.target.checked)} />Show ended</label>
      </div>
      {error && <p role="alert" className="text-xs text-bad">{error}</p>}
      {list === null ? <p className="text-xs text-muted">Loading…</p> : list.length === 0 ? <p className="text-xs text-muted">No overrides. The role decides everything.</p> : (
        <ul className="divide-y divide-line rounded-lg border border-line" data-testid="overrides">
          {list.map((o) => (
            <li key={o.id} className={`flex flex-wrap items-center gap-2 px-3 py-2 text-xs ${o.active ? "" : "opacity-60"}`}>
              <Chip tone={o.effect === "allow" ? "ok" : "bad"}>{o.effect === "allow" ? "Allow" : "Deny"}</Chip>
              <span className="min-w-0 flex-1"><b className="font-medium">{o.label}</b> · {o.deal_title || "all deals"}{o.item_key ? ` · item ${o.item_key}` : ""}{o.cap_amount ? ` · cap ${o.cap_amount}` : ""}
                <span className="block text-faint">{o.valid_until ? `until ${fmtDate(o.valid_until)}` : "no end date"} · by {o.granted_by_name || "you"}{o.revoked_at ? ` · ended ${fmtDate(o.revoked_at)}` : ""}</span></span>
              {o.active && <Button size="sm" variant="ghost" onClick={() => end(o)}>End</Button>}
            </li>
          ))}
        </ul>
      )}
      <div className="grid gap-2 rounded-lg border border-dashed border-line p-3 sm:grid-cols-2">
        <Field label="Permission"><Select value={f.key} onChange={(e) => setF({ ...f, key: e.target.value })}>
          <option value="">Choose…</option>
          {(catalog?.modules || []).map((m) => <optgroup key={m.key} label={moduleLabel(m.key)}>{m.permissions.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</optgroup>)}
        </Select></Field>
        <Field label="Effect"><Select value={f.effect} onChange={(e) => setF({ ...f, effect: e.target.value })}><option value="allow">Allow</option><option value="deny">Deny</option></Select></Field>
        <Field label="Deal"><Select value={f.deal_id} onChange={(e) => setF({ ...f, deal_id: e.target.value })}>
          <option value="">All deals</option>
          {deals.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
        </Select></Field>
        <Field label="Item (optional)" hint="One deliverable or thread id, when the permission is about items."><Input value={f.item_key} maxLength={120} onChange={(e) => setF({ ...f, item_key: e.target.value })} /></Field>
        <Field label="Ends on" hint="Leave empty for no end date."><Input type="date" min={daysFromNow(1)} value={f.until} onChange={(e) => setF({ ...f, until: e.target.value })} /></Field>
        <div className="flex items-end"><Button size="sm" disabled={!f.key} onClick={add}>Add override</Button></div>
        {f.key && index[f.key]?.binding && <p className="text-xs text-warn sm:col-span-2">Binding action: with Ask me first on, it still waits for you.</p>}
      </div>
    </div>
  );
}

export default function ManagerCard({ creatorId, manager: m, roles, catalog, index, onRevoke }) {
  const { act } = useApp();
  const [ends, setEnds] = useState(dateInput(m.accessEndsAt));
  useEffect(() => setEnds(dateInput(m.accessEndsAt)), [m.accessEndsAt]);
  const revoked = m.status === "revoked";
  const live = roles.filter((r) => !r.archived_at);
  const toggles = [
    ...Object.entries(TOGGLE_KEYS).filter(([, key]) => index[key]).map(([k, key]) => [k, index[key].label, `Lets the manager use: ${index[key].label}.`]),
    ["delegatedSigning", "Delegated signing", "Off by default. The manager can sign up to the cap below, with their own verification."],
    ["askFirst", "Ask me first", "Every binding action by this manager waits for your approval in Waiting for you."],
  ];
  return (
    <Card className={revoked ? "opacity-60" : ""} data-testid="manager-card" data-email={m.email}>
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3.5">
        <Avatar name={m.name || "?"} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium">{m.name}</p>
          <p className="text-xs text-muted">{m.email && m.email !== m.name ? `${m.email} · ` : ""}{m.role}{m.accessEndsAt ? ` · access ends ${fmtDate(m.accessEndsAt)}` : ""}{m.status === "invited" && m.inviteExpiresAt ? ` · invite expires ${fmtDate(m.inviteExpiresAt)}` : ""}</p>
        </div>
        {m.toggles.askFirst && !revoked && <Chip tone="warn">Ask me first</Chip>}
        <Chip tone={m.status === "active" ? "ok" : m.status === "invited" ? "info" : "bad"}>{m.status === "invited" ? "Invited, not accepted yet" : m.status}</Chip>
        {!revoked && <Button size="sm" variant="danger" onClick={() => onRevoke(m)}>{m.status === "invited" ? "Withdraw" : "Revoke"}</Button>}
      </div>
      {!revoked && (
        <div className="grid gap-6 p-5 lg:grid-cols-[1fr_1.2fr]">
          <div className="space-y-4">
            <Field label="Manager role"><Select value={m.roleId || ""} onChange={(e) => act("MANAGER_SETTINGS", { key: m.key, role_id: e.target.value })}>
              {!live.some((r) => r.id === m.roleId) && <option value={m.roleId || ""}>{m.role} (archived)</option>}
              {live.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </Select></Field>
            <div className="flex items-end gap-2">
              <Field label="Access ends on" className="flex-1"><Input type="date" min={daysFromNow(1)} value={ends} onChange={(e) => setEnds(e.target.value)} /></Field>
              <Button size="sm" variant="secondary" disabled={ends === dateInput(m.accessEndsAt)} onClick={() => act("MANAGER_SETTINGS", { key: m.key, access_ends_on: ends || null })}>Save</Button>
              {m.accessEndsAt && <Button size="sm" variant="ghost" onClick={() => act("MANAGER_SETTINGS", { key: m.key, access_ends_on: null })}>No end</Button>}
            </div>
            <p className="flex items-start gap-1.5 text-xs text-muted"><Lock size={12} className="mt-0.5 shrink-0" />Creator-only, never in a role: payout and bank details, identity, password and 2FA, private feedback, your private notes and rate floor.</p>
            {m.status === "active" && <Overrides creatorId={creatorId} manager={m} catalog={catalog} index={index} />}
          </div>
          <div className="space-y-3">
            {toggles.map(([k, l, d]) => (
              <div key={k} className="flex items-start justify-between gap-4"><div><p className="text-sm font-medium">{l}</p><p className="text-xs text-muted">{d}</p></div><Toggle checked={!!m.toggles[k]} onChange={(v) => act("MANAGER_SETTINGS", { key: m.key, toggles: { [k]: v } })} /></div>
            ))}
            {m.toggles.delegatedSigning && <Field label="Per-deal signing cap (INR)"><Input type="number" min={1} defaultValue={m.toggles.signCap} onBlur={(e) => Number(e.target.value) !== m.toggles.signCap && act("MANAGER_SETTINGS", { key: m.key, toggles: { signCap: Number(e.target.value) } })} /></Field>}
          </div>
        </div>
      )}
    </Card>
  );
}
