// What a manager sees inside a creator workspace: the "Acting as" banner and the locked items, both from
// GET /creators/{id}/manager-context (loaded with the workspace).
import { useState } from "react";
import { Link } from "react-router-dom";
import { UserCog } from "lucide-react";
import { useApp } from "../../store.jsx";
import { fmtDate } from "../../lib/data.js";
import { Button, Card, CardHead, Chip, Field, Modal, Textarea } from "../../components/ui.jsx";
import { groupLocked } from "./model.js";

export function ActingAsBanner() {
  const { state, session } = useApp();
  const c = state.managerContext;
  if (!session?.isManager || c?.owner) return null;
  // The banner never disappears for a manager (flow v3 20.4 C5), even when the context did not load.
  if (!c) return <div data-testid="acting-as" className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-5 py-2 text-[13px] text-warn"><UserCog size={14} /><span>Acting as <b>{session.workspace?.name}</b>. Every action is labeled with your name, on behalf of the creator.</span></div>;
  return (
    <div data-testid="acting-as" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-amber-200 bg-amber-50 px-5 py-2 text-[13px] text-warn">
      <UserCog size={14} />
      <span>Acting as <b>{c.actingAs}</b>{c.role ? <> · role <b>{c.role.name}</b></> : null}</span>
      <span>· Ask me first {c.askMeFirst ? <b>on</b> : "off"}</span>
      {c.accessEndsAt && <span>· access ends {fmtDate(c.accessEndsAt)}</span>}
      {c.pending > 0 && <Link to="/creator/activity" className="underline">· {c.pending} waiting for {c.actingAs}</Link>}
      <span className="text-warn/80">Every action is labeled with your name, on behalf of {c.actingAs}.</span>
    </div>
  );
}

// "Request access" for one permission key. Shows "Requested" once a pending request exists.
export function RequestAccess({ item, dealId, size = "sm" }) {
  const { act, state } = useApp();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!item) return null;
  if (item.requested) return <Chip tone="info">Requested</Chip>;
  return (
    <>
      <Button size={size} variant="secondary" onClick={() => setOpen(true)}>Request access</Button>
      <Modal open={open} onClose={() => setOpen(false)} title={`Request access: ${item.label}`}
        footer={<><Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button onClick={async () => { if (await act("ACCESS_REQUEST", { permission_key: item.key, label: item.label, dealId, reason })) { setOpen(false); setReason(""); } }}>Send request</Button></>}>
        <p className="text-sm text-muted">{state.managerContext?.actingAs || "The creator"} decides, and an approval always has an end date.</p>
        <Field label="Why you need it (optional)" className="mt-3"><Textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} /></Field>
      </Modal>
    </>
  );
}

export function LockedItems() {
  const { state, session } = useApp();
  const c = state.managerContext;
  if (!session?.isManager || !c || c.owner) return null;
  const groups = groupLocked(c.locked);
  return (
    <Card data-testid="locked-items">
      <CardHead title="Not in your role" sub={`${c.locked.length} actions are locked. Ask ${c.actingAs} for the ones you need.`} />
      {groups.length === 0 ? <p className="p-5 text-sm text-muted">Your role includes every action a manager can hold.</p> : (
        <div className="max-h-96 divide-y divide-line overflow-y-auto">
          {groups.map((g) => (
            <div key={g.module} className="px-5 py-3">
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-faint">{g.label}</p>
              <ul className="space-y-1.5">
                {g.items.map((item) => (
                  <li key={item.key} className="flex items-center gap-3 text-sm" data-key={item.key}>
                    <span className="flex min-w-0 flex-1 items-center gap-1.5 text-muted"><span aria-label="Locked">🔒</span>{item.label}</span>
                    <RequestAccess item={item} />
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
