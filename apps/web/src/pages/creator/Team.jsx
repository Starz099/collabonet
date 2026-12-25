import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { UserPlus } from "lucide-react";
import { useApp } from "../../store.jsx";
import { api } from "../../features/messaging/api.js";
import { fmtDate } from "../../lib/data.js";
import { payoutInput } from "../../features/workspace/adapters.js";
import { actionOutcome, catalogIndex, daysFromNow } from "../../features/creator-team/model.js";
import CreatorRoleBuilder from "../../features/creator-team/CreatorRoleBuilder.jsx";
import ManagerCard from "../../features/creator-team/ManagerCard.jsx";
import { Biometric, Button, Card, CardHead, Chip, Confirm, Empty, Field, Input, Modal, PageHeader, Row, Select, Tabs, Textarea, Toggle } from "../../components/ui.jsx";
import { StatusChip } from "../../components/bits.jsx";

const isEmail = (s) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s.trim());
const TABS = ["roles", "managers", "confirm", "access", "payout"];

// Roles and the permission catalog, from the API. Creator only.
function useCreatorRoles(creatorId) {
  const [roles, setRoles] = useState([]);
  const [catalog, setCatalog] = useState(null);
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    try {
      const [r, c] = await Promise.all([api(`/creators/${creatorId}/roles`), api(`/creators/${creatorId}/roles/catalog`)]);
      setRoles(r.roles); setCatalog(c); setError("");
    } catch (e) { setError(e.message || "Could not load roles."); }
  }, [creatorId]);
  return { roles, catalog, error, reload, index: useMemo(() => catalogIndex(catalog), [catalog]) };
}

