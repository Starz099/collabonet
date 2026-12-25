import { useEffect, useState } from "react";
import { Lock, UserPlus } from "lucide-react";
import { useApp } from "../../store.jsx";
import { api } from "../../features/messaging/api.js";
import { fmtDate } from "../../lib/data.js";
import { payoutInput } from "../../features/workspace/adapters.js";
import { Avatar, Biometric, Button, Card, CardHead, Chip, Confirm, Field, Input, Modal, PageHeader, Row, Select, Tabs, Toggle } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

const TOGGLES = [["amounts", "Payment amounts", "Lets the manager see payment amounts."], ["earnings", "Earnings history", "Lets the manager see what you earned."], ["disputes", "Dispute details", "Lets the manager read dispute details. Decisions stay yours."], ["delegatedSigning", "Delegated signing", "Off by default. The manager can sign up to the cap below."], ["askFirst", "Ask me first", "Every binding manager action waits for your confirmation."]];
const isEmail = (s) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s.trim());

// Creator only. Never shown to a manager.
export default function CreatorTeam() {
  const { state, act, session } = useApp();
  const [tab, setTab] = useState("managers");
  const [invite, setInvite] = useState(false);
  const [roles, setRoles] = useState([]);
  const [f, setF] = useState({ email: "", role_id: "" });
  const [revoke, setRevoke] = useState(null);
  const [acct, setAcct] = useState("");
  const [bio, setBio] = useState(false);
  const s = state.creatorSettings;
  const pending = state.confirmations.filter((c) => c.status === "pending");
  useEffect(() => {
    api(`/creators/${session.creatorId}/roles`).then((r) => {
      setRoles(r.roles);
      setF((current) => ({ ...current, role_id: current.role_id || r.roles[0]?.id || "" }));
    }).catch(() => setRoles([]));
  }, [session.creatorId]);
  return (
    <>
      <PageHeader title="Team & Manager" sub="You hold the keys. A manager works inside the limits you set, and every action they take is labeled and logged." actions={<Button onClick={() => setInvite(true)}><UserPlus size={15} />Invite a manager</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "managers", label: "Managers", count: s.managers.filter((m) => m.status !== "revoked").length }, { key: "confirm", label: "Waiting for you", count: pending.length }, { key: "payout", label: "Payout & security" }, { key: "access", label: "Access requests", count: state.accessRequests.length }]} />

      {tab === "managers" && (
        <div className="space-y-5">
          {s.managers.map((m) => (
            <Card key={m.key} className={m.status === "revoked" ? "opacity-60" : ""}>
              <div className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-3.5">
                <Avatar name={m.name} /><div className="flex-1"><p className="text-sm font-medium">{m.name}</p><p className="text-xs text-muted">{m.role}: custom manager role</p></div>
                <Chip tone={m.status === "active" ? "ok" : m.status === "invited" ? "info" : "bad"}>{m.status === "invited" ? "Invited, verifying" : m.status}</Chip>
                {m.status !== "revoked" && <Button size="sm" variant="danger" onClick={() => setRevoke(m)}>Revoke</Button>}
              </div>
              {m.status === "active" && (
                <div className="grid gap-6 p-5 lg:grid-cols-[1fr_1.4fr]">
                  <div className="space-y-3">
                    <Field label="Manager role"><Select value={m.roleId || ""} onChange={(e) => act("MANAGER_SETTINGS", { key: m.key, role_id: e.target.value })}>
                      {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                    </Select></Field>
                    <p className="text-xs text-muted"><b>Sees:</b> the permissions in this custom role. Create another role to change what a manager can do.</p>
                    <p className="flex items-start gap-1.5 text-xs text-muted"><Lock size={12} className="mt-0.5 shrink-0" />Never visible, not toggleable: payout and bank details, identity documents, password and 2FA, private feedback, your private notes and rate floor.</p>
                  </div>
                  <div className="space-y-3">
                    {TOGGLES.map(([k, l, d]) => (
                      <div key={k} className="flex items-start justify-between gap-4"><div><p className="text-sm font-medium">{l}</p><p className="text-xs text-muted">{d}</p></div><Toggle checked={m.toggles[k]} onChange={(v) => act("MANAGER_SETTINGS", { key: m.key, toggles: { [k]: v } })} /></div>
                    ))}
                    {m.toggles.delegatedSigning && <Field label="Per-deal signing cap (₹)"><Input type="number" value={m.toggles.signCap} onChange={(e) => act("MANAGER_SETTINGS", { key: m.key, toggles: { signCap: Number(e.target.value) } })} /></Field>}
                  </div>
                </div>
              )}
            </Card>
          ))}
          <p className="text-xs text-muted">Brands see an "Authorized by creator" badge and cannot add managers. Revoking ends sessions and freezes pending actions. History stays, and running deals continue with you.</p>
        </div>
      )}

      {tab === "confirm" && (pending.length === 0 ? <Card className="p-8 text-center text-sm text-muted">No manager actions are waiting. Turn on "Ask me first" on a manager to hold their binding actions here.</Card> : (
        <Card className="divide-y divide-line">
          {pending.map((c) => <div key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-4"><div className="min-w-0 flex-1"><p className="text-sm font-medium">{c.label}</p><p className="text-xs text-muted">Requested by {c.by} · {fmtDate(c.at)}</p></div><Button size="sm" onClick={() => act("CONFIRM_DECIDE", { confirmationId: c.id, approve: true })}>Confirm</Button><Button size="sm" variant="secondary" onClick={() => act("CONFIRM_DECIDE", { confirmationId: c.id, approve: false })}>Decline</Button></div>)}
        </Card>
      ))}

      {tab === "payout" && (
        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHead title="Payout account" sub="Creator-only. Step-up authentication and a 48 hour cooling-off after any change." />
            <div className="px-5 py-2"><Row label="Account">{s.payout.account}</Row><Row label="Cooling-off">{s.payout.cooldownUntil ? `Until ${fmtDate(s.payout.cooldownUntil)}` : "None"}</Row></div>
            <div className="space-y-3 border-t border-line p-5"><Field label="New account" hint="For example: HDFC Bank 4821"><Input value={acct} onChange={(e) => setAcct(e.target.value)} placeholder="Bank name and last four digits" /></Field><Button variant="secondary" disabled={!payoutInput(acct)} onClick={() => setBio(true)}>Change payout account</Button></div>
          </Card>
          <Card>
            <CardHead title="Security and routing" />
            <div className="px-5 py-2"><Row label="Two-factor">On, biometric</Row><Row label="Contract payee">Your own verified payout account</Row></div>
            <div className="border-t border-line p-5"><p className="mb-2 text-xs font-medium text-muted">Who answers the brand</p><div className="flex gap-2">{[["either", "Either of us"], ["manager_first", "Manager first"]].map(([v, l]) => <Button key={v} size="sm" variant={s.routing === v ? "primary" : "secondary"} onClick={() => act("ROUTING", { value: v })}>{l}</Button>)}</div><p className="mt-2 text-xs text-muted">On binding decisions your own action always wins.</p></div>
          </Card>
        </div>
      )}

      {tab === "access" && (state.accessRequests.length === 0 ? <Card className="p-8 text-center text-sm text-muted">No access requests. Locked items show as 🔒 to managers, who can ask for access.</Card> : <Card className="divide-y divide-line">{state.accessRequests.map((r) => <div key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5 text-sm"><span className="min-w-0 flex-1"><b>{r.by}</b> asked for access to <b>{r.item}</b> <span className="text-xs text-faint">· {fmtDate(r.at)}</span></span>{r.status && <StatusChip status={r.status} />}</div>)}</Card>)}

      <Modal open={invite} onClose={() => setInvite(false)} title="Invite a manager" footer={<><Button variant="secondary" onClick={() => setInvite(false)}>Cancel</Button><Button disabled={!isEmail(f.email) || !f.role_id} onClick={async () => { if (await act("MANAGER_INVITE", f)) { setInvite(false); setF({ ...f, email: "" }); } }}>Send invite</Button></>}>
        <div className="space-y-3"><Field label="Manager's email"><Input type="email" required autoComplete="off" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="name@agency.com" /></Field><Field label="Manager role"><Select value={f.role_id} onChange={(e) => setF({ ...f, role_id: e.target.value })}>{roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</Select></Field></div>
      </Modal>
      <Confirm open={!!revoke} onClose={() => setRevoke(null)} danger title={`Revoke ${revoke?.name}?`} text="Their sessions end and pending actions freeze. The history stays and running deals continue with you. Brands are told your contact changed." cta="Revoke" onConfirm={() => act("MANAGER_REVOKE", { key: revoke.key })} />
      <Biometric open={bio} onClose={() => setBio(false)} title="Step-up authentication" detail="Changing the payout account needs biometrics, starts a 48 hour cooling-off and sends an alert." onConfirm={async () => { if (await act("PAYOUT_CHANGE", { account: acct })) setAcct(""); }} />
    </>
  );
}