function Queue({ actions }) {
  const { act } = useApp();
  const [reject, setReject] = useState(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  const pending = actions.filter((c) => c.status === "pending");
  const answered = actions.filter((c) => c.status !== "pending");
  const run = async (id, type, payload) => { setBusy(id); await act(type, payload); setBusy(""); };
  return (
    <div className="space-y-5">
      {pending.length === 0 ? <Empty title="Nothing is waiting for you" text='Turn on "Ask me first" for a manager to hold their binding actions (applying, accepting, signing, submitting) here.' /> : (
        <Card className="divide-y divide-line" data-testid="queue-pending">
          {pending.map((c) => (
            <div key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{c.label}</p>
                <p className="text-xs text-muted">{c.permissionLabel}{c.dealTitle ? ` · ${c.dealTitle}` : ""} · asked {fmtDate(c.at)} · expires {fmtDate(c.expiresAt)}</p>
              </div>
              <Button size="sm" disabled={!!busy} onClick={() => run(c.id, "MANAGER_ACTION_APPROVE", { actionId: c.id })}>{busy === c.id ? "Working…" : "Approve"}</Button>
              <Button size="sm" variant="secondary" disabled={!!busy} onClick={() => setReject(c)}>Reject</Button>
            </div>
          ))}
        </Card>
      )}
      {answered.length > 0 && (
        <Card>
          <CardHead title="Answered" sub="Approved actions are carried out as the manager. If the action is no longer possible it is marked as failed with the reason." />
          <ul className="divide-y divide-line" data-testid="queue-answered">
            {answered.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <span className="min-w-0 flex-1">{c.label}<span className="block text-xs text-muted">{actionOutcome(c)}{c.decidedBy ? ` · ${c.decidedBy}` : ""}{c.decidedAt ? `, ${fmtDate(c.decidedAt)}` : ""}</span></span>
                <Chip tone={c.status === "approved" ? "ok" : c.status === "failed" || c.status === "rejected" ? "bad" : "muted"}>{c.status}</Chip>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Modal open={!!reject} onClose={() => setReject(null)} title="Reject this action?"
        footer={<><Button variant="secondary" onClick={() => setReject(null)}>Cancel</Button><Button variant="danger" onClick={async () => { await run(reject.id, "MANAGER_ACTION_REJECT", { actionId: reject.id, note }); setReject(null); setNote(""); }}>Reject</Button></>}>
        <p className="text-sm text-muted">{reject?.label}. Nothing happens and the manager is told.</p>
        <Field label="Note for the manager (optional)" className="mt-3"><Textarea value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} /></Field>
      </Modal>
    </div>
  );
}

function AccessRequests({ requests }) {
  const { act } = useApp();
  const [approve, setApprove] = useState(null);
  const [until, setUntil] = useState(daysFromNow(30));
  const [note, setNote] = useState("");
  const pending = requests.filter((r) => r.status === "pending");
  const answered = requests.filter((r) => r.status !== "pending");
  if (!requests.length) return <Empty title="No access requests" text="Managers see items outside their role as locked 🔒 and can ask you for access. Requests show here." />;
  return (
    <div className="space-y-5">
      <Card className="divide-y divide-line" data-testid="access-requests">
        {pending.length === 0 && <p className="px-5 py-4 text-sm text-muted">No open requests.</p>}
        {pending.map((r) => (
          <div key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5 text-sm">
            <span className="min-w-0 flex-1"><b>{r.by}</b> asked for <b>{r.label}</b>{r.dealTitle ? <> on <b>{r.dealTitle}</b></> : null}
              <span className="block text-xs text-muted">{r.reason ? `"${r.reason}" · ` : ""}{fmtDate(r.at)}</span></span>
            <Button size="sm" onClick={() => { setApprove(r); setUntil(daysFromNow(30)); setNote(""); }}>Approve</Button>
            <Button size="sm" variant="secondary" onClick={() => act("ACCESS_DECIDE", { requestId: r.id, decision: "denied" })}>Deny</Button>
          </div>
        ))}
      </Card>
      {answered.length > 0 && <Card><CardHead title="Answered" /><ul className="divide-y divide-line">{answered.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm"><span className="min-w-0 flex-1">{r.by}: {r.item}<span className="block text-xs text-muted">{r.decidedBy ? `${r.decidedBy}, ` : ""}{fmtDate(r.decidedAt)}{r.validUntil ? ` · until ${fmtDate(r.validUntil)}` : ""}</span></span><StatusChip status={r.status} /></li>
      ))}</ul></Card>}
      <Modal open={!!approve} onClose={() => setApprove(null)} title={`Give ${approve?.by} access`}
        footer={<><Button variant="secondary" onClick={() => setApprove(null)}>Cancel</Button><Button disabled={!until} onClick={async () => { if (await act("ACCESS_DECIDE", { requestId: approve.id, decision: "approved", valid_until_on: until, note })) setApprove(null); }}>Approve until {fmtDate(until)}</Button></>}>
        <p className="text-sm text-muted"><b>{approve?.label}</b>{approve?.dealTitle ? ` on ${approve.dealTitle}` : ", on every deal"}. Access always ends; at most 90 days from today.</p>
        <Field label="Access ends on" className="mt-3"><Input type="date" min={daysFromNow(1)} max={daysFromNow(90)} value={until} onChange={(e) => setUntil(e.target.value)} /></Field>
        <Field label="Note (optional)" className="mt-3"><Textarea value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} /></Field>
      </Modal>
    </div>
  );
}

// Creator only. Never shown to a manager.
export default function CreatorTeam() {
  const { state, act, session } = useApp();
  const [params, setParams] = useSearchParams();
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "managers";
  const setTab = (t) => setParams({ tab: t }, { replace: true });
  const { roles, catalog, index, error, reload } = useCreatorRoles(session.creatorId);
  const [invite, setInvite] = useState(false);
  const [f, setF] = useState({ email: "", role_id: "", access_ends_on: "", ask_me_first: false });
  const [revoke, setRevoke] = useState(null);
  const [acct, setAcct] = useState("");
  const [bio, setBio] = useState(false);
  const s = state.creatorSettings;
  const live = roles.filter((r) => !r.archived_at);
  const pending = state.confirmations.filter((c) => c.status === "pending");
  const openAccess = state.accessRequests.filter((r) => r.status === "pending");
  const managers = [...s.managers].sort((a, b) => (a.status === "revoked") - (b.status === "revoked"));
  useEffect(() => { setF((cur) => ({ ...cur, role_id: live.some((r) => r.id === cur.role_id) ? cur.role_id : live[0]?.id || "" })); }, [roles]); // eslint-disable-line react-hooks/exhaustive-deps
  // Loads roles on open, and again when managers change (member counts).
  useEffect(() => { reload(); }, [s.managers, reload]);

  return (
    <>
      <PageHeader title="Team & Manager" sub="You hold the keys. A manager works inside a role you build, and every action they take is labeled and logged."
        actions={<Button disabled={!live.length} title={live.length ? "" : "Create a role first"} onClick={() => setInvite(true)}><UserPlus size={15} />Invite a manager</Button>} />
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: "roles", label: "Roles", count: live.length },
        { key: "managers", label: "Managers", count: s.managers.filter((m) => m.status !== "revoked").length },
        { key: "confirm", label: "Waiting for you", count: pending.length },
        { key: "access", label: "Access requests", count: openAccess.length },
        { key: "payout", label: "Payout & security" },
      ]} />

      {tab === "roles" && <CreatorRoleBuilder creatorId={session.creatorId} roles={roles} catalog={catalog} index={index} reload={reload} error={error} />}

      {tab === "managers" && (
        <div className="space-y-5">
          {error && <p role="alert" className="text-sm text-bad">Could not load roles: {error}</p>}
          {managers.length === 0 ? <Empty title="No managers yet" text={live.length ? "Invite someone by email. They accept from their own account." : "Build a role in the Roles tab first, then invite a manager into it."}
            action={live.length ? <Button onClick={() => setInvite(true)}><UserPlus size={15} />Invite a manager</Button> : <Button variant="secondary" onClick={() => setTab("roles")}>Build a role</Button>} /> : (
            managers.map((m) => <ManagerCard key={m.key} creatorId={session.creatorId} manager={m} roles={roles} catalog={catalog} index={index} onRevoke={setRevoke} />)
          )}
          <p className="text-xs text-muted">Brands see an "Authorized by creator" badge and cannot add managers. Revoking ends sessions and freezes pending actions. History stays, and running deals continue with you.</p>
        </div>
      )}

      {tab === "confirm" && <Queue actions={state.confirmations} />}
      {tab === "access" && <AccessRequests requests={state.accessRequests} />}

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

      <Modal open={invite} onClose={() => setInvite(false)} title="Invite a manager"
        footer={<><Button variant="secondary" onClick={() => setInvite(false)}>Cancel</Button><Button disabled={!isEmail(f.email) || !f.role_id} onClick={async () => { if (await act("MANAGER_INVITE", f)) { setInvite(false); setF({ ...f, email: "", access_ends_on: "", ask_me_first: false }); } }}>Send invite</Button></>}>
        <div className="space-y-3">
          <Field label="Manager's email"><Input type="email" required autoComplete="off" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="name@agency.com" /></Field>
          <Field label="Manager role" hint={live.find((r) => r.id === f.role_id)?.description}><Select value={f.role_id} onChange={(e) => setF({ ...f, role_id: e.target.value })}>{live.map((r) => <option key={r.id} value={r.id}>{r.name} ({r.permissions.length} permissions)</option>)}</Select></Field>
          <Field label="Access ends on (optional)" hint="Leave empty to keep access until you revoke it."><Input type="date" min={daysFromNow(1)} value={f.access_ends_on} onChange={(e) => setF({ ...f, access_ends_on: e.target.value })} /></Field>
          <div className="flex items-start justify-between gap-4"><div><p className="text-sm font-medium">Ask me first</p><p className="text-xs text-muted">Binding actions wait for your approval.</p></div><Toggle checked={f.ask_me_first} onChange={(v) => setF({ ...f, ask_me_first: v })} /></div>
          <p className="text-xs text-muted">The invite lasts 7 days. They sign in with this email and accept it; only then do they get access.</p>
        </div>
      </Modal>
      <Confirm open={!!revoke} onClose={() => setRevoke(null)} danger title={`${revoke?.status === "invited" ? "Withdraw the invite to" : "Revoke"} ${revoke?.name}?`} text="Their sessions end and pending actions freeze. The history stays and running deals continue with you. Brands are told your contact changed." cta={revoke?.status === "invited" ? "Withdraw" : "Revoke"} onConfirm={() => act("MANAGER_REVOKE", { key: revoke.key })} />
      <Biometric open={bio} onClose={() => setBio(false)} title="Step-up authentication" detail="Changing the payout account needs biometrics, starts a 48 hour cooling-off and sends an alert." onConfirm={async () => { if (await act("PAYOUT_CHANGE", { account: acct })) setAcct(""); }} />
    </>
  );
}
